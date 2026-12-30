import hmac
from io import StringIO

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange
from notifications.models import Notification, NotificationPreference
from notifications.services import (
    mark_notification_read,
    update_notification_preferences,
)


class NotificationSerializer(serializers.ModelSerializer):
    task_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Notification
        fields = (
            "id",
            "event",
            "message",
            "task_id",
            "target_url",
            "created_at",
            "read_at",
        )
        read_only_fields = fields


class NotificationsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def get(self, request):
        notifications = Notification.objects.filter(recipient=request.user).select_related("task")
        return Response(NotificationSerializer(notifications[:100], many=True).data)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def post(self, request, notification_id: int):
        try:
            notification = Notification.objects.get(pk=notification_id, recipient=request.user)
        except Notification.DoesNotExist as error:
            raise Http404 from error
        mark_notification_read(notification=notification, recipient=request.user)
        return Response(NotificationSerializer(notification).data)


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = (
            "task_reviews",
            "leave_updates",
            "daily_work_updates",
            "attendance_reminders",
        )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Choose at least one preference to update.")
        return attrs


class NotificationPreferencesView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def get(self, request):
        preferences, _ = NotificationPreference.objects.get_or_create(user=request.user)
        return Response(NotificationPreferenceSerializer(preferences).data)

    def patch(self, request):
        serializer = NotificationPreferenceSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        preferences = update_notification_preferences(
            user=request.user,
            changes=serializer.validated_data,
        )
        return Response(NotificationPreferenceSerializer(preferences).data)


REMINDER_LOCK = "hris:cron:reminders"
# Longer than the longest a Vercel function may run by default (300 seconds).
REMINDER_LOCK_SECONDS = 600


@require_GET
def run_scheduled_reminders(request):
    """Run the daily reminders for Vercel Cron, which sends CRON_SECRET as a bearer token.

    The lock stops overlapping runs. Repeated runs are also safe because each reminder has
    a unique dedupe key in the database.
    """
    expected = f"Bearer {settings.CRON_SECRET}".encode()
    supplied = request.headers.get("Authorization", "").encode()
    if not settings.CRON_SECRET or not hmac.compare_digest(supplied, expected):
        return JsonResponse({"detail": "Not authorized."}, status=401)
    if not cache.add(REMINDER_LOCK, 1, timeout=REMINDER_LOCK_SECONDS):
        return JsonResponse({"detail": "Reminders are already running."}, status=409)
    try:
        output = StringIO()
        call_command("send_phase5_reminders", stdout=output, no_color=True)
    finally:
        cache.delete(REMINDER_LOCK)
    return JsonResponse({"detail": output.getvalue().strip()})
