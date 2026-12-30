from typing import Any

from django.db.models import Model

from accounts.models import User
from audit.models import AuditEvent


def record_event(
    *,
    actor: User | None,
    action: str,
    subject: Model,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an audit event describing a change to a domain object."""
    return AuditEvent.objects.create(
        actor=actor,
        action=action,
        object_type=subject._meta.label,
        object_id=str(subject.pk),
        details=details or {},
    )
