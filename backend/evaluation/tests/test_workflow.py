from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from attendance.models import DailyAttendance
from attendance.services import record_attendance, record_daily_attendance
from audit.models import AuditEvent
from calendar_app.models import CalendarMonth, CalendarWeek
from evaluation.engine import EvaluationRules
from evaluation.models import (
    AnnualEvaluation,
    EvaluationConfig,
    MonthlyEvaluation,
    QuarterlyEvaluation,
)
from evaluation.services import (
    employee_performance,
    finalise_monthly_evaluation,
    get_monthly_workbench,
    start_monthly_evaluation,
    unlock_monthly_evaluation,
    update_monthly_evaluation,
)
from organisation.models import SupervisorAssignment
from planning.models import MonthlyPlan, Task, WeeklyPlan
from review.models import ReviewRecord
from review.services import review_task


def _user(username, group_name):
    user = create_test_user(username=username, must_change_password=False)
    user.groups.add(Group.objects.get(name=group_name))
    return user


def _calendar(month_number=1, week_number=6):
    today = timezone.localdate()
    month = CalendarMonth.objects.create(
        bs_year=2083,
        month_number=month_number,
        name=f"Month {month_number}",
        ad_start=today - timedelta(days=20),
        ad_end=today + timedelta(days=10),
    )
    return month, week_number


def _task(*, weekly_plan, created_by, description, revision=1):
    return Task.objects.create(
        weekly_plan=weekly_plan,
        description=description,
        completion_day=2,
        added_by=Task.AddedBy.EMPLOYEE,
        created_by=created_by,
        revision_number=revision,
    )


def _assigned_team(month, week_number=6):
    employee_user = _user(f"eval-employee-{month.month_number}", "Employee")
    employee = EmployeeProfile.objects.create(user=employee_user)
    supervisor = _user(f"eval-supervisor-{month.month_number}", "Supervisor")
    SupervisorAssignment.objects.create(
        employee=employee,
        supervisor=supervisor,
        valid_from=timezone.localdate() - timedelta(days=1),
    )
    week = CalendarWeek.objects.create(
        bs_year=month.bs_year,
        week_number=week_number,
        start_date=month.ad_start + timedelta(days=3),
        end_date=month.ad_start + timedelta(days=8),
    )
    plan = MonthlyPlan.objects.create(employee=employee, calendar_month=month)
    weekly_plan = WeeklyPlan.objects.create(monthly_plan=plan, calendar_week=week)
    return employee_user, employee, supervisor, weekly_plan


@pytest.mark.django_db
def test_final_score_snapshots_inputs_and_admin_unlock_preserves_final_version():
    month, _ = _calendar()
    employee_user, employee, supervisor, weekly_plan = _assigned_team(month, week_number=6)
    config = EvaluationConfig.objects.create(
        effective_from=month.ad_start,
        half_day_leave_factor=Decimal("0.5"),
    )
    hr = _user("eval-hr", "HR Administrator")
    record_attendance(
        actor=hr,
        employee=employee,
        calendar_month=month,
        full_day_leave=Decimal("1"),
        half_day_leave=Decimal("1"),
        sick_leave=Decimal("0"),
        total_working_days=Decimal("24"),
        total_working_hours=Decimal("192"),
    )

    tasks = [_task(weekly_plan=weekly_plan, created_by=employee_user, description=f"Task {index}") for index in range(12)]
    for task in tasks[:9]:
        task.submission_status = Task.SubmissionStatus.YES
        task.submitted_at = timezone.now()
        task.submitted_revision = task.revision_number
        task.save(update_fields=["submission_status", "submitted_at", "submitted_revision"])
        review_task(
            actor=supervisor,
            task=task,
            decision=ReviewRecord.Decision.APPROVED,
        )

    evaluation, created = start_monthly_evaluation(
        actor=supervisor,
        employee=employee,
        calendar_month=month,
    )
    assert created is True
    assert evaluation.innovation_score is None
    updated = update_monthly_evaluation(
        actor=supervisor,
        evaluation=evaluation,
        changes={
            "innovation_score": Decimal("7"),
            "teamwork_score": Decimal("8"),
            "review_date": month.ad_end,
            "supervisor_comment": "Strong contribution.",
        },
    )
    workbench = get_monthly_workbench(
        actor=supervisor,
        employee=employee,
        calendar_month=month,
    )
    assert workbench["checklist"]["has_planned_tasks"] is True
    assert workbench["checklist"]["all_reviewable_tasks_reviewed"] is True
    assert workbench["calculation"]["planned_tasks"] == 12
    assert workbench["calculation"]["approved_tasks"] == 9
    assert workbench["task_revisions"][0]["week_number"] == 6

    final = finalise_monthly_evaluation(actor=supervisor, evaluation=updated)
    assert final.status == MonthlyEvaluation.Status.FINAL
    assert final.work_plan_score == Decimal("45.00")
    assert final.time_commitment_score == Decimal("18.75")
    assert final.total_score == Decimal("78.75")
    assert final.grade == "C"
    assert final.input_snapshot["attendance"]["revision"] == 1
    assert final.input_snapshot["evaluation_config"]["id"] == config.pk
    assert len(final.input_snapshot["task_revisions"]) == 12
    quarterly = QuarterlyEvaluation.objects.get(
        employee=employee,
        bs_year=month.bs_year,
        quarter=1,
    )
    annual = AnnualEvaluation.objects.get(employee=employee, bs_year=month.bs_year)
    assert quarterly.average_score == Decimal("78.75")
    assert quarterly.status == QuarterlyEvaluation.Status.PROVISIONAL
    assert annual.average_score == Decimal("78.75")
    assert annual.grade == "C"

    record_attendance(
        actor=hr,
        employee=employee,
        calendar_month=month,
        full_day_leave=Decimal("2"),
        half_day_leave=Decimal("1"),
        sick_leave=Decimal("0"),
        total_working_days=Decimal("24"),
        total_working_hours=Decimal("184"),
    )
    daily_date = month.ad_start
    while daily_date.weekday() == 5:
        daily_date += timedelta(days=1)
    record_daily_attendance(
        actor=hr,
        employee=employee,
        attendance_date=daily_date,
        status=DailyAttendance.Status.ABSENT,
    )
    final_workbench = get_monthly_workbench(
        actor=supervisor,
        employee=employee,
        calendar_month=month,
    )
    assert final_workbench["calculation"]["time_commitment"]["score"] == "18.75"
    assert final.input_snapshot["attendance"]["revision"] == 1

    with pytest.raises(ValidationError, match="reason is required"):
        unlock_monthly_evaluation(actor=hr, evaluation=final, reason="  ")
    draft = unlock_monthly_evaluation(
        actor=hr,
        evaluation=final,
        reason="Corrected attendance source record.",
    )
    final.refresh_from_db()
    assert final.status == MonthlyEvaluation.Status.FINAL
    assert draft.status == MonthlyEvaluation.Status.PROVISIONAL
    assert draft.revision == final.revision + 1
    assert draft.supersedes_id == final.pk
    quarterly.refresh_from_db()
    annual.refresh_from_db()
    assert quarterly.average_score == Decimal("78.75")
    assert annual.average_score == Decimal("78.75")
    assert AuditEvent.objects.filter(
        action="evaluation.unlocked",
        object_id=str(draft.pk),
        details__reason="Corrected attendance source record.",
    ).exists()

    employee_report = employee_performance(employee_user)
    year_report = employee_report["years"][0]
    assert year_report["months"][0]["total_score"] == "78.75"
    assert year_report["quarters"][0]["average_score"] == "78.75"
    assert year_report["quarters"][0]["status"] == "provisional"
    assert year_report["annual"]["status"] == "provisional"


@pytest.mark.django_db
def test_review_readiness_blocks_finalisation_when_a_submitted_task_is_pending():
    month, _ = _calendar(month_number=2)
    employee_user, employee, supervisor, weekly_plan = _assigned_team(month)
    task = _task(weekly_plan=weekly_plan, created_by=employee_user, description="Pending review")
    task.submission_status = Task.SubmissionStatus.YES
    task.submitted_at = timezone.now()
    task.submitted_revision = 1
    task.save(update_fields=["submission_status", "submitted_at", "submitted_revision"])
    hr = _user("eval-readiness-hr", "HR Administrator")
    record_attendance(
        actor=hr,
        employee=employee,
        calendar_month=month,
        full_day_leave=Decimal("0"),
        half_day_leave=Decimal("0"),
        sick_leave=Decimal("0"),
        total_working_days=Decimal("20"),
        total_working_hours=Decimal("160"),
    )
    evaluation, _ = start_monthly_evaluation(
        actor=supervisor,
        employee=employee,
        calendar_month=month,
    )
    evaluation = update_monthly_evaluation(
        actor=supervisor,
        evaluation=evaluation,
        changes={
            "innovation_score": Decimal("0"),
            "teamwork_score": Decimal("0"),
            "review_date": month.ad_end,
        },
    )

    with pytest.raises(ValidationError, match="task reviews"):
        finalise_monthly_evaluation(actor=supervisor, evaluation=evaluation)


@pytest.mark.django_db
def test_missing_attendance_blocks_finalisation():
    month, _ = _calendar(month_number=6)
    employee_user, employee, supervisor, weekly_plan = _assigned_team(month)
    _task(weekly_plan=weekly_plan, created_by=employee_user, description="Planned task")
    evaluation, _ = start_monthly_evaluation(
        actor=supervisor,
        employee=employee,
        calendar_month=month,
    )
    evaluation = update_monthly_evaluation(
        actor=supervisor,
        evaluation=evaluation,
        changes={
            "innovation_score": Decimal("0"),
            "teamwork_score": Decimal("0"),
            "review_date": month.ad_end,
        },
    )

    with pytest.raises(ValidationError, match="attendance"):
        finalise_monthly_evaluation(actor=supervisor, evaluation=evaluation)


@pytest.mark.django_db
def test_latest_revision_is_required_for_work_plan_credit_and_week_six_is_counted():
    month, _ = _calendar(month_number=3, week_number=6)
    employee_user, employee, supervisor, weekly_plan = _assigned_team(month, week_number=6)
    old_revision_only_task = _task(
        weekly_plan=weekly_plan,
        created_by=employee_user,
        description="Re-done task",
        revision=2,
    )
    old_review = ReviewRecord.objects.create(
        task=old_revision_only_task,
        revision_number=1,
        reviewer=supervisor,
        decision=ReviewRecord.Decision.APPROVED,
    )
    old_revision_only_task.approved_at = old_review.created_at
    old_revision_only_task.save(update_fields=["approved_at"])

    workbench = get_monthly_workbench(
        actor=supervisor,
        employee=employee,
        calendar_month=month,
    )

    assert workbench["calculation"]["planned_tasks"] == 1
    assert workbench["calculation"]["approved_tasks"] == 0
    assert workbench["task_revisions"][0]["week_number"] == 6
    assert workbench["task_revisions"][0]["approved_for_score"] is False


@pytest.mark.django_db
def test_employee_cannot_view_provisional_evaluation_by_default():
    month, _ = _calendar(month_number=4)
    employee_user, employee, supervisor, _ = _assigned_team(month)
    evaluation, _ = start_monthly_evaluation(
        actor=supervisor,
        employee=employee,
        calendar_month=month,
    )

    with pytest.raises(PermissionDenied, match="not available"):
        get_monthly_workbench(
            actor=employee_user,
            employee=employee,
            calendar_month=month,
        )
    assert evaluation.config.employees_can_view_provisional is False


@pytest.mark.django_db
def test_supervisor_evaluation_options_and_workbench_are_assignment_scoped():
        month, _ = _calendar(month_number=5)
        _, assigned_employee, supervisor, _ = _assigned_team(month)
        unassigned_user = _user("eval-unassigned-employee", "Employee")
        unassigned_employee = EmployeeProfile.objects.create(user=unassigned_user)
        client = APIClient()
        client.force_authenticate(supervisor)

        options = client.get("/api/evaluations/options/")
        assert options.status_code == 200
        assert [item["id"] for item in options.json()["employees"]] == [assigned_employee.pk]

        assigned_workbench = client.get(
            "/api/evaluations/monthly/workbench/",
            {"employee_id": assigned_employee.pk, "calendar_month_id": month.pk},
        )
        assert assigned_workbench.status_code == 200
        assert assigned_workbench.json()["status"] == "not_evaluated"
        assert assigned_workbench.json()["calculation"]["total"]["rounded_score"] is None
        started = client.post(
            "/api/evaluations/monthly/",
            {"employee_id": assigned_employee.pk, "calendar_month_id": month.pk},
            format="json",
        )
        assert started.status_code == 201
        assert started.json()["innovation_score"] is None
        assert started.json()["teamwork_score"] is None
        denied_workbench = client.get(
            "/api/evaluations/monthly/workbench/",
            {"employee_id": unassigned_employee.pk, "calendar_month_id": month.pk},
        )
        assert denied_workbench.status_code == 404

        employee_client = APIClient()
        employee_client.force_authenticate(assigned_employee.user)
        assert employee_client.get(
            "/api/evaluations/monthly/workbench/",
            {"employee_id": assigned_employee.pk, "calendar_month_id": month.pk},
        ).status_code == 403
        assert employee_client.post(
            "/api/evaluations/monthly/",
            {"employee_id": assigned_employee.pk, "calendar_month_id": month.pk},
            format="json",
        ).status_code == 403


@pytest.mark.django_db
def test_legacy_weekly_limit_was_migrated_into_the_single_evaluation_config():
        default_config = EvaluationConfig.objects.get(effective_from=date(1900, 1, 1))
        assert default_config.weekly_task_limit == 10
        assert default_config.work_plan_weight == Decimal("60")
        assert default_config.half_day_leave_factor == Decimal("0.5")


@pytest.mark.django_db
def test_provisional_visibility_is_controlled_by_effective_configuration():
        month, _ = _calendar(month_number=7)
        employee_user, employee, supervisor, weekly_plan = _assigned_team(month)
        EvaluationConfig.objects.create(
            effective_from=month.ad_start,
            employees_can_view_provisional=True,
        )
        _task(weekly_plan=weekly_plan, created_by=employee_user, description="Visible draft")
        hr = _user("eval-visible-hr", "HR Administrator")
        record_attendance(
            actor=hr,
            employee=employee,
            calendar_month=month,
            full_day_leave=Decimal("0"),
            half_day_leave=Decimal("0"),
            sick_leave=Decimal("0"),
            total_working_days=Decimal("20"),
            total_working_hours=Decimal("160"),
        )
        evaluation, _ = start_monthly_evaluation(
            actor=supervisor,
            employee=employee,
            calendar_month=month,
        )
        update_monthly_evaluation(
            actor=supervisor,
            evaluation=evaluation,
            changes={
                "innovation_score": Decimal("1"),
                "teamwork_score": Decimal("1"),
                "review_date": month.ad_end,
            },
        )

        report = employee_performance(employee_user)
        monthly_result = next(
            item for item in report["years"][0]["months"]
            if item["calendar_month_id"] == month.pk
        )
        assert monthly_result["status"] == "provisional"
        assert monthly_result["total_score"] == "22.00"
