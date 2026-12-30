from django.urls import path

from notifications.views import (
    NotificationPreferencesView,
    NotificationReadView,
    NotificationsView,
)

urlpatterns = [
    path("", NotificationsView.as_view(), name="notifications"),
    path("preferences/", NotificationPreferencesView.as_view(), name="notification-preferences"),
    path("<int:notification_id>/read/", NotificationReadView.as_view(), name="notification-read"),
]
