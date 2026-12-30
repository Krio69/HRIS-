from rest_framework import serializers

from leave.models import LeaveApplication, LeaveDecision, LeaveType


class LeaveTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveType
        fields = ("id", "code", "name")
        read_only_fields = fields


class LeaveRequestCreateSerializer(serializers.Serializer):
    leave_type_id = serializers.PrimaryKeyRelatedField(
        source="leave_type",
        queryset=LeaveType.objects.filter(is_active=True),
    )
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    reason = serializers.CharField(max_length=2000, trim_whitespace=True)


class LeaveDecisionReadSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()

    class Meta:
        model = LeaveDecision
        fields = ("id", "decision", "reason", "reviewer_name", "created_at")
        read_only_fields = fields

    def get_reviewer_name(self, decision):
        return decision.reviewer.get_full_name() or decision.reviewer.username


class LeaveApplicationSerializer(serializers.ModelSerializer):
    employee_id = serializers.IntegerField(read_only=True)
    employee_name = serializers.SerializerMethodField()
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    decided_by_name = serializers.SerializerMethodField()
    decisions = LeaveDecisionReadSerializer(many=True, read_only=True)

    class Meta:
        model = LeaveApplication
        fields = (
            "id",
            "employee_id",
            "employee_name",
            "leave_type",
            "leave_type_name",
            "start_date",
            "end_date",
            "reason",
            "status",
            "decision_reason",
            "submitted_at",
            "decided_by_name",
            "decided_at",
            "cancelled_at",
            "decisions",
        )
        read_only_fields = fields

    def get_employee_name(self, application):
        user = application.employee.user
        return user.get_full_name() or user.username

    def get_decided_by_name(self, application):
        if not application.decided_by:
            return None
        return application.decided_by.get_full_name() or application.decided_by.username


class LeaveDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=LeaveDecision.Decision.choices)
    reason = serializers.CharField(max_length=2000, required=False, allow_blank=True)
