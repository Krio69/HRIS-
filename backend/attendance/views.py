from datetime import date

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import EmployeeProfile
from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.role_services import has_permission
from accounts.scopes import scope_employee_profiles
from attendance.models import AttendanceHistory, AttendanceRecord, DailyAttendance
from attendance.serializers import (
    AttendanceHistorySerializer,
    AttendanceRecordInputSerializer,
    AttendanceRecordSerializer,
    BulkDailyAttendanceInputSerializer,
    DailyAttendanceSerializer,
)
from attendance.services import (
    daily_attendance_for_date,
    record_attendance,
    record_daily_attendance,
    scoped_attendance_records,
)
from calendar_app.models import CalendarMonth


def _service_error(error: DjangoValidationError) -> Response:
    detail = error.message_dict if hasattr(error, "message_dict") else error.messages
    return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


class AttendanceOptionsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = (
        "attendance.view_own",
        "attendance.view_team",
        "attendance.view_all",
        "attendance.manage",
    )

    def get(self, request):
        employees = EmployeeProfile.objects.filter(user__is_active=True).select_related(
            "user", "department", "designation",
        )
        if not has_permission(request.user, "attendance.manage"):
            employees = scope_employee_profiles(
                employees,
                request.user,
                own_permission="attendance.view_own",
                team_permissions=("attendance.view_team",),
                all_permission="attendance.view_all",
            )
        employees = employees.order_by("user__last_name", "user__first_name")
        months = CalendarMonth.objects.order_by("-bs_year", "month_number")
        return Response(
            {
                "employees": [
                    {
                        "id": employee.pk,
                        "name": employee.user.get_full_name() or employee.user.username,
                        "is_active": employee.user.is_active,
                        "username": employee.user.username,
                        "department": employee.department.name if employee.department_id else "",
                        "designation": employee.designation.name if employee.designation_id else "",
                        "employee_type": employee.employee_type or "",
                        "started_on": employee.started_on,
                    }
                    for employee in employees
                ],
                "months": [
                    {
                        "id": month.pk,
                        "name": month.name,
                        "bs_year": month.bs_year,
                        "month_number": month.month_number,
                    }
                    for month in months
                ],
            }
        )


class AttendanceRecordsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": (
            "attendance.view_own",
            "attendance.view_team",
            "attendance.view_all",
            "attendance.manage",
        ),
        "POST": "attendance.manage",
    }

    def get(self, request):
        records = scoped_attendance_records(request.user).order_by(
            "employee_id",
            "calendar_month__bs_year",
            "calendar_month__month_number",
            "revision",
        )
        employee_id = request.query_params.get("employee_id")
        month_id = request.query_params.get("calendar_month_id")
        if employee_id:
            records = records.filter(employee_id=employee_id)
        if month_id:
            records = records.filter(calendar_month_id=month_id)
        return Response(AttendanceRecordSerializer(records, many=True).data)

    def post(self, request):
        serializer = AttendanceRecordInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = record_attendance(actor=request.user, **serializer.validated_data)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(
            AttendanceRecordSerializer(record).data,
            status=status.HTTP_201_CREATED,
        )


class DailyAttendanceView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = (
        "attendance.view_own",
        "attendance.view_team",
        "attendance.view_all",
        "attendance.manage",
    )

    def get(self, request):
        date_value = request.query_params.get("date")
        try:
            attendance_date = date.fromisoformat(date_value) if date_value else timezone.localdate()
        except ValueError:
            return Response(
                {"detail": "Enter a valid attendance date."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rows = daily_attendance_for_date(request.user, attendance_date)
        employees = []
        counts = {choice[0]: 0 for choice in DailyAttendance.Status.choices}
        saved_count = 0
        for row in rows:
            employee = row["employee"]
            attendance = row["attendance"]
            suggested_status = row["suggested_status"]
            current_status = attendance.status if attendance else suggested_status
            if attendance:
                saved_count += 1
            if current_status:
                counts[current_status] += 1
            employees.append(
                {
                    "id": employee.pk,
                    "name": employee.user.get_full_name() or employee.user.username,
                    "username": employee.user.username,
                    "department": employee.department.name if employee.department_id else "",
                    "designation": employee.designation.name if employee.designation_id else "",
                    "employee_type": employee.employee_type or "",
                    "started_on": employee.started_on,
                    "status": current_status,
                    "suggested_status": suggested_status,
                    "approved_leave": row["approved_leave"],
                    "is_working_day": row["is_working_day"],
                    "saved": attendance is not None,
                    "attendance": (
                        DailyAttendanceSerializer(attendance).data if attendance else None
                    ),
                }
            )
        return Response(
            {
                "attendance_date": attendance_date,
                "employees": employees,
                "summary": {
                    "employees": len(employees),
                    "saved": saved_count,
                    "not_recorded": sum(1 for employee in employees if employee["status"] is None),
                    "statuses": counts,
                },
            }
        )


class DailyAttendanceBulkView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "attendance.manage"

    def post(self, request):
        serializer = BulkDailyAttendanceInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                records = [
                    record_daily_attendance(
                        actor=request.user,
                        attendance_date=serializer.validated_data["attendance_date"],
                        **item,
                    )
                    for item in serializer.validated_data["records"]
                ]
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(
            DailyAttendanceSerializer(records, many=True).data,
            status=status.HTTP_200_OK,
        )


class DailyAttendanceHistoryView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = (
        "attendance.view_own",
        "attendance.view_team",
        "attendance.view_all",
        "attendance.manage",
    )

    def get(self, request, attendance_id: int):
        attendance = DailyAttendance.objects.select_related("employee").filter(
            pk=attendance_id
        ).first()
        if attendance is None:
            raise Http404
        employees = scope_employee_profiles(
            EmployeeProfile.objects.filter(pk=attendance.employee_id),
            request.user,
            own_permission="attendance.view_own",
            team_permissions=("attendance.view_team",),
            all_permission="attendance.view_all",
        )
        if not employees.exists() and not has_permission(request.user, "attendance.manage"):
            raise Http404
        history = AttendanceHistory.objects.filter(attendance=attendance).select_related(
            "changed_by"
        )
        return Response(AttendanceHistorySerializer(history, many=True).data)


class MonthlyAttendanceSummaryView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = (
        "attendance.view_own",
        "attendance.view_team",
        "attendance.view_all",
        "attendance.manage",
    )

    def get(self, request):
        employee_id = request.query_params.get("employee_id")
        month_id = request.query_params.get("calendar_month_id")
        if not employee_id or not month_id:
            return Response(
                {"detail": "Choose an employee and Nepali month."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        employees = scope_employee_profiles(
            EmployeeProfile.objects.all(),
            request.user,
            own_permission="attendance.view_own",
            team_permissions=("attendance.view_team",),
            all_permission="attendance.view_all",
        )
        if has_permission(request.user, "attendance.manage"):
            employees = EmployeeProfile.objects.all()
        try:
            employee = employees.select_related(
                "user", "department", "designation"
            ).get(pk=employee_id)
            calendar_month = CalendarMonth.objects.get(pk=month_id)
        except (EmployeeProfile.DoesNotExist, CalendarMonth.DoesNotExist) as error:
            raise Http404 from error
        record = AttendanceRecord.objects.filter(
            employee=employee,
            calendar_month=calendar_month,
        ).order_by("-revision").first()
        daily_records = DailyAttendance.objects.filter(
            employee=employee,
            attendance_date__gte=calendar_month.ad_start,
            attendance_date__lte=calendar_month.ad_end,
        ).order_by("attendance_date")
        return Response(
            {
                "employee": {
                    "id": employee.pk,
                    "name": employee.user.get_full_name() or employee.user.username,
                    "username": employee.user.username,
                },
                "calendar_month": {
                    "id": calendar_month.pk,
                    "name": calendar_month.name,
                    "bs_year": calendar_month.bs_year,
                },
                "summary": AttendanceRecordSerializer(record).data if record else None,
                "daily_records": DailyAttendanceSerializer(daily_records, many=True).data,
            }
        )


class AttendanceRecordDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": (
            "attendance.view_own",
            "attendance.view_team",
            "attendance.view_all",
            "attendance.manage",
        ),
    }

    def get(self, request, record_id: int):
        try:
            record = scoped_attendance_records(request.user).get(pk=record_id)
        except AttendanceRecord.DoesNotExist as error:
            raise Http404 from error
        return Response(AttendanceRecordSerializer(record).data)
