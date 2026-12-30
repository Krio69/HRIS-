from django.contrib import admin

from audit.services import record_event
from leave.models import LeaveApplication, LeaveDecision, LeaveType


@admin.register(LeaveType)
class LeaveTypeAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name")

    def get_readonly_fields(self, request, obj=None):
        return ("code",) if obj else ()

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        action = "leave.type_updated" if change else "leave.type_created"
        changed_fields = sorted(form.changed_data)
        super().save_model(request, obj, form, change)
        record_event(
            actor=request.user,
            action=action,
            subject=obj,
            details={"changed_fields": changed_fields},
        )


@admin.register(LeaveApplication)
class LeaveApplicationAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "start_date", "end_date", "status")
    list_filter = ("status", "leave_type")
    readonly_fields = [field.name for field in LeaveApplication._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LeaveDecision)
class LeaveDecisionAdmin(admin.ModelAdmin):
    list_display = ("application", "decision", "reviewer", "created_at")
    readonly_fields = [field.name for field in LeaveDecision._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
