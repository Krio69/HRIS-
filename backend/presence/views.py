from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from organisation.models import Department
from presence.serializers import (
    OrganisationPresenceSerializer,
    PresenceFilterSerializer,
    PresenceSessionSerializer,
)
from presence.services import (
    PresenceStateError,
    check_in,
    check_out,
    organisation_sessions,
    own_sessions,
    presence_summary,
)

OWN_HISTORY_LIMIT = 10
PAGE_SIZE = 25


class OwnPresenceMixin:
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = "presence.record_own"

    @staticmethod
    def own_state(user) -> dict[str, object]:
        """Describe the user's own status, latest session and recent history."""
        sessions = list(own_sessions(user)[:OWN_HISTORY_LIMIT])
        history = PresenceSessionSerializer(sessions, many=True).data
        online = bool(sessions and sessions[0].is_online)
        return {
            "status": "online" if online else "offline",
            "session": history[0] if history else None,
            "history": history,
        }


class MyPresenceView(OwnPresenceMixin, APIView):
    def get(self, request):
        return Response(self.own_state(request.user))


class CheckInView(OwnPresenceMixin, APIView):
    def post(self, request):
        try:
            check_in(actor=request.user)
        except PresenceStateError as error:
            return Response(
                {"detail": error.messages[0], **self.own_state(request.user)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(self.own_state(request.user), status=status.HTTP_201_CREATED)


class CheckOutView(OwnPresenceMixin, APIView):
    def post(self, request):
        try:
            check_out(actor=request.user)
        except PresenceStateError as error:
            return Response(
                {"detail": error.messages[0], **self.own_state(request.user)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(self.own_state(request.user))


class OrganisationPresenceView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = "presence.view_all"

    def get(self, request):
        # Empty query values mean "no filter" when they come from a form.
        query = {key: value for key, value in request.query_params.items() if value}
        filters = PresenceFilterSerializer(data=query)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        sessions = organisation_sessions(
            request.user,
            state=values["status"],
            search=values["search"],
            department_id=values.get("department"),
            employee_type=values.get("employee_type", ""),
            on_date=values.get("date"),
        )
        start = (values["page"] - 1) * PAGE_SIZE
        return Response(
            {
                "summary": presence_summary(),
                "departments": list(Department.objects.values("id", "name")),
                "count": sessions.count(),
                "page": values["page"],
                "page_size": PAGE_SIZE,
                "results": OrganisationPresenceSerializer(
                    sessions[start:start + PAGE_SIZE],
                    many=True,
                ).data,
            }
        )
