from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.contrib.auth.models import Group
from openpyxl import load_workbook
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from attendance.models import AttendanceRecord
from calendar_app.models import CalendarMonth
from organisation.models import Department


def _department(name):
    return Department.objects.create(name=name)


def _employee(*, email_prefix, department, first_name):
    user = create_test_user(
        email=f"{email_prefix}@example.test",
        first_name=first_name,
        last_name="Employee",
        must_change_password=False,
    )
    return user, EmployeeProfile.objects.create(user=user, department=department)


def _calendar_month():
    today = date.today()
    month, _ = CalendarMonth.objects.get_or_create(
        bs_year=2092,
        month_number=1,
        defaults={
            "name": "Baisakh",
            "ad_start": today - timedelta(days=14),
            "ad_end": today + timedelta(days=14),
        },
    )
    return month


def _attendance(employee, month, recorder):
    return AttendanceRecord.objects.create(
        employee=employee,
        calendar_month=month,
        revision=1,
        total_working_days=Decimal("22"),
        total_working_hours=Decimal("176"),
        recorded_by=recorder,
    )


@pytest.mark.django_db
def test_department_head_attendance_is_limited_to_own_department():
    department = _department("Department Head Scope")
    other_department = _department("Other Scope")
    head_user, _ = _employee(
        email_prefix="department-head-attendance",
        department=department,
        first_name="Head",
    )
    head_user.groups.add(Group.objects.get(name="Department Head"))
    _, same_department = _employee(
        email_prefix="same-department-attendance",
        department=department,
        first_name="Same",
    )
    _, outside_department = _employee(
        email_prefix="other-department-attendance",
        department=other_department,
        first_name="Other",
    )
    month = _calendar_month()
    _attendance(same_department, month, head_user)
    _attendance(outside_department, month, head_user)

    client = APIClient()
    client.force_authenticate(head_user)

    response = client.get(
        "/api/attendance/records/",
        {"calendar_month_id": month.pk},
    )
    assert response.status_code == 200
    assert {record["employee_id"] for record in response.json()} == {
        same_department.pk,
    }

    outside_response = client.get(
        "/api/attendance/records/",
        {
            "calendar_month_id": month.pk,
            "employee_id": outside_department.pk,
        },
    )
    assert outside_response.status_code == 200
    assert outside_response.json() == []


@pytest.mark.django_db
def test_department_head_dashboard_and_month_year_exports_are_department_scoped():
    department = _department("Department Head Reports")
    other_department = _department("Other Reports")
    head_user, head_profile = _employee(
        email_prefix="department-head-reports",
        department=department,
        first_name="Head",
    )
    head_user.groups.add(Group.objects.get(name="Department Head"))
    _, same_department = _employee(
        email_prefix="same-department-reports",
        department=department,
        first_name="Same",
    )
    _, outside_department = _employee(
        email_prefix="other-department-reports",
        department=other_department,
        first_name="Other",
    )
    month = _calendar_month()

    client = APIClient()
    client.force_authenticate(head_user)

    dashboard = client.get("/api/reporting/dashboard/")
    assert dashboard.status_code == 200
    data = dashboard.json()
    expected_employee_ids = {head_profile.pk, same_department.pk}
    assert {item["employee_id"] for item in data["supervisor"]["team_cards"]} == expected_employee_ids
    assert {item["id"] for item in data["export_options"]["employees"]} == expected_employee_ids
    assert "admin" not in data

    own_month_export = client.get(
        "/api/reporting/export/month/",
        {
            "calendar_month_id": month.pk,
            "employee_id": same_department.pk,
        },
    )
    assert own_month_export.status_code == 200
    month_workbook = load_workbook(BytesIO(own_month_export.content), read_only=True)
    assert month_workbook["Monthly summary"]["A2"].value == "Same Employee"

    own_year_export = client.get(
        "/api/reporting/export/year/",
        {
            "bs_year": month.bs_year,
            "employee_id": same_department.pk,
        },
    )
    assert own_year_export.status_code == 200
    year_workbook = load_workbook(BytesIO(own_year_export.content), read_only=True)
    assert year_workbook["Year summary"]["A2"].value == "Same Employee"

    for path, query in (
        (
            "/api/reporting/export/month/",
            {
                "calendar_month_id": month.pk,
                "employee_id": outside_department.pk,
            },
        ),
        (
            "/api/reporting/export/year/",
            {
                "bs_year": month.bs_year,
                "employee_id": outside_department.pk,
            },
        ),
    ):
        response = client.get(path, query)
        assert response.status_code == 403


@pytest.mark.django_db
def test_department_head_global_permissions_removed_without_changing_admin_grants():
    global_codenames = {"attendance_view_all", "reports_view_all"}
    department_head = Group.objects.get(name="Department Head")
    hr_admin = Group.objects.get(name="HR Administrator")
    super_user = Group.objects.get(name="Super User")

    def codenames(group):
        return set(
            group.permissions.filter(content_type__app_label="accounts").values_list(
                "codename",
                flat=True,
            )
        )

    department_head_permissions = codenames(department_head)
    assert not global_codenames & department_head_permissions
    assert {"attendance_view_team", "reports_view_team"} <= department_head_permissions
    assert global_codenames <= codenames(hr_admin)
    assert global_codenames <= codenames(super_user)
