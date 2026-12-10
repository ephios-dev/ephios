import dataclasses
import secrets

from django.db import models
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from ephios.core.models import AbstractParticipation, Event, Qualification
from ephios.core.models.events import PARTICIPATION_LOG_CONFIG
from ephios.core.signup.participants import AbstractParticipant
from ephios.core.templatetags.settings_extras import make_absolute
from ephios.modellogging.log import ModelFieldsLogConfig, log, register_model_for_logging


@log(
    ModelFieldsLogConfig(
        unlogged_fields={"id", "event"},
        redacted_fields={"token"},
        attach_to_func=lambda instance: (Event, instance.event_id),
    )
)
class EventGuestShare(models.Model):
    event = models.OneToOneField(Event, related_name="guest_share", on_delete=models.CASCADE)
    token = models.CharField(max_length=254, default=secrets.token_urlsafe, unique=True)
    active = models.BooleanField(default=False)

    def __str__(self):
        return str(_("Guest share for {event}").format(event=self.event))

    def new_token(self):
        self.token = secrets.token_urlsafe()

    @property
    def url(self):
        return make_absolute(
            reverse(
                "guests:register",
                kwargs={"public_signup_token": self.token, "event_id": self.event.id},
            )
        )


@log(
    ModelFieldsLogConfig(
        unlogged_fields={"id", "event"},
        redacted_fields={"access_token"},
        attach_to_func=lambda instance: (Event, instance.event_id),
    )
)
class GuestUser(models.Model):
    email = models.EmailField(_("email address"))
    display_name = models.CharField(_("name"), max_length=254)
    date_of_birth = models.DateField(_("date of birth"))
    phone = models.CharField(_("phone number"), max_length=254, blank=True)
    access_token = models.CharField(max_length=254, default=secrets.token_urlsafe, unique=True)
    qualifications = models.ManyToManyField(
        Qualification, verbose_name=_("Qualifications"), blank=True
    )
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # there might be two people using the same email *sigh*
        unique_together = [["event", "email"]]
        verbose_name = _("guest user")
        verbose_name_plural = _("guest users")

    def __str__(self):
        return f"{self.display_name} @ {self.event}"

    def as_participant(self) -> "GuestParticipant":
        return GuestParticipant(
            display_name=self.display_name,
            qualifications=self.qualifications.all(),
            date_of_birth=self.date_of_birth,
            email=self.email,
            guest_user=self,
        )


class GuestParticipation(AbstractParticipation):
    guest_user = models.ForeignKey(
        GuestUser, on_delete=models.CASCADE, verbose_name=_("guest participant")
    )

    @property
    def participant(self) -> AbstractParticipant:
        return self.guest_user.as_participant()

    def __str__(self):
        return f"{self.guest_user.display_name} @ {self.shift}"

    class Meta:
        verbose_name = _("guest participation")
        verbose_name_plural = _("guest participations")


register_model_for_logging(GuestParticipation, PARTICIPATION_LOG_CONFIG)


@dataclasses.dataclass(frozen=True)
class GuestParticipant(AbstractParticipant):
    guest_user: GuestUser

    @property
    def identifier(self):
        return f"guestuser-{self.guest_user.pk}"

    def new_participation(self, shift):
        return GuestParticipation(shift=shift, guest_user=self.guest_user)

    def participation_for(self, shift):
        try:
            return GuestParticipation.objects.get(shift=shift, guest_user=self.guest_user)
        except GuestParticipation.DoesNotExist:
            return None

    def all_participations(self):
        return GuestParticipation.objects.filter(guest_user=self.guest_user)

    def can_access_event(self, event) -> bool:
        return self.guest_user.event_id == event.pk

    def reverse_signup_action(self, shift):
        return reverse(
            "guests:signup_action",
            kwargs={"pk": shift.pk, "guest_access_token": self.guest_user.access_token},
        )

    def reverse_event_detail(self, event):
        return reverse(
            "guests:event_detail", kwargs={"guest_access_token": self.guest_user.access_token}
        )

    @property
    def icon(self):
        return mark_safe(
            f'<span class="fa fa-user-tag" data-bs-toggle="tooltip" data-bs-placement="left" title="{_("Guest")}"></span>'
        )
