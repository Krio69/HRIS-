from django.urls import path

from messaging.views import (
    ChatPollView,
    ReadRoomView,
    RoomMembersView,
    SendMessageView,
    SendRoomMessageView,
)

urlpatterns = [
    path("", SendMessageView.as_view(), name="staff-message-send"),
    path("poll/", ChatPollView.as_view(), name="staff-message-poll"),
    path("everyone/", SendRoomMessageView.as_view(), name="everyone-send"),
    path("everyone/read/", ReadRoomView.as_view(), name="everyone-read"),
    path("everyone/members/", RoomMembersView.as_view(), name="everyone-members"),
]
