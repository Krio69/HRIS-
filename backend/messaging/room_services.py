"""The company-wide "Everyone" room. Direct messages are in services.py."""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from accounts.models import User
from messaging.models import ChatRoom, ChatRoomMember, ChatRoomMessage
from messaging.services import display_name, person_detail, with_profile

RECENT_LIMIT = 100
UNREAD_LIMIT = 500
# A message can become visible after one with a higher id, so recent ones are sent again.
OVERLAP = timedelta(seconds=15)


def everyone_room() -> ChatRoom:
    room, _ = ChatRoom.objects.get_or_create(type=ChatRoom.Type.GROUP, name=ChatRoom.EVERYONE)
    return room


def enroll(user) -> ChatRoomMember:
    """Add someone to the room. Messages from before they joined do not count as unread."""
    room = everyone_room()
    latest = room.messages.aggregate(latest=Max("pk"))["latest"] or 0
    member, _ = ChatRoomMember.objects.get_or_create(
        room=room, user=user, defaults={"last_read_message_id": latest}
    )
    return member


def enroll_new_account(sender, instance, created, raw=False, **kwargs) -> None:
    # raw means an import, which brings its own memberships.
    if created and not raw:
        enroll(instance)


def get_membership(user) -> ChatRoomMember:
    member = (
        ChatRoomMember.objects.select_related("room")
        .filter(user=user, room__type=ChatRoom.Type.GROUP, room__name=ChatRoom.EVERYONE)
        .first()
    )
    # Covers accounts that were inactive when the room was created.
    return member or enroll(user)


def _active_members(room: ChatRoom):
    return room.members.filter(user__is_active=True, user__deleted_at__isnull=True)


def _unread(membership: ChatRoomMember):
    return membership.room.messages.filter(pk__gt=membership.last_read_message_id).exclude(
        sender_id=membership.user_id
    )


def room_summary(membership: ChatRoomMember, online_ids: set[int]) -> dict:
    """What the pinned row, the badge and the alerts need."""
    user_id = membership.user_id
    latest = membership.room.messages.select_related("sender").order_by("-pk").first()
    alert = (
        _unread(membership)
        .filter(
            Q(reply_to_message__sender_id=user_id)
            | Q(pk__in=ChatRoomMessage.mentions.through.objects.filter(user_id=user_id).values("chatroommessage_id"))
        )
        .select_related("sender", "reply_to_message")
        .order_by("-pk")
        .first()
    )
    return {
        "name": membership.room.name,
        "member_count": _active_members(membership.room).count(),
        # The person asking is online too.
        "online_count": len(online_ids) + 1,
        "unread": _unread(membership).count(),
        "latest": latest and {
            "id": latest.pk,
            "mine": latest.sender_id == user_id,
            "sender_name": latest.sender.first_name or display_name(latest.sender),
            "text": latest.message_text,
        },
        # The newest unread message aimed at this person; anything else stays silent.
        "alert": alert and {
            "id": alert.pk,
            "sender_name": display_name(alert.sender),
            "is_reply": bool(alert.reply_to_message and alert.reply_to_message.sender_id == user_id),
        },
    }


def _with_people(messages):
    return messages.select_related(
        "sender__employee_profile__department",
        "sender__employee_profile__designation",
        "reply_to_message__sender",
    )


def new_room_messages(membership: ChatRoomMember, after: int) -> list[ChatRoomMessage]:
    """Return the recent messages when the room opens, then whatever is new."""
    messages = _with_people(membership.room.messages.all())
    if after:
        recent = timezone.now() - OVERLAP
        return list(messages.filter(Q(pk__gt=after) | Q(created_at__gt=recent)))
    unread = membership.room.messages.filter(pk__gt=membership.last_read_message_id).count()
    limit = min(max(RECENT_LIMIT, unread), UNREAD_LIMIT)
    return list(reversed(messages.order_by("-pk")[:limit]))


def mark_room_read(membership: ChatRoomMember, message_id: int) -> int:
    """Move the read marker forward, never back, and return what is still unread."""
    latest = membership.room.messages.aggregate(latest=Max("pk"))["latest"] or 0
    target = min(message_id, latest)
    ChatRoomMember.objects.filter(pk=membership.pk, last_read_message_id__lt=target).update(
        last_read_message_id=target
    )
    membership.refresh_from_db(fields=["last_read_message_id"])
    return _unread(membership).count()


def read_markers(membership: ChatRoomMember) -> list[dict]:
    """How far every other active member has read, for "Seen by"."""
    others = _active_members(membership.room).exclude(user_id=membership.user_id)
    markers = [
        {
            "id": member.user_id,
            "name": display_name(member.user),
            "last_read_id": member.last_read_message_id,
            # Joining marks older messages as read, so those must not count as seen.
            "joined_at": member.joined_at,
        }
        for member in others.select_related("user")
    ]
    return sorted(markers, key=lambda marker: marker["name"].casefold())


def member_names(membership: ChatRoomMember) -> list[dict]:
    """Every other active member."""
    others = _active_members(membership.room).exclude(user_id=membership.user_id)
    people = [
        {"id": user.pk, "name": display_name(user), "detail": person_detail(user)}
        for user in with_profile(User.objects.filter(pk__in=others.values("user_id")))
    ]
    return sorted(people, key=lambda person: person["name"].casefold())


def find_mentions(text: str, people: list[dict]) -> set[int]:
    """Return the people named with @: a full name, or a first name only one person has."""
    text = text.casefold()
    full, first = {}, {}
    for person in people:
        name = person["name"].casefold()
        full.setdefault(name, set()).add(person["id"])
        first.setdefault(name.split()[0], set()).add(person["id"])
    found = set()
    for position, character in enumerate(text):
        if character != "@" or (position and not text[position - 1].isspace() and text[position - 1] not in "(,"):
            continue
        rest = text[position + 1:]

        def names_here(names):
            return [
                name for name in names
                if rest.startswith(name) and not rest[len(name):len(name) + 1].isalnum()
            ]

        if matches := names_here(full):
            found |= full[max(matches, key=len)]
        else:
            for name in names_here(first):
                if len(first[name]) == 1:
                    found |= first[name]
    return found


@transaction.atomic
def send_room_message(*, membership: ChatRoomMember, text: str, reply_to_id: int | None) -> ChatRoomMessage:
    if reply_to_id and not membership.room.messages.filter(pk=reply_to_id).exists():
        raise ValidationError("The message you are replying to is no longer available.")
    message = ChatRoomMessage.objects.create(
        room=membership.room,
        sender_id=membership.user_id,
        message_text=text,
        is_reply=bool(reply_to_id),
        reply_to_message_id=reply_to_id,
    )
    if "@" in text:
        message.mentions.set(find_mentions(text, member_names(membership)))
    return _with_people(ChatRoomMessage.objects.all()).get(pk=message.pk)
