from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange
from messaging.room_services import (
    get_membership,
    mark_room_read,
    member_names,
    new_room_messages,
    read_markers,
    room_summary,
    send_room_message,
)
from messaging.serializers import (
    PollSerializer,
    ReadRoomSerializer,
    RoomMessageSerializer,
    SendMessageSerializer,
    SendRoomMessageSerializer,
    StaffMessageSerializer,
    snippet,
)
from messaging.services import (
    chat_people,
    online_user_ids,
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
        online_ids = online_user_ids(request.user)
        latest = max(unread.values(), key=lambda row: row["latest_id"], default=None)
        return Response(
            {
                "unread_total": sum(row["count"] for row in unread.values()),
                "latest_unread": (
                    {"id": latest["latest_id"], "sender_id": latest["sender_id"]}
                    if latest
                    else None
                ),
                "people": chat_people(unread, online_ids),
                "messages": messages,
                "room": self._room(request, serializer.validated_data.get("room_after"), online_ids),
            }
        )

    @staticmethod
    def _room(request, after: int | None, online_ids: set[int]) -> dict:
        membership = get_membership(request.user)
        room = room_summary(membership, online_ids)
        if room["latest"]:
            room["latest"]["text"] = snippet(room["latest"]["text"])
        # Reading is confirmed separately, once the messages are actually on screen.
        room["messages"] = None if after is None else RoomMessageSerializer(
            new_room_messages(membership, after), many=True, context={"request": request}
        ).data
        room["reads"] = None if after is None else read_markers(membership)
        return room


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


class SendRoomMessageView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "staff_message"

    def post(self, request):
        serializer = SendRoomMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            message = send_room_message(
                membership=get_membership(request.user),
                text=serializer.validated_data["message_text"],
                reply_to_id=serializer.validated_data.get("reply_to_message_id"),
            )
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            RoomMessageSerializer(message, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ReadRoomView(APIView):
    """Mark the Everyone room as read for the signed-in person, up to one message."""

    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def post(self, request):
        serializer = ReadRoomSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        unread = mark_room_read(
            get_membership(request.user), serializer.validated_data["message_id"]
        )
        return Response({"unread": unread})


class RoomMembersView(APIView):
    """The people who can be @mentioned in the Everyone room."""

    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def get(self, request):
        return Response(member_names(get_membership(request.user)))
