from django.contrib import admin

from review.models import ReviewRecord


@admin.register(ReviewRecord)
class ReviewRecordAdmin(admin.ModelAdmin):
    list_display = ("task", "revision_number", "reviewer", "decision", "created_at")
    readonly_fields = ("task", "revision_number", "reviewer", "decision", "comment", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
