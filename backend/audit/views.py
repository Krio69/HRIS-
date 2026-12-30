from datetime import date

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.role_services import has_permission
from audit.models import AuditEvent


class AuditEventListView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = ("audit_logs.view", "audit_logs.view_all")

    def get(self, request):
        events = AuditEvent.objects.select_related("actor").order_by("-created_at", "-pk")
        if not has_permission(request.user, "audit_logs.view_all"):
            events = events.filter(actor=request.user)

        action = request.query_params.get("action", "").strip()
        object_type = request.query_params.get("object_type", "").strip()
        actor_id = request.query_params.get("actor_id", "").strip()
        date_from = request.query_params.get("date_from", "").strip()
        date_to = request.query_params.get("date_to", "").strip()
        if action:
            events = events.filter(action__icontains=action)
        if object_type:
            events = events.filter(object_type__icontains=object_type)
        if actor_id:
            if not actor_id.isdecimal():
                return Response({"detail": "actor_id must be a number."}, status=status.HTTP_400_BAD_REQUEST)
            events = events.filter(actor_id=int(actor_id))
        try:
            if date_from:
                events = events.filter(created_at__date__gte=date.fromisoformat(date_from))
            if date_to:
                events = events.filter(created_at__date__lte=date.fromisoformat(date_to))
        except ValueError:
            return Response(
                {"detail": "Dates must use YYYY-MM-DD format."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            page = max(1, int(request.query_params.get("page", "1")))
            page_size = min(100, max(1, int(request.query_params.get("page_size", "25"))))
        except ValueError:
            return Response({"detail": "Page values must be whole numbers."}, status=status.HTTP_400_BAD_REQUEST)
        count = events.count()
        rows = events[(page - 1) * page_size:page * page_size]
        return Response({
            "count": count,
            "page": page,
            "page_size": page_size,
            "results": [
                {
                    "id": event.pk,
                    "created_at": event.created_at.isoformat(),
                    "actor_id": event.actor_id,
                    "actor": (
                        event.actor.get_full_name() or event.actor.username
                        if event.actor else "System"
                    ),
                    "action": event.action,
                    "object_type": event.object_type,
                    "object_id": event.object_id,
                    "details": event.details,
                }
                for event in rows
            ],
        })
