from django.contrib import admin

from planning.models import (
    Initiative,
    MonthlyComment,
    MonthlyFocus,
    MonthlyPlan,
    ProgressEntry,
    Task,
    TaskRevision,
    TodoItem,
    WeeklyPlan,
)


class NoDeleteAdmin(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(MonthlyPlan, NoDeleteAdmin)
admin.site.register(MonthlyFocus, NoDeleteAdmin)
admin.site.register(TodoItem, NoDeleteAdmin)
admin.site.register(Initiative, NoDeleteAdmin)
admin.site.register(WeeklyPlan, NoDeleteAdmin)
admin.site.register(Task, NoDeleteAdmin)
admin.site.register(TaskRevision, NoDeleteAdmin)
admin.site.register(ProgressEntry, NoDeleteAdmin)
admin.site.register(MonthlyComment, NoDeleteAdmin)
