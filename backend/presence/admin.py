from django.contrib import admin

from presence.models import PresenceSession


@admin.register(PresenceSession)
class PresenceSessionAdmin(admin.ModelAdmin):
    """Read-only view: sessions change only through the audited service layer."""

    list_display = ("user", "checked_in_at", "checked_out_at")
    list_filter = ("checked_in_at",)
    search_fields = ("user__username", "user__first_name", "user__last_name")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
