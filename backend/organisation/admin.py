from django.contrib import admin

from organisation.models import Department, Designation, SupervisorAssignment

admin.site.register(Department)
admin.site.register(Designation)


@admin.register(SupervisorAssignment)
class SupervisorAssignmentAdmin(admin.ModelAdmin):
    list_display = ("employee", "supervisor", "valid_from", "valid_to")
    readonly_fields = ("employee", "supervisor", "valid_from", "valid_to", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
