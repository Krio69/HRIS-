from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission, require_permission
from accounts.scopes import scope_employee_profiles
from attendance.services import (
    reconcile_approved_leave,
    restore_cancelled_approved_leave,
)
from audit.services import record_event
from leave.models import LeaveApplication, LeaveDecision, LeaveType
from notifications.models import Notification
from notifications.services import create_notification
from organisation.models import SupervisorAssignment


def scoped_leave_applications(
    actor: User,
    *,
    as_of: date | None = None,
) -> QuerySet[LeaveApplication]:
    """Return leave requests visible through own, assigned-team, or HR scope."""
    employees = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        actor,
        own_permission="leave.view_own",
        team_permissions=("leave.view_team",),
        all_permission="leave.view_all",
        as_of=as_of,
    )
    return LeaveApplication.objects.filter(employee__in=employees).select_related(
        "employee__user",
        "leave_type",
        "decided_by",
    ).prefetch_related("decisions__reviewer")


def _employee_profile(actor: User) -> EmployeeProfile:
    try:
        return EmployeeProfile.objects.select_for_update().get(user=actor)
    except EmployeeProfile.DoesNotExist as error:
        raise ValidationError("An employee profile is required to request leave.") from error


def _review_recipients(employee: EmployeeProfile, today: date) -> list[User]:
    assignment = (
        SupervisorAssignment.objects.filter(
            employee=employee,
            valid_from__lte=today,
        )
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=today))
        .select_related("supervisor")
        .first()
    )
    if (
        assignment
        and assignment.supervisor.is_active
        and has_permission(assignment.supervisor, "leave.review_team")
    ):
        return [assignment.supervisor]

    return [
        user
        for user in User.objects.filter(is_active=True).prefetch_related(
            "groups",
            "user_permissions",
        )
        if has_permission(user, "leave.review_all")
    ]


@transaction.atomic
def submit_leave_request(
    *,
    actor: User,
    leave_type: LeaveType,
    start_date: date,
    end_date: date,
    reason: str,
) -> LeaveApplication:
    """Create an employee leave request after checking active dates and overlaps."""
    require_permission(actor, "leave.apply")
    employee = _employee_profile(actor)
    if not leave_type.is_active:
        raise ValidationError("This leave type is no longer available.")
    if end_date < start_date:
        raise ValidationError({"end_date": "End date cannot be before start date."})
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise ValidationError({"reason": "A reason is required."})
    if len(normalized_reason) > 2000:
        raise ValidationError({"reason": "Reason must be 2000 characters or fewer."})

    has_overlap = LeaveApplication.objects.filter(
        employee=employee,
        status__in=(LeaveApplication.Status.PENDING, LeaveApplication.Status.APPROVED),
        start_date__lte=end_date,
        end_date__gte=start_date,
    ).exists()
    if has_overlap:
        raise ValidationError("This request overlaps a pending or approved leave request.")

    application = LeaveApplication.objects.create(
        employee=employee,
        leave_type=leave_type,
        start_date=start_date,
        end_date=end_date,
        reason=normalized_reason,
    )
    record_event(
        actor=actor,
        action="leave.request_submitted",
        subject=application,
        details={
            "leave_type_id": leave_type.pk,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
    )
    for recipient in _review_recipients(employee, timezone.localdate()):
        create_notification(
            recipient=recipient,
            actor=actor,
            event=Notification.Event.LEAVE_SUBMITTED,
            email_category=Notification.EmailCategory.LEAVE_UPDATES,
            message="A leave request is waiting for your review.",
            target_url="/leave",
        )
    return application


@transaction.atomic
def cancel_leave_request(
    *,
    actor: User,
    application: LeaveApplication,
    reason: str = "",
) -> LeaveApplication:
    """Cancel the caller's leave request and refresh attendance if it was approved."""
    require_permission(actor, "leave.cancel_own")
    application = LeaveApplication.objects.select_for_update().select_related(
        "employee__user",
        "leave_type",
    ).get(pk=application.pk)
    if application.employee.user_id != actor.pk:
        raise PermissionDenied("You can only cancel your own leave request.")
    if application.status not in (
        LeaveApplication.Status.PENDING,
        LeaveApplication.Status.APPROVED,
    ):
        raise ValidationError("Only a pending or approved leave request can be cancelled.")

    was_approved = application.status == LeaveApplication.Status.APPROVED
    normalized_reason = reason.strip() or "Cancelled by employee."
    if len(normalized_reason) > 500:
        raise ValidationError({"reason": "Reason must be 500 characters or fewer."})
    application.status = LeaveApplication.Status.CANCELLED
    application.cancelled_at = timezone.now()
    application.save(update_fields=["status", "cancelled_at"])
    if was_approved:
        restore_cancelled_approved_leave(
            employee=application.employee,
            leave_application=application,
            actor=actor,
        )
    record_event(
        actor=actor,
        action="leave.request_cancelled",
        subject=application,
        details={
            "leave_type_id": application.leave_type_id,
            "was_approved": was_approved,
            "reason": normalized_reason,
        },
    )
    for recipient in _review_recipients(application.employee, timezone.localdate()):
        create_notification(
            recipient=recipient,
            actor=actor,
            event=Notification.Event.LEAVE_CANCELLED,
            email_category=Notification.EmailCategory.LEAVE_UPDATES,
            message="An employee cancelled a leave request.",
            target_url="/leave",
        )
    return application


@transaction.atomic
def decide_leave_request(
    *,
    actor: User,
    application: LeaveApplication,
    decision: str,
    reason: str = "",
) -> LeaveApplication:
    """Approve or reject an in-scope request, requiring a reason for rejection."""
    if decision not in (
        LeaveDecision.Decision.APPROVED,
        LeaveDecision.Decision.REJECTED,
    ):
        raise ValidationError("Choose approve or reject.")
    if not (
        has_permission(actor, "leave.review_all")
        or has_permission(actor, "leave.review_team")
    ):
        raise PermissionDenied("You do not have permission to review leave requests.")

    application = LeaveApplication.objects.select_for_update().select_related(
        "employee__user",
        "leave_type",
    ).get(pk=application.pk)
    visible_ids = scope_employee_profiles(
        EmployeeProfile.objects.filter(pk=application.employee_id),
        actor,
        team_permissions=("leave.review_team",),
        all_permission="leave.review_all",
    )
    if not visible_ids.exists():
        raise PermissionDenied("This employee is outside your current authorization scope.")
    if application.status != LeaveApplication.Status.PENDING:
        raise ValidationError("Only pending leave requests can be reviewed.")

    normalized_reason = reason.strip()
    if decision == LeaveDecision.Decision.REJECTED and not normalized_reason:
        raise ValidationError({"reason": "A reason is required when rejecting leave."})
    if len(normalized_reason) > 2000:
        raise ValidationError({"reason": "Reason must be 2000 characters or fewer."})

    application.status = decision
    application.decision_reason = normalized_reason
    application.decided_by = actor
    application.decided_at = timezone.now()
    application.save(
        update_fields=(
            "status",
            "decision_reason",
            "decided_by",
            "decided_at",
        )
    )
    LeaveDecision.objects.create(
        application=application,
        reviewer=actor,
        decision=decision,
        reason=normalized_reason,
    )
    if decision == LeaveDecision.Decision.APPROVED:
        reconcile_approved_leave(
            employee=application.employee,
            leave_application=application,
            actor=actor,
        )
    record_event(
        actor=actor,
        action=f"leave.request_{decision}",
        subject=application,
        details={
            "employee_id": application.employee_id,
            "leave_type_id": application.leave_type_id,
        },
    )
    status_text = "approved" if decision == LeaveDecision.Decision.APPROVED else "rejected"
    create_notification(
        recipient=application.employee.user,
        actor=actor,
        event=Notification.Event.LEAVE_DECIDED,
        email_category=Notification.EmailCategory.LEAVE_UPDATES,
        message=f"Your {application.leave_type.name} leave request was {status_text}.",
        target_url="/leave",
    )
    return application
