from rest_framework import serializers

from messaging.models import ChatRoomMessage, StaffMessage
from messaging.services import display_name, person_detail

SNIPPET_LENGTH = 120


class PollSerializer(serializers.Serializer):
    """person_id is the open thread, if any; after is the newest message already shown."""

    person_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    after = serializers.IntegerField(required=False, default=0, min_value=0)
    # The same for the Everyone room; only sent while that room is open.
    room_after = serializers.IntegerField(required=False, allow_null=True, min_value=0)


class SendMessageSerializer(serializers.Serializer):
    receiver_id = serializers.IntegerField(min_value=1)
    message_text = serializers.CharField(max_length=StaffMessage.MAX_LENGTH)
    context_topic = serializers.CharField(
        max_length=120, required=False, allow_blank=True, allow_null=True
    )


class StaffMessageSerializer(serializers.ModelSerializer):
    mine = serializers.SerializerMethodField()

    class Meta:
        model = StaffMessage
        fields = ("id", "mine", "message_text", "context_topic", "is_read", "created_at")
        read_only_fields = fields

    def get_mine(self, message) -> bool:
        return message.sender_id == self.context["request"].user.pk


class SendRoomMessageSerializer(serializers.Serializer):
    message_text = serializers.CharField(max_length=ChatRoomMessage.message_text.field.max_length)
    reply_to_message_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class ReadRoomSerializer(serializers.Serializer):
    message_id = serializers.IntegerField(min_value=1)


def snippet(text: str) -> str:
    """The start of a message on one line."""
    line = " ".join(text.split())
    return line if len(line) <= SNIPPET_LENGTH else f"{line[:SNIPPET_LENGTH - 1].rstrip()}…"


class RoomMessageSerializer(serializers.ModelSerializer):
    mine = serializers.SerializerMethodField()
    sender = serializers.SerializerMethodField()
    reply_to = serializers.SerializerMethodField()

    class Meta:
        model = ChatRoomMessage
        fields = ("id", "mine", "sender", "message_text", "reply_to", "created_at")
        read_only_fields = fields

    def get_mine(self, message) -> bool:
        return message.sender_id == self.context["request"].user.pk

    def get_sender(self, message) -> dict:
        # HRIS keeps no profile pictures; the widget draws the initial of the name instead.
        sender = message.sender
        return {"id": sender.pk, "name": display_name(sender), "detail": person_detail(sender)}

    def get_reply_to(self, message) -> dict | None:
        if not message.is_reply:
            return None
        parent = message.reply_to_message
        if parent is None:
            return {"id": None, "sender_name": "", "text": "", "deleted": True}
        return {
            "id": parent.pk,
            "sender_name": display_name(parent.sender),
            "text": snippet(parent.message_text),
            "deleted": False,
        }
