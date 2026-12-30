from django.urls import path

from notifications.views import (
    NotificationPreferencesView,
    NotificationReadView,
    NotificationsView,
    run_scheduled_reminders,
)

urlpatterns = [
    path("", NotificationsView.as_view(), name="notifications"),
    path("cron/reminders/", run_scheduled_reminders, name="cron-reminders"),
    path("preferences/", NotificationPreferencesView.as_view(), name="notification-preferences"),
    path("<int:notification_id>/read/", NotificationReadView.as_view(), name="notification-read"),
]
