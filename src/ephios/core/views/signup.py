from django.core.exceptions import PermissionDenied
from django.views import View
from django.views.generic.detail import SingleObjectMixin

from ephios.core.models import Shift
from ephios.core.signup.participants import (
    AbstractParticipant,
    get_nonlocal_participant_from_request,
)
from ephios.core.signup.views import SignupView
from ephios.extra.mixins import CustomPermissionRequiredMixin


def request_to_participant(request):
    if request.user.is_authenticated:
        return request.user.as_participant()
    return get_nonlocal_participant_from_request(request)


class BaseShiftActionView(SingleObjectMixin, View):
    model = Shift

    def dispatch(self, request, *args, **kwargs):
        shift = self.get_object()
        participant = self.get_participant()
        if not participant.can_access_event(shift.event):
            raise PermissionDenied
        return SignupView.as_view(shift=shift)(
            request, *args, **{**kwargs, "participant": participant}
        )

    def get_participant(self) -> AbstractParticipant:
        raise NotImplementedError


class LocalUserShiftActionView(CustomPermissionRequiredMixin, BaseShiftActionView):
    permission_required = "core.view_event"

    def get_permission_object(self):
        return self.get_object().event

    def get_participant(self):
        return self.request.user.as_participant()
