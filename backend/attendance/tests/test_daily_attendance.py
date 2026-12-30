from datetime import date, time, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from attendance.models import AttendanceHistory, AttendanceRecord, DailyAttendance
from attendance.services import record_daily_attendance, recalculate_monthly_attendance
from calendar_app.models import CalendarDay, CalendarMonth, Holiday
from leave.models import LeaveApplication, LeaveType
from leave.services import cancel_leave_request, decide_leave_request
from organisation.models import Department, SupervisorAssignment


def _working_date():
    current = timezone.localdate()
    while current.weekday() == 5 or Holiday.objects.filter(ad_date=current).exists():
        current += timedelta(days=1)
    return current


def _month_for(ad_date):
    return CalendarMonth.objects.create(
        bs_year=2083,
        month_number=1,
        name="Baisakh",
        ad_start=ad_date.replace(day=1),
        ad_end=(ad_date.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1),
    )


def _hr():
    user = create_test_user(username="daily-attendance-hr", must_change_password=False)
    user.groups.add(Group.objects.get(name="HR Administrator"))
    return user


def _employee(username):
    user = create_test_user(username=username, must_change_password=False)
    user.groups.add(Group.objects.get(name="Employee"))
    return user, EmployeeProfile.objects.create(user=user)


@pytest.mark.django_db
def test_daily_attendance_correction_is_audited_and_updates_monthly_revision():
    actor = _hr()
    _, employee = _employee("daily-attendance-employee")
    attendance_date = _working_date()
    month = _month_for(attendance_date)

    created = record_daily_attendance(
        actor=actor,
        employee=employee,
        attendance_date=attendance_date,
        status=DailyAttendance.Status.PRESENT,
        check_in=time(9),
        check_out=time(17),
    )
    initial_month = AttendanceRecord.objects.get(employee=employee, calendar_month=month)
    assert initial_month.source == "daily"
    assert initial_month.total_working_hours == Decimal("8.00")
    assert initial_month.daily_present_days == Decimal("1")

    updated = record_daily_attendance(
        actor=actor,
        employee=employee,
        attendance_date=attendance_date,
        status=DailyAttendance.Status.ABSENT,
        reason="Corrected after checking the sign-in sheet.",
    )
    latest_month = AttendanceRecord.objects.filter(
        employee=employee,
        calendar_month=month,
    ).order_by("-revision").first()

    assert updated.pk == created.pk
    assert latest_month.revision == initial_month.revision + 1
    assert latest_month.absent_days == Decimal("1")
    assert latest_month.daily_present_days == Decimal("0")
    history = AttendanceHistory.objects.filter(attendance=created).order_by("pk")
    assert [(item.previous_status, item.new_status) for item in history] == [
        ("", DailyAttendance.Status.PRESENT),
        (DailyAttendance.Status.PRESENT, DailyAttendance.Status.ABSENT),
    ]
    assert history.last().reason == "Corrected after checking the sign-in sheet."


@pytest.mark.django_db
def test_daily_attendance_unique_employee_date_constraint():
    actor = _hr()
    _, employee = _employee("daily-attendance-unique")
    attendance_date = _working_date()
    DailyAttendance.objects.create(
        employee=employee,
        attendance_date=attendance_date,
        status=DailyAttendance.Status.PRESENT,
        recorded_by=actor,
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        DailyAttendance.objects.create(
            employee=employee,
            attendance_date=attendance_date,
            status=DailyAttendance.Status.ABSENT,
            recorded_by=actor,
        )


@pytest.mark.django_db
def test_bulk_api_saves_records_and_employee_scope_is_limited_to_self():
    actor = _hr()
    employee_user, employee = _employee("daily-attendance-bulk")
    other_user, _ = _employee("daily-attendance-other")
    attendance_date = _working_date()
    month = _month_for(attendance_date)
    client = APIClient()
    client.force_authenticate(actor)
    response = client.post(
        "/api/attendance/daily/bulk/",
        {
            "attendance_date": attendance_date.isoformat(),
            "records": [
                {"employee_id": employee.pk, "status": "present"},
            ],
        },
        format="json",
    )
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert AttendanceRecord.objects.filter(employee=employee, calendar_month=month).exists()

    employee_client = APIClient()
    employee_client.force_authenticate(employee_user)
    own_rows = employee_client.get(
        f"/api/attendance/daily/?date={attendance_date.isoformat()}"
    )
    assert own_rows.status_code == 200
    assert [row["id"] for row in own_rows.json()["employees"]] == [employee.pk]
    assert employee_client.post(
        "/api/attendance/daily/bulk/",
        {
            "attendance_date": attendance_date.isoformat(),
            "records": [{"employee_id": employee.pk, "status": "absent"}],
        },
        format="json",
    ).status_code == 403
    assert other_user.employee_profile.pk != employee.pk


@pytest.mark.django_db
def test_approved_leave_updates_daily_and_monthly_attendance_and_cancellation_restores_it():
    actor = _hr()
    employee_user, employee = _employee("daily-attendance-leave")
    attendance_date = _working_date()
    month = _month_for(attendance_date)
    attendance = record_daily_attendance(
        actor=actor,
        employee=employee,
        attendance_date=attendance_date,
        status=DailyAttendance.Status.PRESENT,
        check_in=time(9),
        check_out=time(17),
    )
    application = LeaveApplication.objects.create(
        employee=employee,
        leave_type=LeaveType.objects.get(code="sick"),
        start_date=attendance_date,
        end_date=attendance_date,
        reason="Medical appointment",
    )

    decide_leave_request(
        actor=actor,
        application=application,
        decision=LeaveApplication.Status.APPROVED,
    )
    attendance.refresh_from_db()
    approved_month = AttendanceRecord.objects.filter(
        employee=employee,
        calendar_month=month,
    ).order_by("-revision").first()
    assert attendance.status == DailyAttendance.Status.SICK_LEAVE
    assert approved_month.sick_leave == Decimal("1")
    assert approved_month.daily_present_days == Decimal("0")
    with pytest.raises(ValidationError, match="Approved leave requires"):
        record_daily_attendance(
            actor=actor,
            employee=employee,
            attendance_date=attendance_date,
            status=DailyAttendance.Status.PRESENT,
            reason="This status conflicts with the approved leave.",
        )

    cancel_leave_request(actor=employee_user, application=application)
    attendance.refresh_from_db()
    cancelled_month = AttendanceRecord.objects.filter(
        employee=employee,
        calendar_month=month,
    ).order_by("-revision").first()
    assert attendance.status == DailyAttendance.Status.PRESENT
    assert attendance.check_in == time(9)
    assert cancelled_month.daily_present_days == Decimal("1")


@pytest.mark.django_db
def test_monthly_recalculation_excludes_calendar_weekends_and_holidays():
    actor = _hr()
    _, employee = _employee("daily-attendance-calendar")
    saturday = date(2026, 4, 18)
    sunday = saturday + timedelta(days=1)
    monday = sunday + timedelta(days=1)
    month = CalendarMonth.objects.create(
        bs_year=2090,
        month_number=1,
        name="Test month",
        ad_start=saturday,
        ad_end=monday,
    )
    holiday = Holiday.objects.create(ad_date=sunday, name="Test holiday")
    CalendarDay.objects.create(
        ad_date=saturday,
        bs_year=2090,
        bs_month=month,
        bs_day=1,
        weekday=CalendarDay.Weekday.SATURDAY,
        is_weekend=True,
    )
    CalendarDay.objects.create(
        ad_date=sunday,
        bs_year=2090,
        bs_month=month,
        bs_day=2,
        weekday=CalendarDay.Weekday.SUNDAY,
        holiday=holiday,
    )
    CalendarDay.objects.create(
        ad_date=monday,
        bs_year=2090,
        bs_month=month,
        bs_day=3,
        weekday=CalendarDay.Weekday.MONDAY,
    )
    summary = recalculate_monthly_attendance(
        employee=employee,
        calendar_month=month,
        actor=actor,
    )

    assert summary.total_working_days == Decimal("1")
    assert summary.daily_present_days == Decimal("0")


@pytest.mark.django_db
def test_supervisor_and_department_head_daily_reads_are_scoped():
    attendance_date = _working_date()
    _, team_employee = _employee("daily-attendance-team")
    _, outside_employee = _employee("daily-attendance-outside")
    department = Department.objects.create(name="Daily Attendance Department")
    team_employee.department = department
    team_employee.save(update_fields=["department"])
    department_head = create_test_user(
        username="daily-attendance-department-head",
        must_change_password=False,
    )
    department_head.groups.add(Group.objects.get(name="Department Head"))
    EmployeeProfile.objects.create(user=department_head, department=department)
    supervisor = create_test_user(
        username="daily-attendance-supervisor",
        must_change_password=False,
    )
    supervisor.groups.add(Group.objects.get(name="Supervisor"))
    SupervisorAssignment.objects.create(
        employee=team_employee,
        supervisor=supervisor,
        valid_from=timezone.localdate() - timedelta(days=1),
    )

    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)
    team_response = supervisor_client.get(
        f"/api/attendance/daily/?date={attendance_date.isoformat()}"
    )
    department_client = APIClient()
    department_client.force_authenticate(department_head)
    department_response = department_client.get(
        f"/api/attendance/daily/?date={attendance_date.isoformat()}"
    )

    assert team_response.status_code == 200
    assert [row["id"] for row in team_response.json()["employees"]] == [team_employee.pk]
    assert department_response.status_code == 200
    assert {row["id"] for row in department_response.json()["employees"]} == {
        team_employee.pk,
        department_head.employee_profile.pk,
    }
    assert outside_employee.pk not in {
        row["id"] for row in department_response.json()["employees"]
    }
    denied_write = supervisor_client.post(
        "/api/attendance/daily/bulk/",
        {
            "attendance_date": attendance_date.isoformat(),
            "records": [{"employee_id": team_employee.pk, "status": "present"}],
        },
        format="json",
    )
    assert denied_write.status_code == 403
