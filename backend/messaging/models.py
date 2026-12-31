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


class ChatRoom(models.Model):
    """A shared conversation. Direct messages stay in StaffMessage."""

    class Type(models.TextChoices):
        GROUP = "group", "Group"

    EVERYONE = "Everyone"

    type = models.CharField(max_length=20, choices=Type.choices, default=Type.GROUP)
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "chat_rooms"
        constraints = [
            models.UniqueConstraint(fields=["type", "name"], name="unique_chat_room_name"),
        ]

    def __str__(self) -> str:
        return self.name


class ChatRoomMember(models.Model):
    """One person's place in a room, and how far they have read."""

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="members")
    # Goes with the account, like StaffLastSeen: joining alone is not history.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_memberships",
    )
    # A plain number, so that removing a message never changes who has read what.
    last_read_message_id = models.PositiveBigIntegerField(default=0)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "chat_room_members"
        constraints = [
            models.UniqueConstraint(fields=["room", "user"], name="unique_chat_room_member"),
        ]


class ChatRoomMessage(models.Model):
    room = models.ForeignKey(ChatRoom, on_delete=models.PROTECT, related_name="messages")
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="chat_room_messages",
    )
    message_text = models.TextField(max_length=StaffMessage.MAX_LENGTH)
    # Together these tell a reply to a deleted message from a message that replies to nothing.
    is_reply = models.BooleanField(default=False)
    reply_to_message = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        related_name="replies",
        null=True,
        blank=True,
    )
    mentions = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="chat_mentions",
        blank=True,
        db_table="chat_room_message_mentions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "chat_room_messages"
        ordering = ["pk"]
        indexes = [models.Index(fields=["room", "id"], name="chat_room_message_idx")]

    def __str__(self) -> str:
        return f"Room message {self.pk}"
