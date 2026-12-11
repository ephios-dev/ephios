import dataclasses
from collections.abc import Collection
from datetime import date

from django.contrib.auth import get_user_model
from django.db.models import QuerySet
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from ephios.core.models import AbstractParticipation, LocalParticipation
from ephios.core.models.events import PlaceholderParticipation
from ephios.core.services.qualification import (
    QualificationUniverse,
    collect_all_included_qualifications,
)
from ephios.core.signals import participant_from_request


@dataclasses.dataclass(frozen=True)
class AbstractParticipant:
    display_name: str
    qualifications: Collection = dataclasses.field(hash=False, compare=False)
    date_of_birth: date | None
    email: str | None  # if set to None, no notifications are sent

    @property
    def identifier(self):
        """
        Return a string identifying this participant. It should be unique to the ephios instance, and should not
        change if changeable attributes like qualifications change.
        The string must only contain alphanumeric characters and -_ special characters.
        """
        raise NotImplementedError

    def get_age(self, today: date | None = None):
        if self.date_of_birth is None:
            return None
        today, born = today or timezone.now().date(), self.date_of_birth
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))

    @property
    def is_minor(self):
        if age := self.get_age():
            return age < 18
        return False

    def __str__(self):
        return self.display_name

    def new_participation(self, shift):
        raise NotImplementedError

    def participation_for(self, shift):
        """Return the participation object for a shift. Return None if it does not exist."""
        raise NotImplementedError

    def all_participations(self):
        """Return all participations for this participant"""
        raise NotImplementedError

    def collect_all_qualifications(self) -> QuerySet:
        return collect_all_included_qualifications(self.qualifications)

    @cached_property
    def skill(self):
        graph = QualificationUniverse.get_graph()
        all_qualification_uuids = frozenset(
            graph.spread_from([qualification.uuid for qualification in self.qualifications])
        )
        return all_qualification_uuids

    def has_qualifications(self, qualifications):
        return frozenset(qualifications) <= frozenset(self.collect_all_qualifications())

    def can_access_event(self, event) -> bool:
        """
        Return whether this participant may see and act on shifts of the given event.
        Denies by default, so participant types have to explicitly grant access.
        """
        return False

    def reverse_signup_action(self, shift):
        raise NotImplementedError

    def reverse_event_detail(self, event):
        raise NotImplementedError

    @property
    def icon(self):
        return mark_safe('<span class="fa fa-user"></span>')


@dataclasses.dataclass(frozen=True)
class LocalUserParticipant(AbstractParticipant):
    user: get_user_model()  # ty: ignore[invalid-type-form]

    @property
    def identifier(self):
        return f"user-{self.user.pk}"

    def new_participation(self, shift):
        return LocalParticipation(shift=shift, user=self.user)

    def participation_for(self, shift):
        try:
            return LocalParticipation.objects.get(shift=shift, user=self.user)
        except LocalParticipation.DoesNotExist:
            return None

    def all_participations(self):
        return LocalParticipation.objects.filter(user=self.user)

    def can_access_event(self, event) -> bool:
        return self.user.has_perm("core.view_event", event)

    def reverse_signup_action(self, shift):
        return reverse("core:signup_action", kwargs={"pk": shift.pk})

    def reverse_event_detail(self, event):
        return event.get_absolute_url()


@dataclasses.dataclass(frozen=True)
class PlaceholderParticipant(AbstractParticipant):
    @property
    def identifier(self):
        return f"placeholder-{hash(self)}"

    def new_participation(self, shift):
        return PlaceholderParticipation(shift=shift, display_name=self.display_name)

    def participation_for(self, shift):
        try:
            return PlaceholderParticipation.objects.get(shift=shift, display_name=self.display_name)
        except PlaceholderParticipation.DoesNotExist:
            return None

    def all_participations(self):
        return AbstractParticipation.objects.none()

    def reverse_signup_action(self, shift):
        raise NotImplementedError

    def reverse_event_detail(self, event):
        raise NotImplementedError

    @property
    def icon(self):
        title = _("Placeholder")
        return mark_safe(
            f'<span class="fa fa-user-tag" data-toggle="tooltip" data-placement="left" title="{title}"></span>'
        )


def get_nonlocal_participant_from_request(request):
    for __, participant in participant_from_request.send(sender=None, request=request):
        if participant is not None:
            return participant
