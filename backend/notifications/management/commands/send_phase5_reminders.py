from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from accounts.models import EmployeeProfile
from calendar_app.models import CalendarDay, CalendarMonth
from notifications.models import Notification
from notifications.services import create_notification
from organisation.models import SupervisorAssignment
from planning.models import Task

User = get_user_model()


def _previous_month(current_month: CalendarMonth) -> CalendarMonth | None:
    if current_month.month_number == 1:
        bs_year = current_month.bs_year - 1
        month_number = 12
    else:
        bs_year = current_month.bs_year
        month_number = current_month.month_number - 1
    return CalendarMonth.objects.filter(
        bs_year=bs_year,
        month_number=month_number,
    ).first()


def _current_supervisor(employee: EmployeeProfile, today: date):
    return (
        SupervisorAssignment.objects.filter(
            employee=employee,
            valid_from__lte=today,
        )
        .filter(
            Q(valid_to__isnull=True) | Q(valid_to__gt=today)
        )
        .select_related("supervisor")
        .first()
    )
def _send_task_review_reminders(today: date) -> int:
    notifications_created = 0
    pending_tasks = Task.objects.filter(
        submitted_at__isnull=False,
        reviewed_at__isnull=True,
        approved_at__isnull=True,
        archived_at__isnull=True,
    ).select_related(
        "weekly_plan__monthly_plan__employee__user",
        "weekly_plan__calendar_week",
    )
    for task in pending_tasks:
        submitted_date = timezone.localtime(task.submitted_at).date()
        age_days = (today - submitted_date).days
        if age_days < settings.TASK_REVIEW_REMINDER_DAYS:
            continue
        employee = task.weekly_plan.monthly_plan.employee
        assignment = _current_supervisor(employee, today)
        if not assignment or not assignment.supervisor.is_active:
            continue

        reminder_key = (
            f"task-review-reminder:{task.pk}:{task.submitted_at.isoformat()}"
        )
        reminder_exists = Notification.objects.filter(
            dedupe_key=reminder_key
        ).exists()
        create_notification(
            recipient=assignment.supervisor,
            actor=None,
            task=task,
            event=Notification.Event.REVIEW_REMINDER,
            message=(
                f"Task {task.pk} has been waiting for review for "
                f"{age_days} days."
            ),
            target_url="/team-work",
            dedupe_key=reminder_key,
        )
        if not reminder_exists:
            notifications_created += 1

        if age_days >= settings.TASK_REVIEW_ESCALATION_DAYS:
            hr_recipients = [
                user
                for user in User.objects.filter(is_active=True).prefetch_related(
                    "groups",
                    "user_permissions",
                )
                if user.has_perm("accounts.attendance_manage")
            ]
            for hr_user in hr_recipients:
                escalation_key = (
                    f"task-review-escalation:{task.pk}:"
                    f"{task.submitted_at.isoformat()}:{hr_user.pk}"
                )
                escalation_exists = Notification.objects.filter(
                    dedupe_key=escalation_key
                ).exists()
                create_notification(
                    recipient=hr_user,
                    actor=None,
                    task=task,
                    event=Notification.Event.REVIEW_ESCALATION,
                    message=(
                        f"Task {task.pk} has been waiting for supervisor review "
                        f"for {age_days} days."
                    ),
                    target_url="/team-work",
                    dedupe_key=escalation_key,
                )
                if not escalation_exists:
                    notifications_created += 1
    return notifications_created


def _send_attendance_reminders(today: date) -> int:
    calendar_day = CalendarDay.objects.filter(ad_date=today).select_related(
        "bs_month"
    ).first()
    if (
        not calendar_day
        or calendar_day.bs_day != settings.ATTENDANCE_REMINDER_BS_DAY
    ):
        return 0
    month = _previous_month(calendar_day.bs_month)
    if month is None:
        return 0

    hr_recipients = [
        user
        for user in User.objects.filter(is_active=True).prefetch_related(
            "groups",
            "user_permissions",
        )
        if user.has_perm("accounts.attendance_manage")
    ]
    employees_without_attendance = EmployeeProfile.objects.filter(
        user__is_active=True,
    ).exclude(
        attendance_records__calendar_month=month,
    ).select_related("user")
    notifications_created = 0
    for employee in employees_without_attendance:
        employee_name = employee.user.get_full_name() or employee.user.username
        for hr_user in hr_recipients:
            dedupe_key = (
                f"attendance-reminder:{month.pk}:{employee.pk}:{hr_user.pk}"
            )
            reminder_exists = Notification.objects.filter(
                dedupe_key=dedupe_key
            ).exists()
            create_notification(
                recipient=hr_user,
                actor=None,
                event=Notification.Event.ATTENDANCE_REMINDER,
                email_category=Notification.EmailCategory.ATTENDANCE_REMINDERS,
                message=(
                    f"Attendance has not been recorded for {employee_name} "
                    f"for {month.name} {month.bs_year}."
                ),
                target_url="/attendance",
                dedupe_key=dedupe_key,
            )
            if not reminder_exists:
                notifications_created += 1
    return notifications_created


class Command(BaseCommand):
    help = "Send idempotent task-review and attendance reminders."

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            help="Use this AD date (YYYY-MM-DD) instead of today's local date.",
        )

    def handle(self, *args, **options):
        requested_date = options["date"]
        if requested_date:
            try:
                today = date.fromisoformat(requested_date)
            except ValueError as error:
                raise CommandError("--date must use YYYY-MM-DD.") from error
        else:
            today = timezone.localdate()

        task_count = _send_task_review_reminders(today)
        attendance_count = _send_attendance_reminders(today)
        self.stdout.write(
            self.style.SUCCESS(
                f"Reminder run complete: {task_count} task notices, "
                f"{attendance_count} attendance notices."
            )
        )
