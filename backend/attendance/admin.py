from django.contrib import admin

from attendance.models import AttendanceRecord


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "calendar_month",
        "revision",
        "recorded_by",
        "recorded_at",
    )
    readonly_fields = (
        "employee",
        "calendar_month",
        "revision",
        "supersedes",
        "full_day_leave",
        "half_day_leave",
        "sick_leave",
        "total_working_days",
        "total_working_hours",
        "recorded_by",
        "recorded_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
