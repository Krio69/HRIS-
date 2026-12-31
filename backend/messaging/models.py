from django.conf import settings
from django.db import models


class StaffLastSeen(models.Model):
    """When a signed-in person's HRIS page last reported in. Not a Check-In record."""

    # Goes with the account: it is live state, not history worth keeping.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="staff_last_seen",
    )
    last_seen_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "staff_last_seen"


class StaffMessage(models.Model):
    """One private message between two staff members."""

    MAX_LENGTH = 2000

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="staff_messages_sent",
    )
    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="staff_messages_received",
    )
    message_text = models.TextField(max_length=MAX_LENGTH)
    # The HRIS page the sender was on when they started the chat.
    context_topic = models.CharField(max_length=120, null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "staff_messages"
        ordering = ["pk"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(sender=models.F("receiver")),
                name="staff_message_not_to_self",
            ),
        ]
        indexes = [
            models.Index(fields=["sender", "receiver", "id"], name="staff_message_thread_idx"),
            models.Index(
                fields=["receiver", "sender"],
                condition=models.Q(is_read=False),
                name="staff_message_unread_idx",
            ),
        ]

    def __str__(self) -> str:
        # Never include the text: this appears in admin pages and logs.
        return f"Message {self.pk}"
