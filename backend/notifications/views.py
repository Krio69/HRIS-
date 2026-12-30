from django.http import Http404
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
