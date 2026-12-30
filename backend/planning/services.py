from datetime import date
from typing import Any

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Q, QuerySet
from django.utils import timezone

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission, require_permission
from accounts.scopes import scope_employee_profiles
from audit.services import record_event
from calendar_app.models import CalendarMonth, CalendarWeek
from evaluation.models import EvaluationConfig
from notifications.models import Notification
from notifications.services import create_notification
from organisation.models import SupervisorAssignment
from planning.models import (
    DailyWorkEntry,
    DailyWorkReviewRecord,
    DailyWorkSubmission,
    Initiative,
    MonthlyComment,
    MonthlyFocus,
    MonthlyPlan,
    ProgressEntry,
    Task,
    TaskRevision,
    TodoItem,
    WeeklyPlan,
)


def scoped_monthly_plans(user: User) -> QuerySet[MonthlyPlan]:
    """Return only monthly plans visible under the caller's HRIS permissions."""
    employees = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        user,
        own_permission="tasks.view_own",
        team_permissions=("tasks.view_team",),
        all_permission="tasks.view_all",
    )
    return MonthlyPlan.objects.filter(
        employee__in=employees,
        employee__user__is_active=True,
    )


def _employee_profile(user: User) -> EmployeeProfile:
    try:
        return EmployeeProfile.objects.get(user=user)
    except EmployeeProfile.DoesNotExist as error:
        raise ValidationError("An employee profile is required for work planning.") from error


def _is_current_supervisor(user: User, employee: EmployeeProfile) -> bool:
    today = timezone.localdate()
    return SupervisorAssignment.objects.filter(
        employee=employee,
        supervisor=user,
        valid_from__lte=today,
    ).filter(Q(valid_to__isnull=True) | Q(valid_to__gt=today)).exists()


def _assert_plan_access(user: User, plan: MonthlyPlan) -> None:
    if scoped_monthly_plans(user).filter(pk=plan.pk).exists():
        return
    raise PermissionDenied("You do not have access to this employee's work plan.")


def _can_manage_employee_tasks(user: User, employee: EmployeeProfile) -> bool:
    if employee.user_id == user.pk and has_permission(user, "tasks.create"):
        return True
    return (
        has_permission(user, "tasks.assign")
        and _is_current_supervisor(user, employee)
    )


def _weekly_limit(on_date: date) -> int:
    config = EvaluationConfig.objects.filter(
        effective_from__lte=on_date,
    ).order_by("-effective_from").first()
    if config is None:
        raise ValidationError("No weekly task limit is configured for this date.")
    return config.weekly_task_limit


@transaction.atomic
def create_monthly_plan(
    *,
    actor: User,
    calendar_month: CalendarMonth,
    goal: str = "",
) -> MonthlyPlan:
    """Create one monthly plan for the signed-in employee and selected BS month."""
    require_permission(actor, "tasks.create")
    employee = _employee_profile(actor)
    try:
        plan = MonthlyPlan.objects.create(
            employee=employee,
            calendar_month=calendar_month,
            goal=goal.strip(),
        )
    except IntegrityError as error:
        raise ValidationError("A monthly plan already exists for that month.") from error
    record_event(
        actor=actor,
        action="planning.monthly_plan_created",
        subject=plan,
        details={"calendar_month_id": calendar_month.pk},
    )
    return plan


@transaction.atomic
def update_monthly_plan(*, actor: User, plan: MonthlyPlan, goal: str) -> MonthlyPlan:
    """Update an employee's monthly goal without replacing its plan items."""
    _assert_plan_access(actor, plan)
    if plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can update their monthly goal.")
    require_permission(actor, "tasks.update_own")
    plan.goal = goal.strip()
    plan.save(update_fields=["goal", "updated_at"])
    record_event(actor=actor, action="planning.monthly_plan_updated", subject=plan)
    return plan


@transaction.atomic
def add_monthly_focus(
    *,
    actor: User,
    plan: MonthlyPlan,
    area: str,
    custom_area: str = "",
) -> MonthlyFocus:
    """Add a focus area to an employee-owned monthly plan."""
    _assert_plan_access(actor, plan)
    if plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can update their monthly focus.")
    require_permission(actor, "tasks.update_own")
    focus = MonthlyFocus(monthly_plan=plan, area=area, custom_area=custom_area.strip())
    focus.full_clean()
    try:
        focus.save()
    except IntegrityError as error:
        raise ValidationError("That focus area is already on this monthly plan.") from error
    record_event(actor=actor, action="planning.monthly_focus_added", subject=focus)
    return focus


@transaction.atomic
def add_monthly_todo(
    *,
    actor: User,
    plan: MonthlyPlan,
    description: str,
) -> TodoItem:
    """Add a to-do item without deleting existing monthly work."""
    _assert_plan_access(actor, plan)
    if plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can update their monthly to-do list.")
    require_permission(actor, "tasks.update_own")
    text = description.strip()
    if not text:
        raise ValidationError("A to-do description is required.")
    item = TodoItem.objects.create(monthly_plan=plan, description=text)
    record_event(actor=actor, action="planning.monthly_todo_added", subject=item)
    return item


@transaction.atomic
def update_monthly_todo(
    *,
    actor: User,
    item: TodoItem,
    is_complete: bool,
) -> TodoItem:
    """Update an employee's to-do completion state and audit the change."""
    plan = item.monthly_plan
    _assert_plan_access(actor, plan)
    if plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can update this to-do.")
    require_permission(actor, "tasks.update_own")
    if item.is_complete != is_complete:
        item.is_complete = is_complete
        item.save(update_fields=["is_complete"])
        record_event(
            actor=actor,
            action="planning.monthly_todo_status_changed",
            subject=item,
            details={"is_complete": is_complete},
        )
    return item


@transaction.atomic
def add_monthly_initiative(
    *,
    actor: User,
    plan: MonthlyPlan,
    title: str,
    description: str = "",
) -> Initiative:
    """Add an initiative to an employee-owned monthly plan."""
    _assert_plan_access(actor, plan)
    if plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can update their monthly initiatives.")
    require_permission(actor, "tasks.update_own")
    clean_title = title.strip()
    if not clean_title:
        raise ValidationError("An initiative title is required.")
    initiative = Initiative.objects.create(
        monthly_plan=plan,
        title=clean_title,
        description=description.strip(),
    )
    record_event(actor=actor, action="planning.initiative_added", subject=initiative)
    return initiative


@transaction.atomic
def create_weekly_plan(
    *,
    actor: User,
    monthly_plan: MonthlyPlan,
    calendar_week: CalendarWeek,
) -> WeeklyPlan:
    """Create a week plan whose date range overlaps its selected BS month."""
    _assert_plan_access(actor, monthly_plan)
    if monthly_plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can create their weekly plan.")
    require_permission(actor, "tasks.create")
    month = monthly_plan.calendar_month
    if calendar_week.end_date < month.ad_start or calendar_week.start_date > month.ad_end:
        raise ValidationError("Choose a week that overlaps the selected Nepali month.")
    try:
        weekly_plan = WeeklyPlan.objects.create(
            monthly_plan=monthly_plan,
            calendar_week=calendar_week,
        )
    except IntegrityError as error:
        raise ValidationError("A weekly plan already exists for this month and week.") from error
    record_event(
        actor=actor,
        action="planning.weekly_plan_created",
        subject=weekly_plan,
        details={"calendar_week_id": calendar_week.pk},
    )
    return weekly_plan


@transaction.atomic
def create_task(
    *,
    actor: User,
    weekly_plan: WeeklyPlan,
    description: str,
    completion_day: int,
    considerations: str = "",
    link: str = "",
    submission_status: str = Task.SubmissionStatus.NO,
    additional_comments: str = "",
    carry_forward_from: Task | None = None,
) -> Task:
    """Create an employee or supervisor task subject to the dated task limit."""
    weekly_plan = WeeklyPlan.objects.select_for_update().select_related(
        "monthly_plan__employee__user",
        "calendar_week",
    ).get(pk=weekly_plan.pk)
    employee = weekly_plan.monthly_plan.employee
    if not _can_manage_employee_tasks(actor, employee):
        raise PermissionDenied("You cannot add tasks to this employee's plan.")
    if actor.pk == employee.user_id:
        require_permission(actor, "tasks.create")
        added_by = Task.AddedBy.EMPLOYEE
    else:
        require_permission(actor, "tasks.assign")
        added_by = Task.AddedBy.SUPERVISOR
    limit = _weekly_limit(weekly_plan.calendar_week.start_date)
    EmployeeProfile.objects.select_for_update().get(pk=employee.pk)
    task_count = Task.objects.filter(
        weekly_plan__monthly_plan__employee=employee,
        weekly_plan__calendar_week=weekly_plan.calendar_week,
        archived_at__isnull=True,
    ).count()
    if task_count >= limit:
        raise ValidationError(f"This week is limited to {limit} tasks.")
    if submission_status == Task.SubmissionStatus.YES:
        raise ValidationError("Use the submit action to submit a task for review.")
    task = Task.objects.create(
        weekly_plan=weekly_plan,
        description=description.strip(),
        completion_day=completion_day,
        considerations=considerations.strip(),
        link=link.strip(),
        submission_status=submission_status,
        additional_comments=additional_comments.strip(),
        added_by=added_by,
        created_by=actor,
        carry_forward_from=carry_forward_from,
    )
    record_event(
        actor=actor,
        action="planning.task_created",
        subject=task,
        details={"added_by": added_by, "weekly_plan_id": weekly_plan.pk},
    )
    return task


@transaction.atomic
def update_task(*, actor: User, task: Task, changes: dict[str, Any]) -> Task:
    """Update an editable employee task while preserving review-state invariants."""
    task = Task.objects.select_for_update().select_related(
        "weekly_plan__monthly_plan__employee__user",
    ).get(pk=task.pk)
    if task.weekly_plan.monthly_plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can update this task.")
    require_permission(actor, "tasks.update_own")
    if task.archived_at is not None:
        raise ValidationError("Archived tasks cannot be changed.")
    if task.approved_at is not None:
        raise ValidationError("Approved tasks are locked.")
    if task.submitted_at is not None and task.reviewed_at is None:
        raise ValidationError("A submitted task is locked while it is under review.")
    allowed_fields = {
        "description",
        "completion_day",
        "considerations",
        "link",
        "submission_status",
        "additional_comments",
    }
    if set(changes) - allowed_fields:
        raise ValidationError("Only task content and submission status can be changed.")
    if changes.get("submission_status") == Task.SubmissionStatus.YES:
        raise ValidationError("Use the submit action to submit a task for review.")
    for field in ("description", "considerations", "link", "additional_comments"):
        if field in changes:
            changes[field] = changes[field].strip()
    for key, value in changes.items():
        setattr(task, key, value)
    task.full_clean()
    task.save(update_fields=[*changes.keys(), "updated_at"])
    record_event(
        actor=actor,
        action="planning.task_updated",
        subject=task,
        details={"fields": sorted(changes)},
    )
    return task


@transaction.atomic
def submit_task(*, actor: User, task: Task) -> Task:
    """Submit the current task revision for supervisor review and notify the assignee."""
    task = Task.objects.select_for_update().select_related(
        "weekly_plan__monthly_plan__employee__user",
    ).get(pk=task.pk)
    if task.weekly_plan.monthly_plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can submit this task.")
    require_permission(actor, "tasks.submit")
    if task.archived_at is not None or task.approved_at is not None:
        raise ValidationError("This task cannot be submitted.")
    if task.submitted_at is not None and task.reviewed_at is None:
        raise ValidationError("This task is already waiting for review.")
    if not task.description.strip():
        raise ValidationError("Add a task description before submitting.")
    task.submission_status = Task.SubmissionStatus.YES
    task.submitted_revision = task.revision_number
    task.submitted_at = timezone.now()
    task.reviewed_at = None
    task.save(update_fields=[
        "submission_status",
        "submitted_revision",
        "submitted_at",
        "reviewed_at",
        "updated_at",
    ])
    today = timezone.localdate()
    assignment = SupervisorAssignment.objects.filter(
        employee=task.weekly_plan.monthly_plan.employee,
        valid_from__lte=today,
    ).filter(Q(valid_to__isnull=True) | Q(valid_to__gt=today)).select_related("supervisor").first()
    if assignment:
        create_notification(
            recipient=assignment.supervisor,
            actor=actor,
            task=task,
            event=Notification.Event.REVIEW_REQUESTED,
            message=f"{actor.get_full_name() or actor.username} submitted a task for review.",
        )
    record_event(
        actor=actor,
        action="planning.task_submitted",
        subject=task,
        details={"revision_number": task.submitted_revision},
    )
    return task


@transaction.atomic
def add_progress_entry(*, actor: User, task: Task, message: str) -> ProgressEntry:
    """Append a progress update by the employee who owns the task."""
    if task.weekly_plan.monthly_plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can add progress to this task.")
    require_permission(actor, "tasks.update_own")
    if task.archived_at is not None:
        raise ValidationError("Archived tasks cannot receive progress updates.")
    text = message.strip()
    if not text:
        raise ValidationError("A progress update is required.")
    entry = ProgressEntry.objects.create(task=task, author=actor, message=text)
    record_event(actor=actor, action="planning.progress_added", subject=entry)
    return entry


@transaction.atomic
def carry_forward_task(
    *,
    actor: User,
    source: Task,
    target_weekly_plan: WeeklyPlan,
) -> Task:
    """Create a linked task in a later week for a task marked postponed."""
    source = Task.objects.select_for_update().select_related(
        "weekly_plan__monthly_plan__employee",
        "weekly_plan__calendar_week",
    ).get(pk=source.pk)
    if source.weekly_plan.monthly_plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can carry forward this task.")
    require_permission(actor, "tasks.update_own")
    if source.submission_status != Task.SubmissionStatus.POSTPONED:
        raise ValidationError("Only a postponed task can be carried forward.")
    if source.submitted_at is not None and source.reviewed_at is None:
        raise ValidationError("Wait for the submitted task to be reviewed before carrying it forward.")
    if target_weekly_plan.monthly_plan.employee_id != source.weekly_plan.monthly_plan.employee_id:
        raise ValidationError("A task can only be carried forward within the same employee's plans.")
    if target_weekly_plan.calendar_week.start_date <= source.weekly_plan.calendar_week.start_date:
        raise ValidationError("Choose a later week for the carried-forward task.")
    if source.carried_forward_tasks.exists():
        raise ValidationError("This task has already been carried forward.")
    return create_task(
        actor=actor,
        weekly_plan=target_weekly_plan,
        description=source.description,
        completion_day=source.completion_day,
        considerations=source.considerations,
        link=source.link,
        additional_comments=source.additional_comments,
        carry_forward_from=source,
    )


@transaction.atomic
def archive_task(*, actor: User, task: Task) -> Task:
    """Archive an employee task without deleting work or review history."""
    if task.weekly_plan.monthly_plan.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can archive this task.")
    require_permission(actor, "tasks.update_own")
    if task.approved_at is not None:
        raise ValidationError("Approved tasks cannot be deleted.")
    if task.submitted_at is not None and task.reviewed_at is None:
        raise ValidationError("A submitted task cannot be archived while it is under review.")
    if task.archived_at is None:
        task.archived_at = timezone.now()
        task.save(update_fields=["archived_at", "updated_at"])
        record_event(actor=actor, action="planning.task_archived", subject=task)
    return task


@transaction.atomic
def add_monthly_comment(
    *,
    actor: User,
    plan: MonthlyPlan,
    comment: str,
    review_date: date,
) -> MonthlyComment:
    """Append a supervisor's dated monthly comment to an accessible employee plan."""
    _assert_plan_access(actor, plan)
    if not has_permission(actor, "tasks.review") or not _is_current_supervisor(actor, plan.employee):
        raise PermissionDenied("Only the assigned supervisor can comment on this monthly plan.")
    text = comment.strip()
    if not text:
        raise ValidationError("A monthly review comment is required.")
    comment_record = MonthlyComment.objects.create(
        monthly_plan=plan,
        author=actor,
        comment=text,
        review_date=review_date,
    )
    record_event(actor=actor, action="planning.monthly_comment_added", subject=comment_record)
    return comment_record


def scoped_daily_work_entries(user: User) -> QuerySet[DailyWorkEntry]:
    """Return daily work entries within the caller's own or authorized scope."""
    employees = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        user,
        own_permission="daily_work.view_own",
        team_permissions=("daily_work.view_team",),
        all_permission="daily_work.view_all",
    )
    return DailyWorkEntry.objects.filter(
        employee__in=employees,
        employee__user__is_active=True,
    ).select_related(
        "employee__user",
        "task__weekly_plan__calendar_week",
    ).prefetch_related(
        "submissions__submitted_by",
        "submissions__task",
        "submissions__review_record__reviewer",
    )


def scoped_daily_work_review_queue(user: User) -> QuerySet[DailyWorkSubmission]:
    """Return only pending latest submissions for employees the caller can review."""
    employees = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        user,
        team_permissions=("daily_work.review_team",),
        all_permission="daily_work.review_all",
    )
    return DailyWorkSubmission.objects.filter(
        entry__employee__in=employees,
        entry__employee__user__is_active=True,
        entry__current_submission_number=F("submission_number"),
        review_record__isnull=True,
    ).select_related(
        "entry__employee__user",
        "entry__task",
        "task",
        "submitted_by",
    )


def _validate_daily_work_values(
    *,
    employee: EmployeeProfile,
    work_date: date,
    task: Task | None,
    summary: str,
) -> None:
    if not summary.strip():
        raise ValidationError({"summary": "A short work summary is required."})
    if task is None:
        return
    task = Task.objects.select_related(
        "weekly_plan__calendar_week",
        "weekly_plan__monthly_plan__employee",
    ).get(pk=task.pk)
    if task.weekly_plan.monthly_plan.employee_id != employee.pk:
        raise ValidationError({"task": "Link only to one of your own weekly tasks."})
    calendar_week = task.weekly_plan.calendar_week
    if not calendar_week.start_date <= work_date <= calendar_week.end_date:
        raise ValidationError(
            {"work_date": "The work date must fall within the linked task's week."}
        )


def _latest_daily_work_submission(
    entry: DailyWorkEntry,
    *,
    for_update: bool = False,
) -> DailyWorkSubmission | None:
    submissions = DailyWorkSubmission.objects.filter(
        entry=entry,
        submission_number=entry.current_submission_number,
    ).select_related("task")
    if for_update:
        # PostgreSQL cannot lock the optional task joined above, so lock only this row.
        submissions = submissions.select_for_update(of=("self",))
    return submissions.first()


@transaction.atomic
def create_daily_work_entry(
    *,
    actor: User,
    work_date: date,
    summary: str,
    details: str = "",
    task: Task | None = None,
) -> DailyWorkEntry:
    """Create an editable daily report, optionally linked to a same-week task."""
    require_permission(actor, "daily_work.create_own")
    employee = _employee_profile(actor)
    normalized_summary = summary.strip()
    _validate_daily_work_values(
        employee=employee,
        work_date=work_date,
        task=task,
        summary=normalized_summary,
    )
    entry = DailyWorkEntry.objects.create(
        employee=employee,
        work_date=work_date,
        task=task,
        summary=normalized_summary,
        details=details.strip(),
    )
    record_event(
        actor=actor,
        action="planning.daily_work_entry_created",
        subject=entry,
        details={"work_date": work_date.isoformat(), "task_id": task.pk if task else None},
    )
    return entry


@transaction.atomic
def update_daily_work_entry(
    *,
    actor: User,
    entry: DailyWorkEntry,
    changes: dict[str, Any],
) -> DailyWorkEntry:
    """Edit a draft or change-requested entry without changing old submissions."""
    entry = DailyWorkEntry.objects.select_for_update(of=("self",)).select_related(
        "employee__user",
        "task",
    ).get(pk=entry.pk)
    if entry.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can update their daily work.")
    require_permission(actor, "daily_work.update_own")
    allowed_fields = {"work_date", "task", "summary", "details"}
    if not changes or set(changes) - allowed_fields:
        raise ValidationError("Provide valid daily work fields to update.")

    latest = _latest_daily_work_submission(entry, for_update=True)
    if latest:
        review = getattr(latest, "review_record", None)
        if review is None:
            raise ValidationError("A daily report cannot be changed while it is under review.")
        if review.decision == DailyWorkReviewRecord.Decision.APPROVED:
            raise ValidationError("Approved daily work is locked.")

    values = {
        "work_date": changes.get("work_date", entry.work_date),
        "task": changes.get("task", entry.task),
        "summary": changes.get("summary", entry.summary),
        "details": changes.get("details", entry.details),
    }
    values["summary"] = values["summary"].strip()
    values["details"] = values["details"].strip()
    _validate_daily_work_values(
        employee=entry.employee,
        work_date=values["work_date"],
        task=values["task"],
        summary=values["summary"],
    )
    changed_fields = []
    for field, value in values.items():
        if getattr(entry, field) != value:
            setattr(entry, field, value)
            changed_fields.append(field)
    if changed_fields:
        entry.save(update_fields=[*changed_fields, "updated_at"])
        record_event(
            actor=actor,
            action="planning.daily_work_entry_updated",
            subject=entry,
            details={"changed_fields": sorted(changed_fields)},
        )
    return entry


def _daily_work_reviewers(employee: EmployeeProfile, today: date) -> list[User]:
    assignment = SupervisorAssignment.objects.filter(
        employee=employee,
        supervisor__is_active=True,
        valid_from__lte=today,
    ).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gt=today)
    ).select_related("supervisor").first()
    if (
        assignment
        and has_permission(assignment.supervisor, "daily_work.review_team")
    ):
        return [assignment.supervisor]
    return [
        user
        for user in User.objects.filter(is_active=True).prefetch_related(
            "groups",
            "user_permissions",
        )
        if has_permission(user, "daily_work.review_all")
    ]


@transaction.atomic
def submit_daily_work_entry(
    *,
    actor: User,
    entry: DailyWorkEntry,
) -> DailyWorkSubmission:
    """Snapshot and submit a daily report, preserving each prior submission."""
    entry = DailyWorkEntry.objects.select_for_update(of=("self",)).select_related(
        "employee__user",
        "task__weekly_plan__calendar_week",
    ).get(pk=entry.pk)
    if entry.employee.user_id != actor.pk:
        raise PermissionDenied("Only the employee can submit their daily work.")
    require_permission(actor, "daily_work.submit_own")
    _validate_daily_work_values(
        employee=entry.employee,
        work_date=entry.work_date,
        task=entry.task,
        summary=entry.summary,
    )
    latest = _latest_daily_work_submission(entry, for_update=True)
    if latest:
        review = getattr(latest, "review_record", None)
        if review is None:
            raise ValidationError("This daily report is already waiting for review.")
        if review.decision == DailyWorkReviewRecord.Decision.APPROVED:
            raise ValidationError("Approved daily work cannot be submitted again.")

    submission = DailyWorkSubmission.objects.create(
        entry=entry,
        submission_number=entry.current_submission_number + 1,
        submitted_by=actor,
        work_date=entry.work_date,
        task=entry.task,
        summary=entry.summary,
        details=entry.details,
    )
    entry.current_submission_number = submission.submission_number
    entry.save(update_fields=["current_submission_number", "updated_at"])
    record_event(
        actor=actor,
        action="planning.daily_work_submitted",
        subject=submission,
        details={
            "submission_number": submission.submission_number,
            "work_date": submission.work_date.isoformat(),
            "task_id": submission.task_id,
        },
    )
    for reviewer in _daily_work_reviewers(entry.employee, timezone.localdate()):
        create_notification(
            recipient=reviewer,
            actor=actor,
            event=Notification.Event.DAILY_WORK_SUBMITTED,
            email_category=Notification.EmailCategory.DAILY_WORK_UPDATES,
            message="A daily work report is waiting for your review.",
            target_url="/daily-work/review-queue",
        )
    return submission


@transaction.atomic
def review_daily_work_submission(
    *,
    actor: User,
    submission: DailyWorkSubmission,
    decision: str,
    comment: str = "",
) -> DailyWorkReviewRecord:
    """Append a review for the latest pending daily-work submission."""
    if not (
        has_permission(actor, "daily_work.review_all")
        or has_permission(actor, "daily_work.review_team")
    ):
        raise PermissionDenied("You do not have permission to review daily work.")
    submission = DailyWorkSubmission.objects.select_for_update().select_related(
        "entry__employee__user",
    ).get(pk=submission.pk)
    employees = scope_employee_profiles(
        EmployeeProfile.objects.filter(pk=submission.entry.employee_id),
        actor,
        team_permissions=("daily_work.review_team",),
        all_permission="daily_work.review_all",
    )
    if not employees.exists():
        raise PermissionDenied("This employee is outside your current authorization scope.")
    if submission.entry.current_submission_number != submission.submission_number:
        raise ValidationError("Only the latest daily-work submission can be reviewed.")
    if hasattr(submission, "review_record"):
        raise ValidationError("This daily-work submission has already been reviewed.")
    if decision not in DailyWorkReviewRecord.Decision.values:
        raise ValidationError("Choose approve or request changes.")

    normalized_comment = comment.strip()
    if (
        decision == DailyWorkReviewRecord.Decision.NEEDS_CHANGES
        and not normalized_comment
    ):
        raise ValidationError({"comment": "Add feedback when requesting changes."})
    review = DailyWorkReviewRecord.objects.create(
        submission=submission,
        reviewer=actor,
        decision=decision,
        comment=normalized_comment,
    )
    record_event(
        actor=actor,
        action="planning.daily_work_reviewed",
        subject=review,
        details={
            "submission_id": submission.pk,
            "decision": decision,
            "employee_id": submission.entry.employee_id,
        },
    )
    create_notification(
        recipient=submission.entry.employee.user,
        actor=actor,
        event=Notification.Event.DAILY_WORK_REVIEWED,
        email_category=Notification.EmailCategory.DAILY_WORK_UPDATES,
        message=(
            "Your daily work report was approved."
            if decision == DailyWorkReviewRecord.Decision.APPROVED
            else "Your daily work report needs changes. See the review feedback."
        ),
        target_url="/daily-work",
    )
    return review
