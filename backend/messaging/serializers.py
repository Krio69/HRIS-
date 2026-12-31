from rest_framework import serializers

from messaging.models import StaffMessage


class PollSerializer(serializers.Serializer):
    """person_id is the open thread, if any; after is the newest message already shown."""

    person_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    after = serializers.IntegerField(required=False, default=0, min_value=0)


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
