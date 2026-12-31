from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange
from messaging.serializers import (
    PollSerializer,
    SendMessageSerializer,
    StaffMessageSerializer,
)
from messaging.services import (
    chat_people,
    read_thread,
    record_heartbeat,
    send_message,
    unread_by_sender,
)


class ChatPollView(APIView):
    """One regular request: reports the person online and returns everything new."""

    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def post(self, request):
        serializer = PollSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        person_id = serializer.validated_data.get("person_id")
        record_heartbeat(request.user)

        # Read the open thread first, so its messages do not count as unread.
        messages = None
        if person_id:
            messages = StaffMessageSerializer(
                read_thread(
                    reader=request.user,
                    person_id=person_id,
                    after=serializer.validated_data["after"],
                ),
                many=True,
                context={"request": request},
            ).data

        unread = unread_by_sender(request.user)
        latest = max(unread.values(), key=lambda row: row["latest_id"], default=None)
        return Response(
            {
                "unread_total": sum(row["count"] for row in unread.values()),
                "latest_unread": (
                    {"id": latest["latest_id"], "sender_id": latest["sender_id"]}
                    if latest
                    else None
                ),
                "people": chat_people(request.user, unread),
                "messages": messages,
            }
        )


class SendMessageView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "staff_message"

    def post(self, request):
        serializer = SendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            message = send_message(
                sender=request.user,
                receiver_id=values["receiver_id"],
                text=values["message_text"],
                topic=values.get("context_topic") or "",
            )
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            StaffMessageSerializer(message, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )
