from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models import Count, Max, Q
from django.utils import timezone

from accounts.models import User
from messaging.models import StaffLastSeen, StaffMessage
from presence.models import PresenceSession

# Open pages report every few seconds, so a few missed reports mean the person left.
ONLINE_WINDOW = timedelta(seconds=30)
HEARTBEAT_INTERVAL = timedelta(seconds=10)
THREAD_LIMIT = 100


def record_heartbeat(user) -> None:
    """Keep the person online, writing only when the stored time is getting old."""
    now = timezone.now()
    if not StaffLastSeen.objects.filter(
        user=user, last_seen_at__gt=now - HEARTBEAT_INTERVAL
    ).exists():
        StaffLastSeen.objects.update_or_create(user=user, defaults={"last_seen_at": now})


def go_offline(sender, user=None, **kwargs) -> None:
    """Forget the open page at once. Someone still checked in stays online."""
    if user is not None:
        StaffLastSeen.objects.filter(user=user).delete()


def contactable_users():
    """Accounts that can use HRIS now, and so can receive messages."""
    return User.objects.filter(
        is_active=True, deleted_at__isnull=True, must_change_password=False
    )


def unread_by_sender(user) -> dict[int, dict]:
    rows = (
        StaffMessage.objects.filter(receiver=user, is_read=False)
        .order_by()
        .values("sender_id")
        .annotate(count=Count("id"), latest_id=Max("id"))
    )
    return {row["sender_id"]: row for row in rows}


def with_profile(users):
    return users.select_related("employee_profile__department", "employee_profile__designation")


def online_user_ids(user) -> set[int]:
    """Everyone else who is checked in with "I'm Online", or using HRIS right now."""
    online_since = timezone.now() - ONLINE_WINDOW
    return set(
        contactable_users()
        .filter(
            Q(staff_last_seen__last_seen_at__gt=online_since)
            | Q(pk__in=PresenceSession.objects.filter(checked_out_at__isnull=True).values("user_id"))
        )
        .exclude(pk=user.pk)
        .values_list("pk", flat=True)
    )


def chat_people(unread: dict[int, dict], online_ids: set[int]) -> list[dict]:
    """Everyone online, plus anyone offline whose messages are still unread."""
    people = [
        describe_person(
            person,
            online=person.pk in online_ids,
            unread=unread.get(person.pk, {}).get("count", 0),
        )
        for person in with_profile(User.objects.filter(pk__in=online_ids | set(unread)))
    ]
    return sorted(people, key=lambda item: (item["unread"] == 0, item["name"].casefold()))


def display_name(user) -> str:
    return user.get_full_name() or user.username


def person_detail(user) -> str:
    """Job and department, such as "Officer · Finance"."""
    profile = getattr(user, "employee_profile", None)
    job = profile.designation.name if profile and profile.designation else user.get_role_display()
    department = profile.department.name if profile and profile.department else ""
    return " · ".join(filter(None, [job, department]))


def describe_person(user, *, online: bool, unread: int) -> dict:
    return {
        "id": user.pk,
        "name": display_name(user),
        "detail": person_detail(user),
        "online": online,
        "unread": unread,
    }


def read_thread(*, reader, person_id: int, after: int) -> list[StaffMessage]:
    """Return the messages the reader does not have yet and mark the received ones read."""
    unread = Q(sender_id=person_id, receiver=reader, is_read=False)
    thread = StaffMessage.objects.filter(
        Q(sender_id=person_id, receiver=reader) | Q(sender=reader, receiver_id=person_id)
    )
    if after:
        # Unread is included because a message can commit after one with a higher id.
        messages = list(thread.filter(Q(pk__gt=after) | unread))
    else:
        recent = list(thread.order_by("-pk")[:THREAD_LIMIT])
        oldest = recent[-1].pk if recent else 0
        messages = [*thread.filter(unread, pk__lt=oldest), *reversed(recent)]
    # Mark exactly what is being returned, never a message that arrived meanwhile.
    received = [message.pk for message in messages if message.receiver_id == reader.pk]
    if received:
        StaffMessage.objects.filter(pk__in=received, is_read=False).update(is_read=True)
    return messages


def send_message(*, sender, receiver_id: int, text: str, topic: str = "") -> StaffMessage:
    if receiver_id == sender.pk:
        raise ValidationError("You cannot send a message to yourself.")
    if not contactable_users().filter(pk=receiver_id).exists():
        raise ValidationError("This person cannot receive messages.")
    return StaffMessage.objects.create(
        sender=sender,
        receiver_id=receiver_id,
        message_text=text,
        context_topic=topic or None,
    )
