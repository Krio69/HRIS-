from datetime import date, datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import User
from accounts.role_services import has_permission, require_permission
from audit.services import record_event
from notifications.models import Notification
from notifications.services import create_notification
from presence.models import PresenceSession

ONLINE_USERS_URL = "/online-users"
ALREADY_ONLINE = "You are already online. Check out before checking in again."
NOT_ONLINE = "You have no active check-in to check out from."


class PresenceStateError(ValidationError):
    """The requested action does not fit the user's current presence state."""


def format_duration(duration: timedelta) -> str:
    """Return a duration as hours, minutes and seconds."""
    total_seconds = int(duration.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}h {minutes:02}m {seconds:02}s"


def _format_moment(moment: datetime) -> str:
    return timezone.localtime(moment).strftime("%d %b %Y at %I:%M:%S %p")


def _display_name(user: User) -> str:
    # The notification message column holds 250 characters.
    return (user.get_full_name() or user.username)[:100]


def _notify_hr(session: PresenceSession, *, event: str, message: str) -> None:
    """Send one in-app notice per authorized HR user for this session event."""
    candidates = User.objects.filter(is_active=True).exclude(pk=session.user_id)
    for recipient in candidates.prefetch_related("groups", "user_permissions"):
        if has_permission(recipient, "presence.view_all"):
            create_notification(
                recipient=recipient,
                actor=session.user,
                event=event,
                message=message,
                target_url=ONLINE_USERS_URL,
                dedupe_key=f"{event}:{session.pk}:{recipient.pk}",
                send_email=False,
            )


def active_session(user: User) -> PresenceSession | None:
    """Return the user's open session, if they are online."""
    return PresenceSession.objects.filter(user=user, checked_out_at__isnull=True).first()


@transaction.atomic
def check_in(*, actor: User) -> PresenceSession:
    """Open the actor's presence session. Official attendance is not changed."""
    require_permission(actor, "presence.record_own")
    User.objects.select_for_update().get(pk=actor.pk)
    if active_session(actor):
        raise PresenceStateError(ALREADY_ONLINE)
    try:
        with transaction.atomic():
            session = PresenceSession.objects.create(
                user=actor,
                checked_in_at=timezone.now(),
            )
    except IntegrityError as error:
        raise PresenceStateError(ALREADY_ONLINE) from error

    record_event(
        actor=actor,
        action="presence.checked_in",
        subject=session,
        details={"checked_in_at": session.checked_in_at.isoformat()},
    )
    _notify_hr(
        session,
        event=Notification.Event.PRESENCE_CHECKED_IN,
        message=(
            f"{_display_name(actor)} came online on "
            f"{_format_moment(session.checked_in_at)}."
        ),
    )
    return session


@transaction.atomic
def check_out(*, actor: User) -> PresenceSession:
    """Close the actor's open presence session. Official attendance is not changed."""
    require_permission(actor, "presence.record_own")
    session = (
        PresenceSession.objects.select_for_update()
        .filter(user=actor, checked_out_at__isnull=True)
        .first()
    )
    if session is None:
        raise PresenceStateError(NOT_ONLINE)
    # Guards the database constraint if the server clock is adjusted backwards.
    session.checked_out_at = max(timezone.now(), session.checked_in_at)
    session.save(update_fields=["checked_out_at"])

    record_event(
        actor=actor,
        action="presence.checked_out",
        subject=session,
        details={
            "checked_in_at": session.checked_in_at.isoformat(),
            "checked_out_at": session.checked_out_at.isoformat(),
            "duration_seconds": int(session.duration.total_seconds()),
        },
    )
    _notify_hr(
        session,
        event=Notification.Event.PRESENCE_CHECKED_OUT,
        message=(
            f"{_display_name(actor)} checked out on "
            f"{_format_moment(session.checked_out_at)}. "
            f"Session duration: {format_duration(session.duration)}."
        ),
    )
    return session


def own_sessions(actor: User) -> QuerySet[PresenceSession]:
    """Return only the actor's own presence history."""
    require_permission(actor, "presence.record_own")
    return PresenceSession.objects.filter(user=actor)


def online_sessions() -> QuerySet[PresenceSession]:
    """Return open sessions belonging to active accounts."""
    return PresenceSession.objects.filter(
        checked_out_at__isnull=True,
        user__is_active=True,
    )


def organisation_sessions(
    actor: User,
    *,
    state: str = "all",
    search: str = "",
    department_id: int | None = None,
    employee_type: str = "",
    on_date: date | None = None,
) -> QuerySet[PresenceSession]:
    """Return filtered organisation-wide sessions for authorized HR users."""
    require_permission(actor, "presence.view_all")
    if state == "online":
        sessions = online_sessions()
    elif state == "checked_out":
        sessions = PresenceSession.objects.filter(checked_out_at__isnull=False).order_by(
            "-checked_out_at", "-pk"
        )
    else:
        sessions = PresenceSession.objects.all()

    for word in search.split():
        sessions = sessions.filter(
            Q(user__first_name__icontains=word)
            | Q(user__last_name__icontains=word)
            | Q(user__username__icontains=word)
        )
    if department_id:
        sessions = sessions.filter(user__employee_profile__department_id=department_id)
    if employee_type:
        sessions = sessions.filter(user__employee_profile__employee_type=employee_type)
    if on_date:
        sessions = sessions.filter(checked_in_at__date=on_date)
    return sessions.select_related(
        "user__employee_profile__department",
        "user__employee_profile__designation",
    )


def presence_summary() -> dict[str, int]:
    """Count people online now and check-outs made today in Nepal time."""
    return {
        "online": online_sessions().count(),
        "checked_out_today": PresenceSession.objects.filter(
            checked_out_at__date=timezone.localdate()
        ).count(),
    }
