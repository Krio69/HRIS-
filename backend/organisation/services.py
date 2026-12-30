from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission, require_permission
from audit.services import record_event
from organisation.models import Department, Designation, SupervisorAssignment


@transaction.atomic
def add_directory_entry(
    *,
    actor: User,
    model: type[Department] | type[Designation],
    permission: str,
    name: str,
) -> Department | Designation:
    """Add a department or designation to the lists used when creating accounts."""
    require_permission(actor, permission)
    label = model._meta.verbose_name
    existing = model.objects.filter(name__iexact=name).first()
    if existing:
        suffix = "" if existing.is_active else " but is inactive"
        raise ValidationError(f'The {label} "{existing.name}" already exists{suffix}.')
    entry = model.objects.create(name=name)
    record_event(actor=actor, action=f"{label}.created", subject=entry, details={"name": name})
    return entry


@transaction.atomic
def assign_supervisor(
    *,
    actor: User,
    employee: EmployeeProfile,
    supervisor: User,
    valid_from: date,
) -> SupervisorAssignment:
    """Close the current assignment and create the next effective assignment."""
    require_permission(actor, "organisation.assign_supervisor")
    if not employee.user.is_active:
        raise ValidationError("Cannot assign a supervisor to an inactive employee.")
    if not supervisor.is_active or not has_permission(supervisor, "organisation.supervise"):
        raise ValidationError("The selected user is not an active supervisor.")

    current = SupervisorAssignment.objects.filter(employee=employee, valid_to__isnull=True).first()
    if current:
        if valid_from <= current.valid_from:
            raise ValidationError("The new assignment must start after the current assignment starts.")
        current.valid_to = valid_from
        current.save(update_fields=["valid_to"])
        record_event(
            actor=actor,
            action="supervisor_assignment.ended",
            subject=current,
            details={"valid_to": valid_from.isoformat()},
        )
    elif SupervisorAssignment.objects.filter(employee=employee).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gt=valid_from)
    ).exists():
        raise ValidationError("The new assignment overlaps an existing assignment.")

    assignment = SupervisorAssignment.objects.create(
        employee=employee,
        supervisor=supervisor,
        valid_from=valid_from,
    )
    record_event(
        actor=actor,
        action="supervisor_assignment.created",
        subject=assignment,
        details={"employee_id": employee.pk, "supervisor_id": supervisor.pk},
    )
    return assignment
