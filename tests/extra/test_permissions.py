import pytest

from ephios.core.forms.users import MANAGEMENT_PERMISSIONS
from ephios.extra.permissions import get_groups_with_perms


def test_querying_get_groups_with_perms(groups, event):
    managers, planners, volunteers = groups

    groups_with_any_perm = get_groups_with_perms(
        event,
        only_with_perms_in=["view_event", "change_event"],
        must_have_all_perms=False,
    )
    assert set(groups) == set(groups_with_any_perm)

    groups_with_all_perms = get_groups_with_perms(
        event, only_with_perms_in=["view_event", "change_event"], must_have_all_perms=True
    )
    assert set(groups_with_all_perms) == {managers, planners}

    management_groups_by_list = get_groups_with_perms(
        only_with_perms_in=MANAGEMENT_PERMISSIONS,
        must_have_all_perms=True,
    )
    assert set(management_groups_by_list) == {managers}

    management_groups_by_list = get_groups_with_perms(
        only_with_perms_in=["core.view_event", "core.change_event"],
        must_have_all_perms=False,
    )
    assert set(management_groups_by_list) == {managers}

    with pytest.raises(ValueError):
        # view_event is not a specific enough to identify a permission
        get_groups_with_perms(
            only_with_perms_in=["view_event"],
        )


def test_permission_fields_save_does_not_query_per_permission(groups):
    from django.contrib.auth.models import Group
    from django.db import connection
    from django.forms import ModelForm
    from django.test.utils import CaptureQueriesContext

    from ephios.extra.permissions import PermissionField, PermissionFormMixin

    def form_class(permissions):
        class Form(PermissionFormMixin, ModelForm):
            perms = PermissionField(permissions=permissions)

            class Meta:
                model = Group
                fields = ["name"]

            @property
            def permission_target(self):
                return self.instance

        return Form

    def queries_to_save(permissions, data):
        group = Group.objects.create(name=f"g{len(permissions)}{sorted(data)}")
        form = form_class(permissions)(data={"name": group.name, **data}, instance=group)
        assert form.is_valid(), form.errors
        with CaptureQueriesContext(connection) as ctx:
            form.save()
        return group, len(ctx)

    one = ["core.view_event"]
    many = MANAGEMENT_PERMISSIONS

    group, few_queries = queries_to_save(one, {"perms": "on"})
    assert set(group.permissions.values_list("codename", flat=True)) == {"view_event"}
    group, many_queries = queries_to_save(many, {"perms": "on"})
    assert group.permissions.count() == len(many)
    assert many_queries == few_queries

    group.permissions.add(*Group.objects.get(name=groups[0].name).permissions.all())
    form = form_class(many)(data={"name": group.name}, instance=group)
    assert form.is_valid()
    with CaptureQueriesContext(connection) as ctx:
        form.save()
    assert len(ctx) <= few_queries + 1
    assert not group.permissions.filter(codename__in=[name.split(".")[1] for name in many]).exists()


def test_permission_fields_save_raises_for_unknown_permission():
    from django.contrib.auth.models import Group, Permission
    from django.forms import ModelForm

    from ephios.extra.permissions import PermissionField, PermissionFormMixin

    class Form(PermissionFormMixin, ModelForm):
        perms = PermissionField(permissions=["core.view_event", "core.no_such_permission"])

        class Meta:
            model = Group
            fields = ["name"]

        @property
        def permission_target(self):
            return self.instance

    for data in ({"perms": "on"}, {}):
        group = Group.objects.create(name=f"unknown{sorted(data)}")
        form = Form(data={"name": group.name, **data}, instance=group)
        assert form.is_valid()
        with pytest.raises(Permission.DoesNotExist):
            form.save()
