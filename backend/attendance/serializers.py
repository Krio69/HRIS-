from decimal import Decimal

from rest_framework import serializers

from accounts.models import EmployeeProfile
from attendance.models import AttendanceHistory, AttendanceRecord, DailyAttendance
from attendance.services import evaluation_config_for_month
from calendar_app.models import CalendarMonth


class AttendanceRecordInputSerializer(serializers.Serializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee",
        queryset=EmployeeProfile.objects.all(),
    )
    calendar_month_id = serializers.PrimaryKeyRelatedField(
        source="calendar_month",
        queryset=CalendarMonth.objects.all(),
    )
    full_day_leave = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0)
    half_day_leave = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0)
    sick_leave = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0)
    total_working_days = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0)
    total_working_hours = serializers.DecimalField(max_digits=7, decimal_places=2, min_value=0)


class AttendanceRecordSerializer(serializers.ModelSerializer):
    employee_id = serializers.IntegerField(read_only=True)
    employee_name = serializers.SerializerMethodField()
    calendar_month = serializers.SerializerMethodField()
    supersedes_id = serializers.IntegerField(read_only=True)
    present_days = serializers.SerializerMethodField()
    attendance_percentage = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceRecord
        fields = (
            "id",
            "employee_id",
            "employee_name",
            "calendar_month",
            "revision",
            "supersedes_id",
            "full_day_leave",
            "half_day_leave",
            "sick_leave",
            "total_working_days",
            "total_working_hours",
            "present_days",
            "absent_days",
            "half_days",
            "attendance_percentage",
            "source",
            "recorded_by",
            "recorded_at",
        )
        read_only_fields = fields

    def get_employee_name(self, record):
        user = record.employee.user
        return user.get_full_name() or user.username

    def get_calendar_month(self, record):
        month = record.calendar_month
        return {
            "id": month.pk,
            "name": month.name,
            "bs_year": month.bs_year,
            "month_number": month.month_number,
        }

    def get_present_days(self, record):
        config = evaluation_config_for_month(record.calendar_month)
        return str(record.present_days(config.half_day_leave_factor))

    def get_attendance_percentage(self, record):
        config = evaluation_config_for_month(record.calendar_month)
        present = record.present_days(config.half_day_leave_factor)
        return str(
            (present / record.total_working_days * 100).quantize(Decimal("0.01"))
        )


class DailyAttendanceInputSerializer(serializers.Serializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee",
        queryset=EmployeeProfile.objects.all(),
    )
    status = serializers.ChoiceField(choices=DailyAttendance.Status.choices)
    check_in = serializers.TimeField(required=False, allow_null=True)
    check_out = serializers.TimeField(required=False, allow_null=True)
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=500)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)


class BulkDailyAttendanceInputSerializer(serializers.Serializer):
    attendance_date = serializers.DateField()
    records = DailyAttendanceInputSerializer(many=True, allow_empty=False)


class DailyAttendanceSerializer(serializers.ModelSerializer):
    employee_id = serializers.IntegerField(read_only=True)
    employee_name = serializers.SerializerMethodField()
    employee_username = serializers.CharField(source="employee.user.username", read_only=True)
    department = serializers.CharField(source="employee.department.name", read_only=True, allow_null=True)
    designation = serializers.CharField(source="employee.designation.name", read_only=True, allow_null=True)
    employee_type = serializers.CharField(source="employee.employee_type", read_only=True, allow_null=True)

    class Meta:
        model = DailyAttendance
        fields = (
            "id",
            "employee_id",
            "employee_name",
            "employee_username",
            "department",
            "designation",
            "employee_type",
            "attendance_date",
            "status",
            "check_in",
            "check_out",
            "working_hours",
            "remarks",
            "recorded_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_employee_name(self, record):
        user = record.employee.user
        return user.get_full_name() or user.username


class AttendanceHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceHistory
        fields = (
            "id",
            "previous_status",
            "new_status",
            "previous_values",
            "new_values",
            "changed_by",
            "changed_by_name",
            "reason",
            "changed_at",
        )

    def get_changed_by_name(self, history):
        user = history.changed_by
        return user.get_full_name() or user.username
