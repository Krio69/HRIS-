from django.urls import path

from attendance.views import (
    AttendanceOptionsView,
    AttendanceRecordDetailView,
    AttendanceRecordsView,
    DailyAttendanceBulkView,
    DailyAttendanceHistoryView,
    DailyAttendanceView,
    MonthlyAttendanceSummaryView,
)

urlpatterns = [
    path("options/", AttendanceOptionsView.as_view(), name="attendance-options"),
    path("daily/", DailyAttendanceView.as_view(), name="daily-attendance"),
    path("daily/bulk/", DailyAttendanceBulkView.as_view(), name="daily-attendance-bulk"),
    path(
        "daily/<int:attendance_id>/history/",
        DailyAttendanceHistoryView.as_view(),
        name="daily-attendance-history",
    ),
    path("monthly-summary/", MonthlyAttendanceSummaryView.as_view(), name="monthly-attendance-summary"),
    path("records/", AttendanceRecordsView.as_view(), name="attendance-records"),
    path("records/<int:record_id>/", AttendanceRecordDetailView.as_view(), name="attendance-record-detail"),
]
