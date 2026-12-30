from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from accounts.role_services import has_permission
from audit.services import record_event
from notifications.models import Notification
from notifications.services import create_notification
from organisation.models import SupervisorAssignment
from planning.models import Task, TaskRevision
from review.models import ReviewRecord


@transaction.atomic
def review_task(
    *,
    actor: User,
    task: Task,
    decision: str,
    comment: str = "",
) -> ReviewRecord:
    """Record an assigned supervisor's append-only decision on a submitted revision."""
    task = Task.objects.select_for_update().select_related(
        "weekly_plan__monthly_plan__employee__user",
    ).get(pk=task.pk)
    if not has_permission(actor, "tasks.review"):
        raise PermissionDenied("Task review permission is required.")
    today = timezone.localdate()
    is_assigned = SupervisorAssignment.objects.filter(
        employee=task.weekly_plan.monthly_plan.employee,
        supervisor=actor,
        valid_from__lte=today,
    ).filter(Q(valid_to__isnull=True) | Q(valid_to__gt=today)).exists()
    if not is_assigned:
        raise PermissionDenied("You can review only currently assigned employees.")
    if task.archived_at is not None or task.approved_at is not None:
        raise ValidationError("This task is not available for review.")
    if task.submission_status != Task.SubmissionStatus.YES or task.submitted_at is None:
        raise ValidationError("The employee must submit the task before review.")
    if task.reviewed_at is not None:
        raise ValidationError("This submitted revision has already been reviewed.")
    if decision not in ReviewRecord.Decision.values:
        raise ValidationError("Choose a valid review decision.")
    clean_comment = comment.strip()
    if decision == ReviewRecord.Decision.REDO and not clean_comment:
        raise ValidationError("Add a comment explaining the requested re-do.")

    revision_number = task.submitted_revision or task.revision_number
    record = ReviewRecord.objects.create(
        task=task,
        revision_number=revision_number,
        reviewer=actor,
        decision=decision,
        comment=clean_comment,
    )
    task.reviewed_at = timezone.now()
    update_fields = ["reviewed_at", "updated_at"]
    if decision == ReviewRecord.Decision.APPROVED:
        task.approved_at = task.reviewed_at
        update_fields.append("approved_at")
    else:
        TaskRevision.objects.create(
            task=task,
            revision_number=revision_number,
            description=task.description,
            completion_day=task.completion_day,
            considerations=task.considerations,
            link=task.link,
            reason=clean_comment,
            created_by=actor,
        )
        task.revision_number = revision_number + 1
        update_fields.append("revision_number")
        task.submission_status = Task.SubmissionStatus.NO
        task.submitted_at = None
        update_fields.extend(["submission_status", "submitted_at"])
    task.save(update_fields=update_fields)
    create_notification(
        recipient=task.weekly_plan.monthly_plan.employee.user,
        actor=actor,
        task=task,
        event=Notification.Event.REVIEW_DONE,
        message=f"Your task was reviewed: {record.get_decision_display()}.",
    )
    record_event(
        actor=actor,
        action="review.task_decided",
        subject=record,
        details={
            "task_id": task.pk,
            "decision": decision,
            "revision_number": revision_number,
        },
    )
    return record
