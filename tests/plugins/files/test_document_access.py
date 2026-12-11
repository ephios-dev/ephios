import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from guardian.shortcuts import assign_perm, remove_perm

from ephios.core.models import Event, UserProfile
from ephios.plugins.files.models import Document


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def document(event, superuser):
    document = Document.objects.create(
        title="Briefing",
        file=SimpleUploadedFile("briefing.pdf", b"%PDF-1.4 test", content_type="application/pdf"),
        uploader=superuser,
    )
    document.attached_to.add(event)
    return document


@pytest.fixture
def other_event(service_event_type, groups):
    managers, planners, volunteers = groups
    other_event = Event.objects.create(
        title="Other Event", location="Elsewhere", type=service_event_type, active=True
    )
    assign_perm("view_event", volunteers, other_event)
    return other_event


def get_document(django_app, document, user, status=None):
    return django_app.get(
        reverse("files:document_detail", kwargs={"pk": document.pk}),
        user=user,
        status=status,
    )


def test_user_who_can_view_attached_event_can_download(django_app, document, volunteer):
    response = get_document(django_app, document, volunteer)
    assert response.status_code in (200, 302)


def test_user_with_add_document_permission_can_download_unattached(
    django_app, document, manager, groups
):
    managers, _, _ = groups
    assign_perm("files.add_document", managers)
    document.attached_to.clear()
    response = get_document(django_app, document, manager)
    assert response.status_code in (200, 302)


def test_user_without_any_visible_event_is_denied(django_app, document):
    outsider = UserProfile.objects.create(
        display_name="Out Sider", email="outsider@localhost", password="dummy"
    )
    get_document(django_app, document, outsider, status=403)


def test_user_seeing_only_other_events_is_denied(
    django_app, event, other_event, document, volunteer, groups
):
    _, _, volunteers = groups
    # volunteer can still see other_event, but no longer the event the document is attached to
    remove_perm("view_event", volunteers, event)
    get_document(django_app, document, volunteer, status=403)


def test_unattached_document_is_denied_for_regular_user(django_app, document, volunteer):
    document.attached_to.clear()
    get_document(django_app, document, volunteer, status=403)


def test_anonymous_user_is_redirected_to_login(django_app, document):
    response = django_app.get(reverse("files:document_detail", kwargs={"pk": document.pk}))
    assert response.status_code == 302
    assert "login" in response.location
