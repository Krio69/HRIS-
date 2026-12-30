from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent
from calendar_app.models import CalendarMonth, CalendarWeek
from evaluation.models import (
    AnnualEvaluation,
    EvaluationConfig,
    MonthlyEvaluation,
    QuarterlyEvaluation,
)
from evaluation.services import recompute_employee_rollups
from organisation.models import SupervisorAssignment
from planning.models import MonthlyPlan, Task, WeeklyPlan


def _employee(username):
    user = create_test_user(username=username, must_change_password=False)
    employee = EmployeeProfile.objects.create(user=user)
    return user, employee


def _month(month_number):
    start = date(2026, 1, 1) + timedelta(days=(month_number - 1) * 28)
    return CalendarMonth.objects.create(
        bs_year=2083,
        month_number=month_number,
        name=f"Month {month_number}",
        ad_start=start,
        ad_end=start + timedelta(days=27),
    )


def _final_month(employee, actor, config, month, score):
    return MonthlyEvaluation.objects.create(
        employee=employee,
        calendar_month=month,
        revision=1,
        config=config,
        total_score=Decimal(score),
        grade="A" if Decimal(score) >= Decimal("90") else "B",
        status=MonthlyEvaluation.Status.FINAL,
        input_snapshot={"snapshot_version": 1},
        created_by=actor,
        finalised_by=actor,
        finalised_at=timezone.now(),
    )


@pytest.mark.django_db
def test_rollups_average_final_months_and_assign_correct_quarter_and_annual_grades():
    actor, employee = _employee("rollup-employee")
    config = EvaluationConfig.objects.get(effective_from=date(1900, 1, 1))
    for month_number, score in enumerate(("78.33", "85.00", "91.50"), start=1):
        _final_month(employee, actor, config, _month(month_number), score)

    quarters, annual = recompute_employee_rollups(employee=employee, bs_year=2083)

    first_quarter = next(item for item in quarters if item.quarter == 1)
    assert first_quarter.average_score == Decimal("84.94")
    assert first_quarter.grade == "B"
    assert first_quarter.status == QuarterlyEvaluation.Status.FINAL
    assert annual.average_score == Decimal("84.94")
    assert annual.grade == "B"
    assert annual.status == AnnualEvaluation.Status.PROVISIONAL
    assert annual.included_count == 1


@pytest.mark.django_db
def test_annual_rollup_is_final_and_uses_annual_grade_band():
    actor, employee = _employee("annual-rollup-employee")
    config = EvaluationConfig.objects.get(effective_from=date(1900, 1, 1))
    for month_number in range(1, 13):
        _final_month(employee, actor, config, _month(month_number), "90.00")

    quarters, annual = recompute_employee_rollups(employee=employee, bs_year=2083)

    assert len(quarters) == 4
    assert all(item.status == QuarterlyEvaluation.Status.FINAL for item in quarters)
    assert annual.average_score == Decimal("90.00")
    assert annual.grade == "A"
    assert annual.status == AnnualEvaluation.Status.FINAL


@pytest.mark.django_db
def test_unlocking_month_keeps_latest_final_score_in_rollups_until_refinalised():
    actor, employee = _employee("unlock-rollup-employee")
    config = EvaluationConfig.objects.get(effective_from=date(1900, 1, 1))
    month = _month(1)
    final = _final_month(employee, actor, config, month, "90.00")

    recompute_employee_rollups(employee=employee, bs_year=2083)
    MonthlyEvaluation.objects.create(
        employee=employee,
        calendar_month=month,
        revision=2,
        supersedes=final,
        config=config,
        status=MonthlyEvaluation.Status.PROVISIONAL,
        created_by=actor,
    )
    quarters, annual = recompute_employee_rollups(employee=employee, bs_year=2083)

    assert quarters[0].status == QuarterlyEvaluation.Status.PROVISIONAL
    assert quarters[0].average_score == Decimal("90.00")
    assert annual.status == AnnualEvaluation.Status.PROVISIONAL


@pytest.mark.django_db
def test_employee_can_download_scoped_month_and_year_workbooks():
    user, employee = _employee("export-employee")
    user.groups.add(Group.objects.get(name="Employee"))
    month = _month(1)
    MonthlyEvaluation.objects.create(
        employee=employee,
        calendar_month=month,
        revision=1,
        config=EvaluationConfig.objects.get(effective_from=date(1900, 1, 1)),
        innovation_score=Decimal("9"),
        teamwork_score=Decimal("8"),
        created_by=user,
    )
    client = APIClient()
    client.force_authenticate(user)

    month_response = client.get(
        "/api/reporting/export/month/",
        {"calendar_month_id": month.pk},
    )
    year_response = client.get(
        "/api/reporting/export/year/",
        {"bs_year": month.bs_year},
    )

    assert month_response.status_code == 200
    assert month_response["Content-Type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    month_book = load_workbook(BytesIO(month_response.content), read_only=True)
    assert month_book.sheetnames == ["Monthly summary", "Tasks"]
    assert month_book["Monthly summary"].max_row == 2
    assert month_book["Monthly summary"]["D2"].value == "not_evaluated"
    assert month_book["Monthly summary"]["G2"].value is None
    dashboard_response = client.get("/api/reporting/dashboard/")
    assert dashboard_response.status_code == 200
    assert "employee" in dashboard_response.json()
    assert "admin" not in dashboard_response.json()
    assert year_response.status_code == 200
    year_book = load_workbook(BytesIO(year_response.content), read_only=True)
    assert year_book.sheetnames == ["Year summary", "Quarterly and annual", "Tasks"]
    assert year_book["Quarterly and annual"].max_row == 6


@pytest.mark.django_db
def test_employee_cannot_export_another_employees_workbook():
    user, _ = _employee("export-scope-employee")
    _, other_employee = _employee("export-scope-other")
    user.groups.add(Group.objects.get(name="Employee"))
    month = _month(1)
    client = APIClient()
    client.force_authenticate(user)

    response = client.get(
        "/api/reporting/export/month/",
        {
            "calendar_month_id": month.pk,
            "employee_id": other_employee.pk,
        },
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_admin_can_create_audited_immutable_evaluation_settings_version():
    admin = create_test_user(username="settings-admin", must_change_password=False)
    admin.groups.add(Group.objects.get(name="HR Administrator"))
    client = APIClient()
    client.force_authenticate(admin)
    payload = {
        "effective_from": "2027-01-01",
        "work_plan_weight": "60",
        "time_commitment_weight": "20",
        "innovation_weight": "10",
        "teamwork_weight": "10",
        "half_day_leave_factor": "0.5",
        "grade_a_minimum": "90",
        "grade_b_minimum": "80",
        "grade_c_minimum": "70",
        "rounding_precision": 2,
        "weekly_task_limit": 12,
        "employees_can_view_provisional": False,
    }

    response = client.post(
        "/api/evaluations/configuration/",
        payload,
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["weekly_task_limit"] == 12
    assert AuditEvent.objects.filter(
        actor=admin,
        action="evaluation.configuration_created",
    ).exists()
    assert client.patch(
        "/api/evaluations/configuration/",
        {"weekly_task_limit": 8},
        format="json",
    ).status_code == 405


@pytest.mark.django_db
def test_super_user_group_gets_phase_four_admin_capabilities_without_platform_privilege():
    user = create_test_user(username="group-super-user", must_change_password=False)
    user.groups.add(Group.objects.get(name="Super User"))
    assert user.is_superuser is False
    client = APIClient()
    client.force_authenticate(user)

    assert client.get("/api/evaluations/configuration/").status_code == 200
    assert client.get("/api/audit/events/").status_code == 200


@pytest.mark.django_db
def test_audit_viewer_supports_filters_and_is_not_available_to_employees():
    admin = create_test_user(username="audit-admin", must_change_password=False)
    admin.groups.add(Group.objects.get(name="HR Administrator"))
    AuditEvent.objects.create(
        actor=admin,
        action="evaluation.configuration_created",
        object_type="evaluation.EvaluationConfig",
        object_id="99",
        details={"effective_from": "2027-01-01"},
    )
    admin_client = APIClient()
    admin_client.force_authenticate(admin)
    response = admin_client.get(
        "/api/audit/events/",
        {"action": "configuration_created", "object_type": "EvaluationConfig"},
    )
    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["object_id"] == "99"

    employee, _ = _employee("audit-employee")
    employee.groups.add(Group.objects.get(name="Employee"))
    employee_client = APIClient()
    employee_client.force_authenticate(employee)
    assert employee_client.get("/api/audit/events/").status_code == 403


@pytest.mark.django_db
def test_supervisor_timeliness_report_includes_only_currently_assigned_employees():
    supervisor = create_test_user(username="timeliness-supervisor", must_change_password=False)
    supervisor.groups.add(Group.objects.get(name="Supervisor"))
    assigned_user, assigned = _employee("timeliness-assigned")
    _, unassigned = _employee("timeliness-unassigned")
    SupervisorAssignment.objects.create(
        employee=assigned,
        supervisor=supervisor,
        valid_from=timezone.localdate() - timedelta(days=1),
    )
    month = _month(1)
    week = CalendarWeek.objects.create(
        bs_year=month.bs_year,
        week_number=1,
        start_date=month.ad_start,
        end_date=month.ad_end,
    )
    for employee, user, name in (
        (assigned, assigned_user, "Assigned pending task"),
        (unassigned, unassigned.user, "Unassigned pending task"),
    ):
        plan = MonthlyPlan.objects.create(employee=employee, calendar_month=month)
        weekly_plan = WeeklyPlan.objects.create(monthly_plan=plan, calendar_week=week)
        Task.objects.create(
            weekly_plan=weekly_plan,
            description=name,
            completion_day=1,
            added_by=Task.AddedBy.EMPLOYEE,
            created_by=user,
            submitted_at=timezone.now() - timedelta(days=3),
            submitted_revision=1,
            submission_status=Task.SubmissionStatus.YES,
        )
    client = APIClient()
    client.force_authenticate(supervisor)

    response = client.get("/api/reporting/timeliness/")

    assert response.status_code == 200
    assert [task["description"] for task in response.json()["tasks"]] == ["Assigned pending task"]
    assert response.json()["tasks"][0]["age_days"] >= 3
