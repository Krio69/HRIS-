from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Event(models.TextChoices):
        REVIEW_REQUESTED = "review_requested", "Review requested"
        REVIEW_DONE = "review_done", "Review completed"
        REVIEW_REMINDER = "review_reminder", "Review reminder"
        REVIEW_ESCALATION = "review_escalation", "Review escalation"
        ATTENDANCE_REMINDER = "attendance_reminder", "Attendance reminder"
        LEAVE_SUBMITTED = "leave_submitted", "Leave request submitted"
        LEAVE_DECIDED = "leave_decided", "Leave request decided"
        LEAVE_CANCELLED = "leave_cancelled", "Leave request cancelled"
        DAILY_WORK_SUBMITTED = "daily_work_submitted", "Daily work submitted"
        DAILY_WORK_REVIEWED = "daily_work_reviewed", "Daily work reviewed"
        PRESENCE_CHECKED_IN = "presence_checked_in", "Employee came online"
        PRESENCE_CHECKED_OUT = "presence_checked_out", "Employee checked out"
        PROFILE_SUBMITTED = "profile_submitted", "Employee profile submitted"
        PROFILE_REVIEWED = "profile_reviewed", "Employee profile reviewed"

    class EmailCategory(models.TextChoices):
        TASK_REVIEWS = "task_reviews", "Task reviews"
        LEAVE_UPDATES = "leave_updates", "Leave updates"
        DAILY_WORK_UPDATES = "daily_work_updates", "Daily work updates"
        ATTENDANCE_REMINDERS = "attendance_reminders", "Attendance reminders"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_notifications",
        null=True,
        blank=True,
    )
    task = models.ForeignKey(
        "planning.Task",
        on_delete=models.PROTECT,
        related_name="notifications",
        null=True,
        blank=True,
    )
    event = models.CharField(max_length=32, choices=Event.choices)
    email_category = models.CharField(
        max_length=32,
        choices=EmailCategory.choices,
        default=EmailCategory.TASK_REVIEWS,
    )
    message = models.CharField(max_length=250)
    target_url = models.CharField(max_length=250, blank=True)
    dedupe_key = models.CharField(max_length=255, null=True, blank=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class NotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notification_preferences",
    )
    task_reviews = models.BooleanField(default=True)
    leave_updates = models.BooleanField(default=True)
    daily_work_updates = models.BooleanField(default=True)
    attendance_reminders = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Notification preferences for {self.user_id}"
