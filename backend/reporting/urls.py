from django.urls import path

from reporting.views import (
    MonthExportView,
    RoleDashboardView,
    SupervisorTimelinessView,
    YearExportView,
)

urlpatterns = [
    path("dashboard/", RoleDashboardView.as_view(), name="role-dashboard"),
    path("timeliness/", SupervisorTimelinessView.as_view(), name="supervisor-timeliness"),
    path("export/month/", MonthExportView.as_view(), name="month-workbook-export"),
    path("export/year/", YearExportView.as_view(), name="year-workbook-export"),
]
