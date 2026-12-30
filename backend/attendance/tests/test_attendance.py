from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from attendance.models import AttendanceRecord
from attendance.services import record_attendance
from calendar_app.models import CalendarMonth


def _month():
    today = timezone.localdate()
    return CalendarMonth.objects.create(
        bs_year=2083,
        month_number=1,
        name="Baisakh",
        ad_start=today - timedelta(days=20),
        ad_end=today + timedelta(days=10),
    )


def _employee(username):
    user = create_test_user(username=username, must_change_password=False)
    user.groups.add(Group.objects.get(name="Employee"))
    return user, EmployeeProfile.objects.create(user=user)


@pytest.mark.django_db
def test_hr_attendance_entry_is_versioned_and_present_days_are_derived():
    hr = create_test_user(username="attendance-hr", must_change_password=False)
    hr.groups.add(Group.objects.get(name="HR Administrator"))
    _, employee = _employee("attendance-employee")
    month = _month()

    first = record_attendance(
        actor=hr,
        employee=employee,
        calendar_month=month,
        full_day_leave=Decimal("1"),
        half_day_leave=Decimal("1"),
        sick_leave=Decimal("0"),
        total_working_days=Decimal("24"),
        total_working_hours=Decimal("192"),
    )
    second = record_attendance(
        actor=hr,
        employee=employee,
        calendar_month=month,
        full_day_leave=Decimal("1"),
        half_day_leave=Decimal("1"),
        sick_leave=Decimal("0"),
        total_working_days=Decimal("24"),
        total_working_hours=Decimal("192"),
    )

    assert first.revision == 1
    assert second.revision == 2
    assert second.supersedes_id == first.pk
    assert second.present_days(Decimal("0.5")) == Decimal("22.5")
    assert AttendanceRecord.objects.filter(employee=employee, calendar_month=month).count() == 2
    with pytest.raises(ValidationError, match="cannot be changed"):
        first.save()


@pytest.mark.django_db
def test_only_hr_can_create_attendance_through_the_api():
    hr = create_test_user(username="attendance-api-hr", must_change_password=False)
    hr.groups.add(Group.objects.get(name="HR Administrator"))
    employee_user, employee = _employee("attendance-api-employee")
    month = _month()
    payload = {
        "employee_id": employee.pk,
        "calendar_month_id": month.pk,
        "full_day_leave": "0",
        "half_day_leave": "0",
        "sick_leave": "0",
        "total_working_days": "24",
        "total_working_hours": "180",
    }

    hr_client = APIClient()
    hr_client.force_authenticate(hr)
    created = hr_client.post("/api/attendance/records/", payload, format="json")
    assert created.status_code == 201
    assert Decimal(created.json()["present_days"]) == Decimal("24")

    employee_client = APIClient()
    employee_client.force_authenticate(employee_user)
    denied = employee_client.post("/api/attendance/records/", payload, format="json")
    assert denied.status_code == 403


@pytest.mark.django_db
def test_attendance_rejects_leave_exceeding_working_days():
    hr = create_test_user(username="attendance-validation-hr", must_change_password=False)
    hr.groups.add(Group.objects.get(name="HR Administrator"))
    _, employee = _employee("attendance-validation-employee")
    month = _month()

    with pytest.raises(ValidationError, match="cannot exceed total working days"):
        record_attendance(
            actor=hr,
            employee=employee,
            calendar_month=month,
            full_day_leave=Decimal("2"),
            half_day_leave=Decimal("2"),
            sick_leave=Decimal("0"),
            total_working_days=Decimal("2"),
            total_working_hours=Decimal("16"),
        )
