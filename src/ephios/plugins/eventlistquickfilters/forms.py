from django import forms
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django_select2.forms import Select2MultipleWidget

from ephios.plugins.eventlistquickfilters.models import EventListQuickFilter


class SelectMultipleCheckboxEmptyWidget(forms.SelectMultiple):
    """
    Native multiple select plus a checkbox that allows to explicitly select "no values"
    """

    def __init__(self, attrs=None, choices=(), *, empty_label=None):
        self.empty_label = empty_label or _("All")
        super().__init__(attrs, choices)

    def empty_name(self, name):
        return f"{name}_empty"

    def use_required_attribute(self, initial):
        # empty select might be valid if checkbox is ticked
        return False

    def value_from_datadict(self, data, files, name):
        if data.get(self.empty_name(name)):
            return []
        return super().value_from_datadict(data, files, name) or None

    def render(self, name, value, attrs=None, renderer=None):
        select = super().render(name, value, attrs, renderer)
        base_id = (attrs or {}).get("id", "id_" + name)
        checkbox_id = f"{base_id}_empty"
        checkbox = forms.CheckboxInput().render(
            self.empty_name(name),
            value is not None and not value,  # checked if the value is an empty list
            attrs={
                "id": checkbox_id,
                "class": "form-check-input",
                "data-disables": base_id,
            },
            renderer=renderer,
        )
        return format_html(
            '{}<div class="form-check mt-2">{}<label class="form-check-label" for="{}">{}</label></div>',
            select,
            checkbox,
            checkbox_id,
            self.empty_label,
        )


class SelectMultipleCheckboxEmptyField(forms.ModelMultipleChoiceField):
    """
    A ModelMultipleChoiceField that uses SelectMultipleCheckboxEmptyWidget
    and interprets an empty list as "all values" when validating a field with blank=False.
    Still, it will return an empty queryset if the checkbox is ticked.
    """

    widget = SelectMultipleCheckboxEmptyWidget

    def clean(self, value):
        if value == []:  # the checkbox was ticked -> skip validation and return an empty queryset
            return self.queryset.none()
        return super().clean(value)


class EventListQuickFilterForm(forms.ModelForm):
    class Meta:
        model = EventListQuickFilter
        fields = ["label", "filter_types", "visible_for_groups", "default_for_groups", "position"]
        widgets = {
            "visible_for_groups": Select2MultipleWidget,
            "default_for_groups": Select2MultipleWidget,
        }
        field_classes = {
            "filter_types": SelectMultipleCheckboxEmptyField,
        }
