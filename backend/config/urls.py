from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.auth_urls")),
    path("api/accounts/", include("accounts.urls")),
    path("api/organisation/", include("organisation.urls")),
    path("api/planning/", include("planning.urls")),
    path("api/review/", include("review.urls")),
    path("api/notifications/", include("notifications.urls")),
    path("api/messages/", include("messaging.urls")),
    path("api/attendance/", include("attendance.urls")),
    path("api/presence/", include("presence.urls")),
    path("api/calendar/", include("calendar_app.urls")),
    path("api/leave/", include("leave.urls")),
    path("api/evaluations/", include("evaluation.urls")),
    path("api/reporting/", include("reporting.urls")),
    path("api/audit/", include("audit.urls")),
]
