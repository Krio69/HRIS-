from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import EmployeeOverview, EmployeeProfile, PersonalDetails, User
from accounts.profile_fields import (
    ALL_NAMES,
    DETAIL_COLUMNS,
    ENTRY_SECTIONS,
    FIELDS,
    SECTIONS,
    SENSITIVE_FIELDS,
    USER_COLUMNS,
    clean_values,
    completion,
)
from accounts.role_services import has_permission, require_permission
from audit.models import AuditEvent
from audit.services import record_event
from notifications.models import Notification
from notifications.services import create_notification

Status = PersonalDetails.Status
MY_DETAILS_URL = "/my-details"
EMPLOYEE_PROFILES_URL = "/employee-profiles"
EMPLOYMENT_FIELDS = (
    "employee_id", "department", "designation", "started_on", "employee_type", "employment_status",
)
HISTORY_LABELS = {
    "account.personal_details_saved": "Profile information saved",
    "profile.submitted": "Submitted for review",
    "profile.approved": "Approved",
    "profile.changes_requested": "Corrections requested",
    "profile.employment_updated": "Employment information updated",
}


class ProfileStateError(ValidationError):
    """The requested action does not fit the profile's current review status."""


def _related(user: User, name: str):
    return getattr(user, name, None)


def profile_status(user: User) -> str:
    details = _related(user, "personal_details")
    return details.status if details else Status.NOT_STARTED


def profile_values(user: User) -> dict:
    """Return every form value, blank where nothing has been saved."""
    details = _related(user, "personal_details")
    overview = _related(user, "employee_overview")
    stored = {**(details.data if details else {}), **(overview.data if overview else {})}
    values = {name: stored.get(name, "") for name in FIELDS}
    values.update({name: stored.get(name, []) for name in ENTRY_SECTIONS})
    values.update({name: getattr(user, name) for name in USER_COLUMNS})
    if details:
        values.update({name: getattr(details, name) for name in DETAIL_COLUMNS})
    return values


def _entry(record) -> dict | None:
    return {"id": record.pk, "name": record.name} if record else None


def employment_values(user: User) -> dict:
    profile = _related(user, "employee_profile")
    return {
        "has_record": profile is not None,
        "employee_id": (profile.employee_id or "") if profile else "",
        "department": _entry(profile.department) if profile else None,
        "designation": _entry(profile.designation) if profile else None,
        "started_on": profile.started_on.isoformat() if profile and profile.started_on else "",
        "employee_type": (profile.employee_type or "") if profile else "",
        "employee_type_label": profile.get_employee_type_display() or "" if profile else "",
        "employment_status": profile.employment_status if profile else "",
        "employment_status_label": profile.get_employment_status_display() if profile else "",
    }


def profile_payload(user: User, *, include_sensitive: bool) -> dict:
    """Describe one profile. Sensitive values are left out entirely when not permitted."""
    details = _related(user, "personal_details")
    values = profile_values(user)
    progress = completion(values)
    if not include_sensitive:
        values = {name: value for name, value in values.items() if name not in SENSITIVE_FIELDS}
    status = profile_status(user)
    return {
        "saved": status != Status.NOT_STARTED,
        "status": status,
        "status_label": Status(status).label,
        "hr_note": details.hr_note if details else "",
        "submitted_at": details.submitted_at if details else None,
        "reviewed_at": details.reviewed_at if details else None,
        "organization_email": user.email,
        "completion": progress,
        "sections": [
            section for section in SECTIONS if include_sensitive or not section["sensitive"]
        ],
        "sensitive_hidden": not include_sensitive,
        "values": values,
        "employment": employment_values(user),
    }


def _load_locked(user_id: int) -> User:
    """Lock the account row, which serializes every change to one profile."""
    User.objects.select_for_update().get(pk=user_id)
    return profile_queryset().get(pk=user_id)


def profile_queryset() -> QuerySet[User]:
    return User.objects.filter(deleted_at__isnull=True).select_related(
        "personal_details",
        "employee_overview",
        "employee_profile__department",
        "employee_profile__designation",
    )


@transaction.atomic
def save_personal_details(*, actor: User, values: dict) -> User:
    """Save the actor's own, possibly incomplete, details.

    The organization email and employment information are never changed here. Any change
    to a submitted or approved profile returns it to draft, so approval always refers to
    exactly what HR reviewed.
    """
    user = _load_locked(actor.pk)
    current = profile_values(user)
    cleaned = clean_values(values, current)
    changed = [name for name in ALL_NAMES if name in cleaned and cleaned[name] != current[name]]

    details = _related(user, "personal_details") or PersonalDetails(user=user)
    first_save = details.status == Status.NOT_STARTED
    if not changed and not first_save:
        return user

    user_fields = [name for name in changed if name in USER_COLUMNS]
    for name in user_fields:
        setattr(user, name, cleaned[name])
    if user_fields:
        user.save(update_fields=user_fields)

    for name in changed:
        if name in DETAIL_COLUMNS:
            setattr(details, name, cleaned[name])
        elif name not in USER_COLUMNS and name not in SENSITIVE_FIELDS:
            details.data = {**details.data, name: cleaned[name]}
    # A correction request stays visible until the employee submits again.
    if details.status != Status.CHANGES_REQUESTED:
        details.status = Status.DRAFT
    details.save()

    sensitive = {name: cleaned[name] for name in changed if name in SENSITIVE_FIELDS}
    if sensitive:
        overview = _related(user, "employee_overview") or EmployeeOverview(user=user)
        overview.data = {**overview.data, **sensitive}
        overview.save()

    # Field names only: audit readers must not see private contact or bank data.
    record_event(
        actor=actor,
        action="account.personal_details_saved",
        subject=user,
        details={"changed_fields": sorted(changed)},
    )
    return profile_queryset().get(pk=user.pk)


def _display_name(user: User) -> str:
    # The notification message column holds 250 characters.
    return (user.get_full_name() or user.username)[:100]


@transaction.atomic
def submit_profile(*, actor: User) -> User:
    """Send the actor's own completed profile to HR."""
    user = _load_locked(actor.pk)
    if profile_status(user) not in (Status.DRAFT, Status.CHANGES_REQUESTED):
        raise ProfileStateError("Only a saved draft can be submitted for review.")
    missing = completion(profile_values(user))["missing"]
    if missing:
        raise ProfileStateError(
            f"Complete the {len(missing)} missing required field(s) before submitting for review."
        )
    details = user.personal_details
    details.status = Status.SUBMITTED
    details.submitted_at = timezone.now()
    details.reviewed_at = None
    details.reviewed_by = None
    details.save()
    record_event(actor=actor, action="profile.submitted", subject=user)

    candidates = User.objects.filter(is_active=True).exclude(pk=user.pk)
    for recipient in candidates.prefetch_related("groups", "user_permissions"):
        if has_permission(recipient, "profiles.review"):
            create_notification(
                recipient=recipient,
                actor=user,
                event=Notification.Event.PROFILE_SUBMITTED,
                message=f"{_display_name(user)} submitted their profile for review.",
                target_url=EMPLOYEE_PROFILES_URL,
                send_email=False,
            )
    return user


def _require_other_person(actor: User, target_id: int) -> None:
    if actor.pk == target_id and not actor.is_superuser:
        raise PermissionDenied("Another authorized HR user must do this for your own profile.")


@transaction.atomic
def review_profile(*, actor: User, target_id: int, approve: bool, note: str, submitted_at) -> User:
    """Approve the exact submission the reviewer saw, or ask for corrections."""
    require_permission(actor, "profiles.review")
    _require_other_person(actor, target_id)
    user = _load_locked(target_id)
    details = _related(user, "personal_details")
    if not details or details.status != Status.SUBMITTED:
        raise ProfileStateError("This profile is not waiting for review.")
    if details.submitted_at != submitted_at:
        raise ProfileStateError("This profile was submitted again. Reload it before reviewing.")
    if not approve and not note:
        raise ProfileStateError("Describe the corrections the employee needs to make.")

    details.status = Status.APPROVED if approve else Status.CHANGES_REQUESTED
    details.hr_note = "" if approve else note
    details.reviewed_at = timezone.now()
    details.reviewed_by = actor
    details.save()
    record_event(
        actor=actor,
        action="profile.approved" if approve else "profile.changes_requested",
        subject=user,
    )
    create_notification(
        recipient=user,
        actor=actor,
        event=Notification.Event.PROFILE_REVIEWED,
        message=(
            "Your profile has been approved."
            if approve
            else "HR requested corrections to your profile. Open My Details to see the message."
        ),
        target_url=MY_DETAILS_URL,
        send_email=False,
    )
    return user


@transaction.atomic
def update_employment(*, actor: User, target_id: int, changes: dict) -> User:
    """Change HR-controlled employment information and audit the old and new values."""
    require_permission(actor, "profiles.manage_employment")
    _require_other_person(actor, target_id)
    user = _load_locked(target_id)
    profile = _related(user, "employee_profile")
    if profile is None:
        raise ProfileStateError("This account has no employee record.")
    if changes.get("employee_id"):
        taken = EmployeeProfile.objects.filter(employee_id__iexact=changes["employee_id"])
        if taken.exclude(pk=profile.pk).exists():
            raise ValidationError({"employee_id": "Another employee already has this ID."})

    def text(value):
        return str(value) if value else ""

    audited = {}
    for name in EMPLOYMENT_FIELDS:
        if name in changes and getattr(profile, name) != changes[name]:
            audited[name] = {"from": text(getattr(profile, name)), "to": text(changes[name])}
            setattr(profile, name, changes[name])
    if audited:
        profile.save(update_fields=list(audited))
        record_event(
            actor=actor,
            action="profile.employment_updated",
            subject=user,
            details={"changed_fields": sorted(audited), "changes": audited},
        )
    return user


def search_profiles(*, search: str = "", status: str = "") -> QuerySet[User]:
    """Find current accounts by name, email, employee ID, department or designation."""
    users = profile_queryset().order_by("first_name", "last_name", "pk")
    for word in search.split():
        users = users.filter(
            Q(first_name__icontains=word)
            | Q(last_name__icontains=word)
            | Q(email__icontains=word)
            | Q(employee_profile__employee_id__icontains=word)
            | Q(employee_profile__department__name__icontains=word)
            | Q(employee_profile__designation__name__icontains=word)
        )
    if status == Status.NOT_STARTED:
        users = users.filter(Q(personal_details__isnull=True) | Q(personal_details__status=status))
    elif status:
        users = users.filter(personal_details__status=status)
    return users


def _history_label(name: str) -> str:
    if name in FIELDS:
        field = FIELDS[name]
        return f"{field['group']}: {field['label']}" if field["group"] else field["label"]
    if name in ENTRY_SECTIONS:
        return ENTRY_SECTIONS[name]["title"]
    if name == "started_on":
        return "Joining date"
    return name.replace("_", " ").capitalize().replace(" id", " ID")


def profile_history(user: User) -> list[dict]:
    """Return who changed which fields and when, without the private values."""
    events = (
        AuditEvent.objects.filter(
            object_type=User._meta.label, object_id=str(user.pk), action__in=HISTORY_LABELS
        )
        .select_related("actor")
        .order_by("-created_at", "-pk")[:200]
    )
    return [
        {
            "id": event.pk,
            "created_at": event.created_at,
            "actor": _display_name(event.actor) if event.actor else "System",
            "action": HISTORY_LABELS[event.action],
            "changed_fields": [_history_label(name) for name in event.details.get("changed_fields", [])],
        }
        for event in events
    ]
