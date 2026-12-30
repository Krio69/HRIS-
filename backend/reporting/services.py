"""Role-scoped dashboards, timeliness reporting, and workbook exports."""

from io import BytesIO
from typing import Any, Iterable

from django.core.exceptions import PermissionDenied
from django.db.models import Count, QuerySet
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission, require_permission
from accounts.scopes import scope_employee_profiles
from attendance.models import AttendanceRecord
from calendar_app.models import CalendarMonth, CalendarWeek
from evaluation.models import AnnualEvaluation, MonthlyEvaluation, QuarterlyEvaluation
from planning.models import Task


def _report_employees(user: User) -> QuerySet[EmployeeProfile]:
    """Return employee records visible through report-specific capabilities."""
    return scope_employee_profiles(
        EmployeeProfile.objects.select_related("user", "department"),
        user,
        own_permission="reports.view_own",
        team_permissions=("reports.view_team",),
        all_permission="reports.view_all",
    )


def _current_month() -> CalendarMonth | None:
    today = timezone.localdate()
    return (
        CalendarMonth.objects.filter(ad_start__lte=today, ad_end__gte=today).first()
        or CalendarMonth.objects.filter(ad_start__lte=today).order_by("-ad_end").first()
        or CalendarMonth.objects.order_by("-bs_year", "-month_number").first()
    )


def _latest_monthly_evaluations(
    employee_ids: Iterable[int],
    bs_year: int,
    *,
    final_only: bool = False,
) -> dict[tuple[int, int], MonthlyEvaluation]:
    latest = {}
    evaluations = MonthlyEvaluation.objects.filter(
        employee_id__in=employee_ids,
        calendar_month__bs_year=bs_year,
    ).select_related("calendar_month").order_by(
        "employee_id",
        "calendar_month__month_number",
        "-revision",
    )
    if final_only:
        evaluations = evaluations.filter(status=MonthlyEvaluation.Status.FINAL)
    for evaluation in evaluations:
        latest.setdefault((evaluation.employee_id, evaluation.calendar_month.month_number), evaluation)
    return latest


def _week_status(employee: EmployeeProfile) -> dict[str, Any]:
    today = timezone.localdate()
    week = CalendarWeek.objects.filter(start_date__lte=today, end_date__gte=today).first()
    if week is None:
        week = CalendarWeek.objects.filter(start_date__lte=today).order_by("-start_date").first()
    if week is None:
        return {"week_number": None, "planned": 0, "submitted": 0, "approved": 0, "pending_review": 0}
    tasks = Task.objects.filter(
        weekly_plan__monthly_plan__employee=employee,
        weekly_plan__calendar_week=week,
        archived_at__isnull=True,
    )
    return {
        "week_number": week.week_number,
        "planned": tasks.count(),
        "submitted": tasks.filter(submitted_at__isnull=False).count(),
        "approved": tasks.filter(approved_at__isnull=False).count(),
        "pending_review": tasks.filter(
            submitted_at__isnull=False,
            reviewed_at__isnull=True,
        ).count(),
    }


def _employee_dashboard(employee: EmployeeProfile) -> dict[str, Any]:
    current_month = _current_month()
    current_year = current_month.bs_year if current_month else timezone.localdate().year
    pending_reviews = Task.objects.filter(
        weekly_plan__monthly_plan__employee=employee,
        submitted_at__isnull=False,
        reviewed_at__isnull=True,
        archived_at__isnull=True,
    ).count()
    months = list(CalendarMonth.objects.filter(bs_year=current_year).order_by("month_number"))
    latest = _latest_monthly_evaluations([employee.pk], current_year, final_only=True)
    trend = []
    for month in months:
        evaluation = latest.get((employee.pk, month.month_number))
        trend.append({
            "month": month.name,
            "month_number": month.month_number,
            "score": (
                float(evaluation.total_score)
                if evaluation
                and evaluation.status == MonthlyEvaluation.Status.FINAL
                and evaluation.total_score is not None
                else None
            ),
            "status": evaluation.status if evaluation else "not_evaluated",
        })
    return {
        "employee": {
            "id": employee.pk,
            "name": employee.user.get_full_name() or employee.user.username,
        },
        "week_status": _week_status(employee),
        "pending_reviews": pending_reviews,
        "monthly_trend": trend,
        "bs_year": current_year,
    }


def _supervisor_dashboard(employees: list[EmployeeProfile]) -> dict[str, Any]:
    current_month = _current_month()
    employee_ids = [employee.pk for employee in employees]
    cards = []
    checklist = []
    review_queue = []
    if current_month and employee_ids:
        evaluations = _latest_monthly_evaluations(employee_ids, current_month.bs_year)
        month_tasks = Task.objects.filter(
            weekly_plan__monthly_plan__employee_id__in=employee_ids,
            weekly_plan__monthly_plan__calendar_month=current_month,
            archived_at__isnull=True,
        )
        pending_by_employee = {
            row["weekly_plan__monthly_plan__employee_id"]: row["count"]
            for row in month_tasks.filter(
                submitted_at__isnull=False,
                reviewed_at__isnull=True,
            ).values("weekly_plan__monthly_plan__employee_id").annotate(count=Count("pk"))
        }
        attendance_ids = set(AttendanceRecord.objects.filter(
            employee_id__in=employee_ids,
            calendar_month=current_month,
        ).values_list("employee_id", flat=True))
        for employee in employees:
            evaluation = evaluations.get((employee.pk, current_month.month_number))
            pending = pending_by_employee.get(employee.pk, 0)
            cards.append({
                "employee_id": employee.pk,
                "name": employee.user.get_full_name() or employee.user.username,
                "department": employee.department.name if employee.department_id else "",
                "pending_reviews": pending,
                "evaluation_status": evaluation.status if evaluation else "not_started",
                "score": (
                    float(evaluation.total_score)
                    if evaluation and evaluation.status == MonthlyEvaluation.Status.FINAL
                    and evaluation.total_score is not None
                    else None
                ),
            })
            checklist.append({
                "employee_id": employee.pk,
                "name": employee.user.get_full_name() or employee.user.username,
                "attendance_entered": employee.pk in attendance_ids,
                "pending_task_reviews": pending,
                "evaluation_started": evaluation is not None,
                "evaluation_final": bool(
                    evaluation and evaluation.status == MonthlyEvaluation.Status.FINAL
                ),
            })
        today = timezone.now()
        queue = month_tasks.filter(
            submitted_at__isnull=False,
            reviewed_at__isnull=True,
        ).select_related("weekly_plan__monthly_plan__employee__user").order_by("submitted_at", "pk")[:50]
        for task in queue:
            review_queue.append({
                "task_id": task.pk,
                "description": task.description,
                "employee": (
                    task.employee.user.get_full_name()
                    or task.employee.user.username
                ),
                "submitted_at": task.submitted_at.isoformat(),
                "age_days": max(0, (today - task.submitted_at).days),
            })
    return {
        "month": (
            {"id": current_month.pk, "name": current_month.name, "bs_year": current_month.bs_year}
            if current_month else None
        ),
        "team_cards": cards,
        "review_queue": review_queue,
        "month_end_checklist": checklist,
    }


def _admin_dashboard(employees: list[EmployeeProfile]) -> dict[str, Any]:
    current_month = _current_month()
    employee_ids = [employee.pk for employee in employees if employee.user.is_active]
    denominator = len(employee_ids)
    final_by_employee = {}
    if current_month:
        month_evaluations = MonthlyEvaluation.objects.filter(
            employee_id__in=employee_ids,
            calendar_month=current_month,
        ).order_by("employee_id", "-revision")
        for evaluation in month_evaluations:
            final_by_employee.setdefault(evaluation.employee_id, evaluation)
        final_count = sum(
            evaluation.status == MonthlyEvaluation.Status.FINAL
            for evaluation in final_by_employee.values()
        )
        month_tasks = Task.objects.filter(
            weekly_plan__monthly_plan__employee_id__in=employee_ids,
            weekly_plan__monthly_plan__calendar_month=current_month,
            archived_at__isnull=True,
        )
        reviewed_count = month_tasks.filter(reviewed_at__isnull=False).count()
        approved_count = month_tasks.filter(approved_at__isnull=False).count()
        pending_count = month_tasks.filter(
            submitted_at__isnull=False,
            reviewed_at__isnull=True,
        ).count()
        grade_distribution = {
            grade: sum(
                evaluation.status == MonthlyEvaluation.Status.FINAL
                and evaluation.grade == grade
                for evaluation in final_by_employee.values()
            )
            for grade in ("A", "B", "C", "D")
        }
        attendance_count = AttendanceRecord.objects.filter(
            employee_id__in=employee_ids,
            calendar_month=current_month,
        ).values("employee_id").distinct().count()
    else:
        final_count = reviewed_count = approved_count = pending_count = attendance_count = 0
        grade_distribution = dict.fromkeys(("A", "B", "C", "D"), 0)
    return {
        "month": (
            {"name": current_month.name, "bs_year": current_month.bs_year}
            if current_month else None
        ),
        "active_employee_count": denominator,
        "completion_rate": round(final_count * 100 / denominator, 2) if denominator else 0,
        "approval_rate": round(approved_count * 100 / reviewed_count, 2) if reviewed_count else 0,
        "grade_distribution": [
            {"grade": grade, "count": count}
            for grade, count in grade_distribution.items()
        ],
        "review_backlog": pending_count,
        "attendance_completeness": round(attendance_count * 100 / denominator, 2) if denominator else 0,
    }


def role_dashboard(actor: User) -> dict[str, Any]:
    """Build only the dashboard sections permitted to the signed-in user."""
    result: dict[str, Any] = {}
    employees = list(_report_employees(actor))
    if has_permission(actor, "reports.view_own"):
        profile = next((item for item in employees if item.user_id == actor.pk), None)
        if profile:
            result["employee"] = _employee_dashboard(profile)
    # Deleted people leave the dashboards, but their records can still be exported.
    current_employees = [item for item in employees if item.user.deleted_at is None]
    if has_permission(actor, "reports.view_team"):
        result["supervisor"] = _supervisor_dashboard(current_employees)
    if has_permission(actor, "reports.view_all"):
        result["admin"] = _admin_dashboard(current_employees)
    if has_permission(actor, "reports.export"):
        current_month = _current_month()
        result["export_options"] = {
            "employees": [
                {
                    "id": employee.pk,
                    "name": employee.user.get_full_name() or employee.user.username,
                }
                for employee in employees
            ],
            "current_month_id": current_month.pk if current_month else None,
            "months": [
                {
                    "id": month.pk,
                    "name": month.name,
                    "bs_year": month.bs_year,
                }
                for month in CalendarMonth.objects.order_by("-bs_year", "month_number")
            ],
            "years": list(
                CalendarMonth.objects.order_by("-bs_year")
                .values_list("bs_year", flat=True)
                .distinct()
            ),
        }
    return result


def supervisor_timeliness(actor: User) -> dict[str, Any]:
    """List pending submitted tasks by age within the caller's authorized team."""
    if not (
        has_permission(actor, "reports.view_team")
        or has_permission(actor, "reports.view_all")
    ):
        raise PermissionDenied("Team report access is required.")
    employees = _report_employees(actor)
    tasks = Task.objects.filter(
        weekly_plan__monthly_plan__employee__in=employees,
        submitted_at__isnull=False,
        reviewed_at__isnull=True,
        archived_at__isnull=True,
    ).select_related(
        "weekly_plan__monthly_plan__employee__user",
        "weekly_plan__calendar_week",
    ).order_by("submitted_at", "pk")
    now = timezone.now()
    return {
        "tasks": [
            {
                "task_id": task.pk,
                "description": task.description,
                "employee_id": task.employee.pk,
                "employee": task.employee.user.get_full_name() or task.employee.user.username,
                "week_number": task.weekly_plan.calendar_week.week_number,
                "submitted_at": task.submitted_at.isoformat(),
                "age_days": max(0, (now - task.submitted_at).days),
            }
            for task in tasks
        ]
    }


def _resolve_export_employee(actor: User, employee_id: int | None) -> EmployeeProfile:
    require_permission(actor, "reports.export")
    employees = _report_employees(actor)
    if employee_id is None and has_permission(actor, "reports.view_own"):
        employee_id = EmployeeProfile.objects.filter(user=actor).values_list("pk", flat=True).first()
    employee = employees.filter(pk=employee_id).first() if employee_id else None
    if employee is None:
        raise PermissionDenied("The requested employee is outside your report access.")
    return employee


def _format_sheet(sheet, headers: list[str], rows: list[list[Any]]) -> None:
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D4ED8")
    for row in rows:
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column) + 2, 48)
        sheet.column_dimensions[column[0].column_letter].width = max(width, 12)


def _latest_evaluations(
    employee: EmployeeProfile,
    months: list[CalendarMonth],
    *,
    final_only: bool = False,
) -> dict[int, MonthlyEvaluation]:
    latest = {}
    query = MonthlyEvaluation.objects.filter(
        employee=employee,
        calendar_month__in=months,
    ).select_related("calendar_month", "config").order_by("calendar_month__month_number", "-revision")
    if final_only:
        query = query.filter(status=MonthlyEvaluation.Status.FINAL)
    for evaluation in query:
        latest.setdefault(evaluation.calendar_month_id, evaluation)
    return latest


def _task_export_rows(employee: EmployeeProfile, months: list[CalendarMonth]) -> list[list[Any]]:
    tasks = Task.objects.filter(
        weekly_plan__monthly_plan__employee=employee,
        weekly_plan__monthly_plan__calendar_month__in=months,
        archived_at__isnull=True,
    ).select_related(
        "weekly_plan__monthly_plan__calendar_month",
        "weekly_plan__calendar_week",
    ).prefetch_related("review_records").order_by(
        "weekly_plan__monthly_plan__calendar_month__month_number",
        "weekly_plan__calendar_week__week_number",
        "pk",
    )
    rows = []
    for task in tasks:
        review = task.review_records.order_by("-created_at", "-pk").first()
        rows.append([
            task.weekly_plan.monthly_plan.calendar_month.name,
            task.weekly_plan.calendar_week.week_number,
            task.description,
            task.get_submission_status_display(),
            review.get_decision_display() if review else "",
            review.created_at.isoformat() if review else "",
        ])
    return rows


def _monthly_summary_rows(
    actor: User,
    employee: EmployeeProfile,
    months: list[CalendarMonth],
) -> list[list[Any]]:
    latest = _latest_evaluations(employee, months)
    latest_final = _latest_evaluations(employee, months, final_only=True)
    employee_name = employee.user.get_full_name() or employee.user.username
    rows = []
    for month in months:
        evaluation = latest.get(month.pk)
        if (
            actor.pk == employee.user_id
            and evaluation
            and evaluation.status == MonthlyEvaluation.Status.PROVISIONAL
            and not evaluation.config.employees_can_view_provisional
        ):
            evaluation = latest_final.get(month.pk)
        rows.append([
            employee_name,
            month.name,
            month.bs_year,
            evaluation.status if evaluation else "not_evaluated",
            float(evaluation.work_plan_score) if evaluation and evaluation.work_plan_score is not None else None,
            float(evaluation.time_commitment_score) if evaluation and evaluation.time_commitment_score is not None else None,
            float(evaluation.innovation_score) if evaluation and evaluation.innovation_score is not None else None,
            float(evaluation.teamwork_score) if evaluation and evaluation.teamwork_score is not None else None,
            float(evaluation.total_score) if evaluation and evaluation.total_score is not None else None,
            evaluation.grade if evaluation else "",
            evaluation.review_date.isoformat() if evaluation and evaluation.review_date else "",
            evaluation.supervisor_comment if evaluation else "",
        ])
    return rows


def month_workbook(*, actor: User, employee_id: int | None, calendar_month_id: int) -> bytes:
    """Build a workbook for one employee and Nepali calendar month."""
    employee = _resolve_export_employee(actor, employee_id)
    month = CalendarMonth.objects.get(pk=calendar_month_id)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Monthly summary"
    _format_sheet(
        summary,
        [
            "Employee", "Month", "BS year", "Status", "Work Plan", "Time Commitment",
            "Innovation", "Teamwork", "Total", "Grade", "Review date", "Supervisor comment",
        ],
        _monthly_summary_rows(actor, employee, [month]),
    )
    tasks_sheet = workbook.create_sheet("Tasks")
    _format_sheet(
        tasks_sheet,
        ["Month", "Week", "Task", "Submission status", "Latest decision", "Reviewed at"],
        _task_export_rows(employee, [month]),
    )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def year_workbook(*, actor: User, employee_id: int | None, bs_year: int) -> bytes:
    """Build a year workbook with monthly, quarterly, annual, and task detail."""
    employee = _resolve_export_employee(actor, employee_id)
    months = list(CalendarMonth.objects.filter(bs_year=bs_year).order_by("month_number"))
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Year summary"
    _format_sheet(
        summary,
        [
            "Employee", "Month", "BS year", "Status", "Work Plan", "Time Commitment",
            "Innovation", "Teamwork", "Total", "Grade", "Review date", "Supervisor comment",
        ],
        _monthly_summary_rows(actor, employee, months),
    )
    stored_quarters = {
        item.quarter: item
        for item in QuarterlyEvaluation.objects.filter(employee=employee, bs_year=bs_year)
    }
    quarter_rows = [
        [
            f"Q{quarter}",
            item.status if item else "not_evaluated",
            float(item.average_score) if item and item.average_score is not None else None,
            item.grade if item else "",
            item.included_count if item else 0,
        ]
        for quarter in range(1, 5)
        for item in [stored_quarters.get(quarter)]
    ]
    annual = AnnualEvaluation.objects.filter(employee=employee, bs_year=bs_year).first()
    quarter_rows.append([
        "Annual",
        annual.status if annual else "not_evaluated",
        float(annual.average_score) if annual and annual.average_score is not None else None,
        annual.grade if annual else "",
        annual.included_count if annual else 0,
    ])
    rollups = workbook.create_sheet("Quarterly and annual")
    _format_sheet(rollups, ["Period", "Status", "Average score", "Grade", "Included periods"], quarter_rows)
    tasks_sheet = workbook.create_sheet("Tasks")
    _format_sheet(
        tasks_sheet,
        ["Month", "Week", "Task", "Submission status", "Latest decision", "Reviewed at"],
        _task_export_rows(employee, months),
    )
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
