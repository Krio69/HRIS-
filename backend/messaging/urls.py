from django.urls import path

from messaging.views import ChatPollView, SendMessageView

urlpatterns = [
    path("", SendMessageView.as_view(), name="staff-message-send"),
    path("poll/", ChatPollView.as_view(), name="staff-message-poll"),
]
