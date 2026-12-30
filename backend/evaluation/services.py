from datetime import date
from decimal import Decimal
from typing import Any

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission, require_permission
from accounts.scopes import scope_employee_profiles
from attendance.models import AttendanceRecord
from attendance.services import evaluation_config_for_month, latest_attendance_record
from audit.services import record_event
from calendar_app.models import CalendarMonth
from evaluation.engine import (
    EvaluationRules,
    calculate_annual_average,
    calculate_monthly_score,
    calculate_quarterly_average,
)
from evaluation.models import (
    AnnualEvaluation,
    EvaluationConfig,
    MonthlyEvaluation,
    QuarterlyEvaluation,
)
from organisation.models import SupervisorAssignment
from planning.models import Task
from review.models import ReviewRecord


def evaluation_rules(config: EvaluationConfig) -> EvaluationRules:
    """Convert persisted immutable settings into database-free engine rules."""
    return EvaluationRules(
        work_plan_weight=config.work_plan_weight,
        time_commitment_weight=config.time_commitment_weight,
        innovation_weight=config.innovation_weight,
        teamwork_weight=config.teamwork_weight,
        half_day_leave_factor=config.half_day_leave_factor,
        grade_a_minimum=config.grade_a_minimum,
        grade_b_minimum=config.grade_b_minimum,
        grade_c_minimum=config.grade_c_minimum,
        rounding_precision=config.rounding_precision,
    )


@transaction.atomic
def create_evaluation_config(*, actor: User, values: dict[str, Any]) -> EvaluationConfig:
    """Create an immutable effective-dated configuration and audit the change."""
    require_permission(actor, "evaluations.manage_settings")
    config = EvaluationConfig.objects.create(**values)
    record_event(
        actor=actor,
        action="evaluation.configuration_created",
        subject=config,
        details={
            "effective_from": config.effective_from.isoformat(),
            "work_plan_weight": str(config.work_plan_weight),
            "time_commitment_weight": str(config.time_commitment_weight),
            "innovation_weight": str(config.innovation_weight),
            "teamwork_weight": str(config.teamwork_weight),
            "grade_a_minimum": str(config.grade_a_minimum),
            "grade_b_minimum": str(config.grade_b_minimum),
            "grade_c_minimum": str(config.grade_c_minimum),
            "weekly_task_limit": config.weekly_task_limit,
        },
    )
    return config


def scoped_evaluation_employees(user: User) -> QuerySet[EmployeeProfile]:
    return scope_employee_profiles(
        EmployeeProfile.objects.all(),
        user,
        own_permission="evaluations.view_own",
        team_permissions=("evaluations.view_team",),
        all_permission="evaluations.view_all",
    )


def _is_current_supervisor(user: User, employee: EmployeeProfile) -> bool:
    today = timezone.localdate()
    return SupervisorAssignment.objects.filter(
        employee=employee,
        supervisor=user,
        valid_from__lte=today,
    ).filter(Q(valid_to__isnull=True) | Q(valid_to__gt=today)).exists()


def _assert_employee_visible(user: User, employee: EmployeeProfile) -> None:
    if not scoped_evaluation_employees(user).filter(pk=employee.pk).exists():
        raise PermissionDenied("You do not have access to this employee's evaluations.")


def _assert_supervisor_manages(user: User, employee: EmployeeProfile) -> None:
    require_permission(user, "evaluations.manage")
    if not _is_current_supervisor(user, employee):
        raise PermissionDenied("Only the currently assigned supervisor can manage this evaluation.")


def _month_tasks(employee: EmployeeProfile, calendar_month: CalendarMonth) -> list[Task]:
    return list(
        Task.objects.filter(
            weekly_plan__monthly_plan__employee=employee,
            weekly_plan__monthly_plan__calendar_month=calendar_month,
        ).select_related(
            "weekly_plan__calendar_week",
        ).prefetch_related(
            "review_records",
        ).order_by("pk")
    )


def _latest_review_for_revision(task: Task) -> ReviewRecord | None:
    matches = [
        review
        for review in task.review_records.all()
        if review.revision_number == task.revision_number
    ]
    return max(matches, key=lambda review: (review.created_at, review.pk), default=None)


def _task_inputs(tasks: list[Task]) -> tuple[int, int, list[dict[str, Any]], int]:
    approved = 0
    pending_review = 0
    details = []
    for task in tasks:
        latest_review = _latest_review_for_revision(task)
        is_approved = bool(
            task.approved_at
            and latest_review
            and latest_review.decision == ReviewRecord.Decision.APPROVED
        )
        approved += int(is_approved)
        pending_review += int(
            task.submitted_at is not None
            and task.reviewed_at is None
            and task.archived_at is None
        )
        details.append(
            {
                "task_id": task.pk,
                "week_number": task.weekly_plan.calendar_week.week_number,
                "revision_number": task.revision_number,
                "latest_review_revision": latest_review.revision_number if latest_review else None,
                "latest_review_decision": latest_review.decision if latest_review else None,
                "approved_for_score": is_approved,
            }
        )
    return len(tasks), approved, details, pending_review


def _calculate(
    *,
    employee: EmployeeProfile,
    calendar_month: CalendarMonth,
    evaluation: MonthlyEvaluation | None,
    tasks: list[Task],
    attendance: AttendanceRecord | None,
    config: EvaluationConfig,
) -> tuple[dict[str, object], dict[str, object]]:
    planned_tasks, approved_tasks, task_details, pending_review = _task_inputs(tasks)
    calculation = calculate_monthly_score(
        planned_tasks=planned_tasks,
        approved_tasks=approved_tasks,
        working_days=attendance.total_working_days if attendance else None,
        full_day_leave=attendance.full_day_leave if attendance else Decimal("0"),
        half_day_leave=attendance.half_day_leave if attendance else Decimal("0"),
        sick_leave=attendance.sick_leave if attendance else Decimal("0"),
        present_days_override=(
            attendance.present_days(config.half_day_leave_factor)
            if attendance and attendance.source == "daily"
            else None
        ),
        working_hours=attendance.total_working_hours if attendance else None,
        innovation_score=evaluation.innovation_score if evaluation else None,
        teamwork_score=evaluation.teamwork_score if evaluation else None,
        rules=evaluation_rules(config),
    )
    checklist = {
        "attendance_entered": attendance is not None,
        "all_reviewable_tasks_reviewed": pending_review == 0,
        "review_date_set": bool(evaluation and evaluation.review_date),
        "innovation_entered": bool(evaluation and evaluation.innovation_score is not None),
        "teamwork_entered": bool(evaluation and evaluation.teamwork_score is not None),
        "has_planned_tasks": planned_tasks > 0,
        "pending_review_count": pending_review,
    }
    checklist["ready_to_finalise"] = all(
        checklist[key]
        for key in (
            "attendance_entered",
            "all_reviewable_tasks_reviewed",
            "review_date_set",
            "innovation_entered",
            "teamwork_entered",
            "has_planned_tasks",
        )
    )
    detail = {
        "employee_id": employee.pk,
        "calendar_month_id": calendar_month.pk,
        "planned_tasks": planned_tasks,
        "approved_tasks": approved_tasks,
        "task_revisions": task_details,
        "attendance_record_id": attendance.pk if attendance else None,
        "checklist": checklist,
    }
    return calculation, detail


def _workbench(
    *,
    employee: EmployeeProfile,
    calendar_month: CalendarMonth,
    evaluation: MonthlyEvaluation | None,
) -> dict[str, Any]:
    config = (
        evaluation.config
        if evaluation and evaluation.status == MonthlyEvaluation.Status.FINAL
        else evaluation_config_for_month(calendar_month)
    )
    if evaluation and evaluation.status == MonthlyEvaluation.Status.FINAL:
        snapshot = evaluation.input_snapshot
        calculation = snapshot["calculation"]
        checklist = snapshot["checklist"]
        task_revisions = snapshot["task_revisions"]
    else:
        tasks = _month_tasks(employee, calendar_month)
        attendance = latest_attendance_record(employee, calendar_month)
        calculation, detail = _calculate(
            employee=employee,
            calendar_month=calendar_month,
            evaluation=evaluation,
            tasks=tasks,
            attendance=attendance,
            config=config,
        )
        checklist = detail["checklist"]
        task_revisions = detail["task_revisions"]
    return {
        "id": evaluation.pk if evaluation else None,
        "employee_id": employee.pk,
        "employee_name": employee.user.get_full_name() or employee.user.username,
        "calendar_month": {
            "id": calendar_month.pk,
            "name": calendar_month.name,
            "bs_year": calendar_month.bs_year,
            "month_number": calendar_month.month_number,
        },
        "revision": evaluation.revision if evaluation else None,
        "status": (
            "not_evaluated"
            if calculation["status"] == "not_evaluated"
            else evaluation.status if evaluation else "provisional"
        ),
        "is_locked": bool(evaluation and evaluation.is_locked),
        "innovation_score": str(evaluation.innovation_score) if evaluation and evaluation.innovation_score is not None else None,
        "teamwork_score": str(evaluation.teamwork_score) if evaluation and evaluation.teamwork_score is not None else None,
        "supervisor_comment": evaluation.supervisor_comment if evaluation else "",
        "review_date": evaluation.review_date.isoformat() if evaluation and evaluation.review_date else None,
        "finalised_at": evaluation.finalised_at.isoformat() if evaluation and evaluation.finalised_at else None,
        "total_score": str(evaluation.total_score) if evaluation and evaluation.total_score is not None else None,
        "grade": evaluation.grade if evaluation else "",
        "config": {
            "id": config.pk,
            "effective_from": config.effective_from.isoformat(),
            "work_plan_weight": str(config.work_plan_weight),
            "time_commitment_weight": str(config.time_commitment_weight),
            "innovation_weight": str(config.innovation_weight),
            "teamwork_weight": str(config.teamwork_weight),
            "half_day_leave_factor": str(config.half_day_leave_factor),
            "rounding_precision": config.rounding_precision,
            "weekly_task_limit": config.weekly_task_limit,
            "employees_can_view_provisional": config.employees_can_view_provisional,
        },
        "calculation": calculation,
        "checklist": checklist,
        "task_revisions": task_revisions,
    }


def get_monthly_workbench(
    *,
    actor: User,
    employee: EmployeeProfile,
    calendar_month: CalendarMonth,
) -> dict[str, Any]:
    """Build an explainable monthly evaluation for an authorized viewer."""
    _assert_employee_visible(actor, employee)
    evaluation = MonthlyEvaluation.objects.filter(
        employee=employee,
        calendar_month=calendar_month,
    ).order_by("-revision").first()
    if actor.pk == employee.user_id and (
        evaluation is None
        or (
            evaluation.status == MonthlyEvaluation.Status.PROVISIONAL
            and not evaluation.config.employees_can_view_provisional
        )
    ):
        raise PermissionDenied("Provisional evaluations are not available to employees.")
    return _workbench(
        employee=employee,
        calendar_month=calendar_month,
        evaluation=evaluation,
    )


def evaluation_options(actor: User) -> dict[str, list[dict[str, Any]]]:
    """Return only employees and months visible to the caller."""
    employees = scoped_evaluation_employees(actor).select_related("user").order_by("user__last_name", "user__first_name")
    months = CalendarMonth.objects.order_by("-bs_year", "month_number")
    return {
        "employees": [
            {
                "id": employee.pk,
                "name": employee.user.get_full_name() or employee.user.username,
                "is_active": employee.user.is_active,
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


@transaction.atomic
def start_monthly_evaluation(
    *,
    actor: User,
    employee: EmployeeProfile,
    calendar_month: CalendarMonth,
) -> tuple[MonthlyEvaluation, bool]:
    """Create or return the current supervisor draft for an employee-month."""
    _assert_supervisor_manages(actor, employee)
    latest = MonthlyEvaluation.objects.select_for_update().filter(
        employee=employee,
        calendar_month=calendar_month,
    ).order_by("-revision").first()
    if latest:
        if latest.status == MonthlyEvaluation.Status.FINAL:
            raise ValidationError("This evaluation is final and locked.")
        return latest, False
    config = evaluation_config_for_month(calendar_month)
    evaluation = MonthlyEvaluation(
        employee=employee,
        calendar_month=calendar_month,
        revision=1,
        config=config,
        created_by=actor,
    )
    try:
        evaluation.save()
    except IntegrityError as error:
        raise ValidationError("An evaluation draft was created at the same time; reload it.") from error
    record_event(
        actor=actor,
        action="evaluation.draft_created",
        subject=evaluation,
        details={"employee_id": employee.pk, "calendar_month_id": calendar_month.pk},
    )
    return evaluation, True


@transaction.atomic
def update_monthly_evaluation(
    *,
    actor: User,
    evaluation: MonthlyEvaluation,
    changes: dict[str, Any],
) -> MonthlyEvaluation:
    """Update an unlocked draft with capped supervisor-entered scores."""
    evaluation = MonthlyEvaluation.objects.select_for_update().select_related(
        "employee",
        "calendar_month",
    ).get(pk=evaluation.pk)
    _assert_supervisor_manages(actor, evaluation.employee)
    if evaluation.status != MonthlyEvaluation.Status.PROVISIONAL:
        raise ValidationError("Final evaluations are locked.")
    config = evaluation_config_for_month(evaluation.calendar_month)
    score_fields = ("innovation_score", "teamwork_score")
    for field in score_fields:
        if field in changes:
            score = changes[field]
            cap = getattr(config, f"{field.removesuffix('_score')}_weight")
            if score is not None and (score < 0 or score > cap):
                raise ValidationError({field: f"Enter a score from 0 to {cap}."})
            setattr(evaluation, field, score)
    if "supervisor_comment" in changes:
        evaluation.supervisor_comment = changes["supervisor_comment"].strip()
    if "review_date" in changes:
        evaluation.review_date = changes["review_date"]
    evaluation.config = config
    evaluation.full_clean()
    evaluation.save(update_fields=[
        *changes.keys(),
        "config",
        "updated_at",
    ])
    record_event(
        actor=actor,
        action="evaluation.draft_updated",
        subject=evaluation,
        details={"fields": sorted(changes)},
    )
    return evaluation


def _snapshot_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _snapshot_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_snapshot_value(item) for item in value]
    return value


def _configuration_snapshot(config: EvaluationConfig) -> dict[str, Any]:
    return {
        "id": config.pk,
        "effective_from": config.effective_from,
        "work_plan_weight": config.work_plan_weight,
        "time_commitment_weight": config.time_commitment_weight,
        "innovation_weight": config.innovation_weight,
        "teamwork_weight": config.teamwork_weight,
        "half_day_leave_factor": config.half_day_leave_factor,
        "grade_a_minimum": config.grade_a_minimum,
        "grade_b_minimum": config.grade_b_minimum,
        "grade_c_minimum": config.grade_c_minimum,
        "rounding_precision": config.rounding_precision,
        "weekly_task_limit": config.weekly_task_limit,
        "employees_can_view_provisional": config.employees_can_view_provisional,
    }


@transaction.atomic
def finalise_monthly_evaluation(
    *,
    actor: User,
    evaluation: MonthlyEvaluation,
) -> MonthlyEvaluation:
    """Validate readiness, snapshot all inputs, calculate, and lock the score."""
    EmployeeProfile.objects.select_for_update().get(pk=evaluation.employee_id)
    evaluation = MonthlyEvaluation.objects.select_for_update().select_related(
        "employee",
        "calendar_month",
    ).get(pk=evaluation.pk)
    _assert_supervisor_manages(actor, evaluation.employee)
    require_permission(actor, "evaluations.finalise")
    if evaluation.status != MonthlyEvaluation.Status.PROVISIONAL:
        raise ValidationError("This evaluation is already final.")

    tasks_query = Task.objects.filter(
        weekly_plan__monthly_plan__employee=evaluation.employee,
        weekly_plan__monthly_plan__calendar_month=evaluation.calendar_month,
    ).select_for_update().select_related(
        "weekly_plan__calendar_week",
    ).prefetch_related("review_records").order_by("pk")
    tasks = list(tasks_query)
    attendance = latest_attendance_record(
        evaluation.employee,
        evaluation.calendar_month,
        for_update=True,
    )
    config = evaluation_config_for_month(evaluation.calendar_month)
    calculation, detail = _calculate(
        employee=evaluation.employee,
        calendar_month=evaluation.calendar_month,
        evaluation=evaluation,
        tasks=tasks,
        attendance=attendance,
        config=config,
    )
    checklist = detail["checklist"]
    if not checklist["ready_to_finalise"]:
        missing = [
            label
            for key, label in (
                ("attendance_entered", "attendance"),
                ("all_reviewable_tasks_reviewed", "task reviews"),
                ("review_date_set", "review date"),
                ("innovation_entered", "innovation score"),
                ("teamwork_entered", "teamwork score"),
                ("has_planned_tasks", "planned tasks"),
            )
            if not checklist[key]
        ]
        raise ValidationError(f"Complete the readiness checklist: {', '.join(missing)}.")
    if calculation["status"] != "calculated":
        raise ValidationError("This month cannot be evaluated because required inputs are missing.")

    snapshot = {
        "snapshot_version": 1,
        "employee_id": evaluation.employee_id,
        "calendar_month_id": evaluation.calendar_month_id,
        "evaluation_revision": evaluation.revision,
        "evaluation_config": _configuration_snapshot(config),
        "attendance": {
            "record_id": attendance.pk,
            "revision": attendance.revision,
            "full_day_leave": attendance.full_day_leave,
            "half_day_leave": attendance.half_day_leave,
            "sick_leave": attendance.sick_leave,
            "total_working_days": attendance.total_working_days,
            "total_working_hours": attendance.total_working_hours,
            "source": attendance.source,
            "daily_present_days": attendance.daily_present_days,
            "absent_days": attendance.absent_days,
            "half_days": attendance.half_days,
            "recorded_by_id": attendance.recorded_by_id,
            "recorded_at": attendance.recorded_at,
        },
        "planned_tasks": detail["planned_tasks"],
        "approved_tasks": detail["approved_tasks"],
        "task_revisions": detail["task_revisions"],
        "innovation_score": evaluation.innovation_score,
        "teamwork_score": evaluation.teamwork_score,
        "supervisor_comment": evaluation.supervisor_comment,
        "review_date": evaluation.review_date,
        "calculation": calculation,
        "checklist": checklist,
    }
    evaluation.config = config
    evaluation.attendance_record = attendance
    evaluation.work_plan_score = Decimal(calculation["work_plan"]["score"])
    evaluation.time_commitment_score = Decimal(calculation["time_commitment"]["score"])
    evaluation.total_score = Decimal(calculation["total"]["rounded_score"])
    evaluation.grade = calculation["grade"]
    evaluation.input_snapshot = _snapshot_value(snapshot)
    evaluation.status = MonthlyEvaluation.Status.FINAL
    evaluation.finalised_by = actor
    evaluation.finalised_at = timezone.now()
    evaluation.save()
    record_event(
        actor=actor,
        action="evaluation.finalised",
        subject=evaluation,
        details={
            "revision": evaluation.revision,
            "total_score": str(evaluation.total_score),
            "grade": evaluation.grade,
            "snapshot_version": 1,
        },
    )
    recompute_employee_rollups(
        employee=evaluation.employee,
        bs_year=evaluation.calendar_month.bs_year,
    )
    return evaluation


@transaction.atomic
def unlock_monthly_evaluation(
    *,
    actor: User,
    evaluation: MonthlyEvaluation,
    reason: str,
) -> MonthlyEvaluation:
    """Preserve a final version and create a reason-audited editable successor."""
    require_permission(actor, "evaluations.unlock")
    reason = reason.strip()
    if not reason:
        raise ValidationError({"reason": "A reason is required to unlock a final evaluation."})
    evaluation = MonthlyEvaluation.objects.select_for_update().select_related(
        "employee",
        "calendar_month",
    ).get(pk=evaluation.pk)
    _assert_employee_visible(actor, evaluation.employee)
    if evaluation.status != MonthlyEvaluation.Status.FINAL:
        raise ValidationError("Only a final evaluation can be unlocked.")
    latest = MonthlyEvaluation.objects.filter(
        employee=evaluation.employee,
        calendar_month=evaluation.calendar_month,
    ).order_by("-revision").first()
    if latest.pk != evaluation.pk:
        raise ValidationError("Only the latest evaluation revision can be unlocked.")
    config = evaluation_config_for_month(evaluation.calendar_month)
    draft = MonthlyEvaluation(
        employee=evaluation.employee,
        calendar_month=evaluation.calendar_month,
        revision=evaluation.revision + 1,
        supersedes=evaluation,
        config=config,
        innovation_score=evaluation.innovation_score,
        teamwork_score=evaluation.teamwork_score,
        supervisor_comment=evaluation.supervisor_comment,
        review_date=evaluation.review_date,
        created_by=actor,
    )
    draft.save()
    record_event(
        actor=actor,
        action="evaluation.unlocked",
        subject=draft,
        details={
            "previous_evaluation_id": evaluation.pk,
            "new_revision": draft.revision,
            "reason": reason,
        },
    )
    recompute_employee_rollups(
        employee=evaluation.employee,
        bs_year=evaluation.calendar_month.bs_year,
    )
    return draft


def _quarter_for_month(month_number: int) -> int:
    return (month_number - 1) // 3 + 1


def _rollup_config(
    *,
    bs_year: int,
    end_month_number: int,
    evaluations: dict[int, MonthlyEvaluation],
) -> EvaluationConfig:
    end_month = CalendarMonth.objects.filter(
        bs_year=bs_year,
        month_number=end_month_number,
    ).first()
    if end_month:
        return evaluation_config_for_month(end_month)
    source = next(
        (
            evaluations[month_number]
            for month_number in range(end_month_number, max(0, end_month_number - 3), -1)
            if month_number in evaluations
        ),
        None,
    )
    if source:
        return source.config
    config = EvaluationConfig.objects.order_by("-effective_from").first()
    if config is None:
        raise ValidationError("Evaluation settings must be configured before roll-ups can be computed.")
    return config


@transaction.atomic
def recompute_employee_rollups(
    *,
    employee: EmployeeProfile,
    bs_year: int,
) -> tuple[list[QuarterlyEvaluation], AnnualEvaluation]:
    """Rebuild quarter and year results from each month's latest final version."""
    EmployeeProfile.objects.select_for_update().get(pk=employee.pk)
    evaluations_by_month: dict[int, MonthlyEvaluation] = {}
    evaluations = MonthlyEvaluation.objects.filter(
        employee=employee,
        calendar_month__bs_year=bs_year,
    ).select_related("config", "calendar_month").order_by(
        "calendar_month__month_number",
        "-revision",
    )
    for evaluation in evaluations:
        if evaluation.status == MonthlyEvaluation.Status.FINAL:
            evaluations_by_month.setdefault(evaluation.calendar_month.month_number, evaluation)

    quarterly_records = []
    quarterly_results = []
    for quarter in range(1, 5):
        first_month = (quarter - 1) * 3 + 1
        month_numbers = range(first_month, first_month + 3)
        final_monthly = {
            month_number: evaluations_by_month.get(month_number)
            for month_number in month_numbers
        }
        scores = [
            monthly.total_score if monthly else None
            for monthly in final_monthly.values()
        ]
        config = _rollup_config(
            bs_year=bs_year,
            end_month_number=first_month + 2,
            evaluations=evaluations_by_month,
        )
        result = calculate_quarterly_average(scores, rules=evaluation_rules(config))
        source_months = [
            {
                "month_number": month_number,
                "monthly_evaluation_id": (
                    monthly.pk
                    if monthly else None
                ),
                "score": (
                    str(monthly.total_score)
                    if monthly else None
                ),
            }
            for month_number, monthly in final_monthly.items()
        ]
        record, _ = QuarterlyEvaluation.objects.update_or_create(
            employee=employee,
            bs_year=bs_year,
            quarter=quarter,
            defaults={
                "status": result["status"],
                "average_score": (
                    Decimal(result["average_score"])
                    if result["average_score"] is not None
                    else None
                ),
                "grade": result["grade"] or "",
                "included_count": result["included_count"],
                "source_snapshot": {
                    "months": source_months,
                    "calculation": result,
                    "evaluation_config_id": config.pk,
                },
            },
        )
        quarterly_records.append(record)
        quarterly_results.append(result)

    annual_config = _rollup_config(
        bs_year=bs_year,
        end_month_number=12,
        evaluations=evaluations_by_month,
    )
    annual_result = calculate_annual_average(
        quarterly_results,
        rules=evaluation_rules(annual_config),
    )
    annual, _ = AnnualEvaluation.objects.update_or_create(
        employee=employee,
        bs_year=bs_year,
        defaults={
            "status": annual_result["status"],
            "average_score": (
                Decimal(annual_result["average_score"])
                if annual_result["average_score"] is not None
                else None
            ),
            "grade": annual_result["grade"] or "",
            "included_count": annual_result["included_count"],
            "source_snapshot": {
                "quarterly_evaluation_ids": [record.pk for record in quarterly_records],
                "quarters": quarterly_results,
                "calculation": annual_result,
                "evaluation_config_id": annual_config.pk,
            },
        },
    )
    return quarterly_records, annual


def employee_performance(actor: User) -> dict[str, Any]:
    """Return visible monthly scores and provisional-aware quarter/year summaries."""
    try:
        employee = EmployeeProfile.objects.get(user=actor)
    except EmployeeProfile.DoesNotExist as error:
        raise PermissionDenied("An employee profile is required to view performance.") from error
    require_permission(actor, "evaluations.view_own")
    months = list(CalendarMonth.objects.order_by("bs_year", "month_number"))
    latest_by_month = {}
    latest_final_by_month = {}
    evaluations = MonthlyEvaluation.objects.filter(employee=employee).select_related(
        "config",
        "calendar_month",
    ).order_by("calendar_month__bs_year", "calendar_month__month_number", "-revision")
    for evaluation in evaluations:
        latest_by_month.setdefault(evaluation.calendar_month_id, evaluation)
        if evaluation.status == MonthlyEvaluation.Status.FINAL:
            latest_final_by_month.setdefault(evaluation.calendar_month_id, evaluation)

    results_by_year: dict[int, dict[str, Any]] = {}
    for month in months:
        evaluation = latest_by_month.get(month.pk)
        if (
            evaluation
            and evaluation.status == MonthlyEvaluation.Status.PROVISIONAL
            and not evaluation.config.employees_can_view_provisional
        ):
            evaluation = latest_final_by_month.get(month.pk)
        month_data = {
            "calendar_month_id": month.pk,
            "name": month.name,
            "bs_year": month.bs_year,
            "month_number": month.month_number,
            "status": "not_evaluated",
            "total_score": None,
            "grade": None,
            "revision": None,
            "supervisor_comment": "",
            "review_date": None,
            "snapshot": None,
        }
        if evaluation:
            visible = (
                evaluation.status == MonthlyEvaluation.Status.FINAL
                or evaluation.config.employees_can_view_provisional
            )
            if visible:
                total_score = (
                    str(evaluation.total_score) if evaluation.total_score is not None else None
                )
                grade = evaluation.grade or None
                visible_status = evaluation.status
                if evaluation.status == MonthlyEvaluation.Status.PROVISIONAL:
                    workbench = _workbench(
                        employee=employee,
                        calendar_month=month,
                        evaluation=evaluation,
                    )
                    visible_status = workbench["status"]
                    if visible_status != "not_evaluated":
                        total_score = workbench["calculation"]["total"]["rounded_score"]
                        grade = workbench["calculation"]["grade"]
                month_data.update(
                    status=visible_status,
                    total_score=total_score,
                    grade=grade,
                    revision=evaluation.revision,
                    supervisor_comment=evaluation.supervisor_comment,
                    review_date=evaluation.review_date.isoformat() if evaluation.review_date else None,
                    snapshot=evaluation.input_snapshot if evaluation.status == MonthlyEvaluation.Status.FINAL else None,
                )
        year_data = results_by_year.setdefault(
            month.bs_year,
            {"bs_year": month.bs_year, "months": [], "quarters": []},
        )
        year_data["months"].append(month_data)

    for year_data in results_by_year.values():
        year_months = year_data["months"]
        quarter_results = []
        stored_quarters = {
            item.quarter: item
            for item in QuarterlyEvaluation.objects.filter(
                employee=employee,
                bs_year=year_data["bs_year"],
            )
        }
        for quarter_number in range(1, 5):
            quarter_months = [
                month_data
                for month_data in year_months
                if _quarter_for_month(month_data["month_number"]) == quarter_number
            ]
            final_scores = [
                month_data["total_score"] if month_data["status"] == MonthlyEvaluation.Status.FINAL else None
                for month_data in quarter_months
            ]
            last_month_number = quarter_number * 3
            last_month = next(
                (month for month in months if month.bs_year == year_data["bs_year"] and month.month_number == last_month_number),
                None,
            )
            config = evaluation_config_for_month(last_month) if last_month else EvaluationConfig.objects.order_by("-effective_from").first()
            rules = evaluation_rules(config)
            stored_result = stored_quarters.get(quarter_number)
            result = (
                {
                    "status": stored_result.status,
                    "included_count": stored_result.included_count,
                    "required_count": 3,
                    "average_score": (
                        str(stored_result.average_score)
                        if stored_result.average_score is not None
                        else None
                    ),
                    "grade": stored_result.grade or None,
                }
                if stored_result
                else calculate_quarterly_average(final_scores, rules=rules)
            )
            result.update(
                quarter=quarter_number,
                months=[month_data["name"] for month_data in quarter_months],
            )
            year_data["quarters"].append(result)
            quarter_results.append(result)
        final_month = next(
            (month for month in months if month.bs_year == year_data["bs_year"] and month.month_number == 12),
            None,
        )
        annual_config = evaluation_config_for_month(final_month) if final_month else EvaluationConfig.objects.order_by("-effective_from").first()
        stored_annual = AnnualEvaluation.objects.filter(
            employee=employee,
            bs_year=year_data["bs_year"],
        ).first()
        year_data["annual"] = (
            {
                "status": stored_annual.status,
                "included_count": stored_annual.included_count,
                "required_count": 4,
                "average_score": (
                    str(stored_annual.average_score)
                    if stored_annual.average_score is not None
                    else None
                ),
                "grade": stored_annual.grade or None,
            }
            if stored_annual
            else calculate_annual_average(
                quarter_results,
                rules=evaluation_rules(annual_config),
            )
        )
    return {"years": list(results_by_year.values())}
