from rest_framework import serializers

from accounts.models import EmployeeProfile
from calendar_app.models import CalendarMonth
from evaluation.models import EvaluationConfig, MonthlyEvaluation


class EvaluationConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = EvaluationConfig
        fields = (
            "id",
            "effective_from",
            "work_plan_weight",
            "time_commitment_weight",
            "innovation_weight",
            "teamwork_weight",
            "half_day_leave_factor",
            "grade_a_minimum",
            "grade_b_minimum",
            "grade_c_minimum",
            "rounding_precision",
            "weekly_task_limit",
            "employees_can_view_provisional",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class EvaluationStartSerializer(serializers.Serializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee",
        queryset=EmployeeProfile.objects.all(),
    )
    calendar_month_id = serializers.PrimaryKeyRelatedField(
        source="calendar_month",
        queryset=CalendarMonth.objects.all(),
    )


class EvaluationUpdateSerializer(serializers.Serializer):
    innovation_score = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    teamwork_score = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    supervisor_comment = serializers.CharField(
        max_length=4000,
        required=False,
        allow_blank=True,
    )
    review_date = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide at least one evaluation field to update.")
        return attrs


class EvaluationUnlockSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000, allow_blank=False)


class MonthlyEvaluationSerializer(serializers.ModelSerializer):
    employee_name = serializers.SerializerMethodField()
    calendar_month = serializers.SerializerMethodField()
    input_snapshot = serializers.JSONField(read_only=True)

    class Meta:
        model = MonthlyEvaluation
        fields = (
            "id",
            "employee",
            "employee_name",
            "calendar_month",
            "revision",
            "supersedes",
            "config",
            "attendance_record",
            "work_plan_score",
            "time_commitment_score",
            "innovation_score",
            "teamwork_score",
            "total_score",
            "grade",
            "supervisor_comment",
            "review_date",
            "status",
            "input_snapshot",
            "created_by",
            "finalised_by",
            "finalised_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_employee_name(self, evaluation):
        user = evaluation.employee.user
        return user.get_full_name() or user.username

    def get_calendar_month(self, evaluation):
        month = evaluation.calendar_month
        return {
            "id": month.pk,
            "name": month.name,
            "bs_year": month.bs_year,
            "month_number": month.month_number,
        }
