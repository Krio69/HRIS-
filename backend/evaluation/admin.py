from django.contrib import admin

from evaluation.models import EvaluationConfig, MonthlyEvaluation


@admin.register(EvaluationConfig)
class EvaluationConfigAdmin(admin.ModelAdmin):
    list_display = (
        "effective_from",
        "weekly_task_limit",
        "work_plan_weight",
        "time_commitment_weight",
        "innovation_weight",
        "teamwork_weight",
    )
    ordering = ("-effective_from",)

    def has_add_permission(self, request):
        return bool(request.user.is_superuser)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MonthlyEvaluation)
class MonthlyEvaluationAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "calendar_month",
        "revision",
        "status",
        "total_score",
        "grade",
    )
    readonly_fields = tuple(field.name for field in MonthlyEvaluation._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
