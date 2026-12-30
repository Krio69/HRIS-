import logging
import smtplib

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from audit.services import record_event
from notifications.models import Notification, NotificationPreference
from planning.models import Task

logger = logging.getLogger(__name__)

EMAIL_PREFERENCE_FIELD = {
    Notification.EmailCategory.TASK_REVIEWS: "task_reviews",
    Notification.EmailCategory.LEAVE_UPDATES: "leave_updates",
    Notification.EmailCategory.DAILY_WORK_UPDATES: "daily_work_updates",
    Notification.EmailCategory.ATTENDANCE_REMINDERS: "attendance_reminders",
}

EMAIL_SUBJECTS = {
    Notification.Event.REVIEW_REQUESTED: "A task is ready for review",
    Notification.Event.REVIEW_DONE: "Your task review is complete",
    Notification.Event.REVIEW_REMINDER: "A task is waiting for review",
    Notification.Event.REVIEW_ESCALATION: "Task review needs attention",
    Notification.Event.ATTENDANCE_REMINDER: "Attendance entry is due",
    Notification.Event.LEAVE_SUBMITTED: "A leave request needs review",
    Notification.Event.LEAVE_DECIDED: "Your leave request has been updated",
    Notification.Event.LEAVE_CANCELLED: "A leave request was cancelled",
    Notification.Event.DAILY_WORK_SUBMITTED: "Daily work is ready for review",
    Notification.Event.DAILY_WORK_REVIEWED: "Your daily work review is complete",
}


def create_notification(
    *,
    recipient: User,
    actor: User | None,
    task: Task | None = None,
    event: str,
    message: str,
    email_category: str = Notification.EmailCategory.TASK_REVIEWS,
    target_url: str = "",
    dedupe_key: str | None = None,
    send_email: bool = True,
) -> Notification:
    """Create an in-app notice and, unless disabled, a preference-gated email."""
    defaults = {
        "recipient": recipient,
        "actor": actor,
        "task": task,
        "event": event,
        "email_category": email_category,
        "message": message,
        "target_url": target_url,
    }
    if dedupe_key:
        notification, created = Notification.objects.get_or_create(
            dedupe_key=dedupe_key,
            defaults=defaults,
        )
    else:
        notification = Notification.objects.create(**defaults)
        created = True
    if created and send_email:
        transaction.on_commit(
            lambda notification_id=notification.pk: send_notification_email(
                notification_id
            )
        )
    return notification


def send_notification_email(notification_id: int) -> bool:
    """Deliver an approved notification without logging recipient or message data."""
    try:
        notification = Notification.objects.select_related("recipient").get(
            pk=notification_id
        )
    except Notification.DoesNotExist:
        return False

    recipient = notification.recipient
    if not recipient.is_active or not recipient.email or not recipient.email_verified:
        return False
    preferences = NotificationPreference.objects.filter(user=recipient).first()
    preference_field = EMAIL_PREFERENCE_FIELD[notification.email_category]
    if preferences and not getattr(preferences, preference_field):
        return False

    subject = EMAIL_SUBJECTS.get(notification.event, "HRIS notification")
    try:
        return bool(
            send_mail(
                subject=subject,
                message=notification.message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient.email],
                fail_silently=False,
            )
        )
    except (smtplib.SMTPException, OSError) as error:
        logger.warning(
            "Notification email delivery failed.",
            extra={
                "notification_id": notification.pk,
                "error_category": type(error).__name__,
            },
        )
        return False


@transaction.atomic
def update_notification_preferences(*, user: User, changes: dict[str, bool]):
    """Update only the signed-in user's email categories and audit the change."""
    preferences, _ = NotificationPreference.objects.get_or_create(user=user)
    changed_fields = []
    for field, value in changes.items():
        if getattr(preferences, field) != value:
            setattr(preferences, field, value)
            changed_fields.append(field)
    if changed_fields:
        preferences.save(update_fields=[*changed_fields, "updated_at"])
        record_event(
            actor=user,
            action="notifications.preferences_changed",
            subject=preferences,
            details={"changed_fields": sorted(changed_fields)},
        )
    return preferences


def mark_notification_read(*, notification: Notification, recipient: User) -> Notification:
    """Mark a recipient's notification as read without changing its content."""
    if notification.recipient_id != recipient.pk:
        raise ValueError("A user can only mark their own notifications as read.")
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return notification
