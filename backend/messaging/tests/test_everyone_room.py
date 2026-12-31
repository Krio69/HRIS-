from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile, User
from accounts.services import delete_user
from accounts.tests.factories import create_test_user
from messaging.models import ChatRoom, ChatRoomMember, ChatRoomMessage
from messaging.room_services import find_mentions
from organisation.models import Department, Designation

pytestmark = pytest.mark.django_db

POLL = "/api/messages/poll/"
ROOM = "/api/messages/everyone/"


@pytest.fixture(autouse=True)
def clear_rate_limits():
    cache.clear()


def _user(first_name, last_name="Person", **fields):
    fields.setdefault("must_change_password", False)
    return create_test_user(first_name=first_name, last_name=last_name, **fields)


def _post(user, url, body=None):
    client = APIClient()
    client.force_authenticate(user)
    return client.post(url, body or {}, format="json")


def _room(user, **body):
    response = _post(user, POLL, body)
    assert response.status_code == 200, response.data
    return response.data["room"]


def _say(user, text="Hello", reply_to=None, status=201):
    response = _post(user, ROOM, {"message_text": text, "reply_to_message_id": reply_to})
    assert response.status_code == status, response.data
    return response.data


def _read(user, message_id):
    return _post(user, f"{ROOM}read/", {"message_id": message_id}).data["unread"]


@pytest.fixture
def asha():
    return _user("Asha")


@pytest.fixture
def bina():
    return _user("Bina")


def test_the_room_is_created_once_and_new_accounts_join_it(asha):
    room = ChatRoom.objects.get()
    assert (room.type, room.name) == ("group", "Everyone")
    assert room.members.filter(user=asha).count() == 1
    asha.first_name = "Changed"
    asha.save()
    assert room.members.filter(user=asha).count() == 1


def test_migration_enrolls_active_accounts_only(asha):
    blocked, deleted = _user("Blocked", is_active=False), _user("Deleted", deleted_at=timezone.now())
    ChatRoom.objects.all().delete()
    migration = import_module("messaging.migrations.0003_seed_everyone_room")
    for _ in range(2):
        migration.create_room(apps, SimpleNamespace(connection=connection))
    assert list(ChatRoomMember.objects.values_list("user_id", flat=True)) == [asha.pk]
    assert not {blocked.pk, deleted.pk} & set(ChatRoomMember.objects.values_list("user_id", flat=True))


def test_someone_reactivated_later_joins_when_they_open_hris(asha, bina):
    _say(asha)
    ChatRoomMember.objects.filter(user=bina).delete()
    assert _room(bina)["unread"] == 0
    assert ChatRoomMember.objects.filter(user=bina).exists()


def test_a_message_reaches_everyone_with_sender_details(asha, bina):
    profile = EmployeeProfile.objects.create(
        user=asha,
        department=Department.objects.create(name="Finance"),
        designation=Designation.objects.create(name="Officer"),
    )
    sent = _say(asha, "Lunch is\n ready")
    assert sent["mine"] is True
    room = _room(bina, room_after=0)
    [message] = room["messages"]
    assert message["sender"] == {"id": asha.pk, "name": "Asha Person", "detail": "Officer · Finance"}
    assert (message["mine"], message["message_text"], message["reply_to"]) == (False, "Lunch is\n ready", None)
    assert room["latest"] == {
        "id": sent["id"], "mine": False, "sender_name": "Asha", "text": "Lunch is ready",
    }
    assert (room["unread"], room["alert"], room["member_count"], room["online_count"]) == (1, None, 2, 1)
    assert profile.user == asha


def test_each_person_has_their_own_read_position(asha, bina):
    chandra = _user("Chandra")
    first, second = _say(asha)["id"], _say(asha)["id"]
    assert [_room(person)["unread"] for person in (asha, bina, chandra)] == [0, 2, 2]
    # Fetching messages is not reading them; that is confirmed separately.
    _room(bina, room_after=0)
    assert _room(bina)["unread"] == 2
    assert _read(bina, first) == 1
    assert _read(bina, second) == 0
    assert _read(bina, first) == 0  # Never moves back.
    assert [_room(person)["unread"] for person in (bina, chandra)] == [0, 2]
    # A made-up number cannot mark future messages as read.
    _read(chandra, 10**9)
    _say(asha)
    assert _room(chandra)["unread"] == 1


def test_newcomers_start_with_nothing_unread(asha):
    _say(asha, "Before")
    newcomer = _user("New")
    room = _room(newcomer, room_after=0)
    assert room["unread"] == 0
    assert [message["message_text"] for message in room["messages"]] == ["Before"]


def test_room_and_direct_messages_do_not_affect_each_other(asha, bina):
    _post(asha, "/api/messages/", {"receiver_id": bina.pk, "message_text": "Private"})
    message = _say(asha, "Public")
    data = _post(bina, POLL).data
    assert (data["unread_total"], data["room"]["unread"]) == (1, 1)
    assert data["latest_unread"]["sender_id"] == asha.pk
    _read(bina, message["id"])
    assert _post(bina, POLL).data["unread_total"] == 1
    data = _post(bina, POLL, {"person_id": asha.pk}).data
    assert [item["message_text"] for item in data["messages"]] == ["Private"]
    assert data["room"]["messages"] is None


def test_replies_carry_the_quoted_message(asha, bina):
    parent = _say(asha, "x" * 200)
    reply = _say(bina, "Agreed", reply_to=parent["id"])
    quoted = _room(asha, room_after=parent["id"])["messages"][-1]["reply_to"]
    assert quoted == reply["reply_to"]
    assert (quoted["id"], quoted["sender_name"], quoted["deleted"]) == (parent["id"], "Asha Person", False)
    assert len(quoted["text"]) == 120 and quoted["text"].endswith("…")


def test_reply_to_a_deleted_message_says_so(asha, bina):
    parent = _say(asha)
    _say(bina, "Agreed", reply_to=parent["id"])
    ChatRoomMessage.objects.get(pk=parent["id"]).delete()
    room = _room(asha, room_after=0)
    [reply] = room["messages"]
    assert reply["reply_to"] == {"id": None, "sender_name": "", "text": "", "deleted": True}
    assert room["alert"] is None
    assert "no longer available" in _say(bina, "Late", reply_to=parent["id"], status=400)["detail"]


def test_only_replies_and_mentions_raise_an_alert(asha, bina):
    chandra = _user("Chandra")
    parent = _say(asha, "Meeting at 3")
    _say(bina, "General talk")
    assert _room(asha)["alert"] is None
    reply = _say(bina, "OK", reply_to=parent["id"])
    assert _room(asha)["alert"] == {"id": reply["id"], "sender_name": "Bina Person", "is_reply": True}
    assert _room(chandra)["alert"] is None
    mention = _say(bina, "@Chandra Person please look")
    assert _room(chandra)["alert"] == {"id": mention["id"], "sender_name": "Bina Person", "is_reply": False}
    _read(chandra, mention["id"])
    assert _room(chandra)["alert"] is None
    # Never for one's own messages.
    own = _say(asha, "@Asha Person note to self", reply_to=parent["id"])
    _read(asha, reply["id"])
    assert _room(asha)["alert"] is None
    assert own["mine"] is True


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("@Sita Rai hello", {1}),
        ("hi @sita rai, look", {1}),
        ("@Sita hello", set()),  # Two people are called Sita.
        ("@Ram!", {3}),
        ("(@Ram Thapa)", {3}),
        ("@Sita Rai @Ram", {1, 3}),
        ("@Ramesh", set()),
        ("mail@ram", set()),
        ("@boss@example.test see this", {4}),
        ("@", set()),
    ],
)
def test_mentions(text, expected):
    people = [
        {"id": 1, "name": "Sita Rai"}, {"id": 2, "name": "Sita Shah"},
        {"id": 3, "name": "Ram Thapa"}, {"id": 4, "name": "boss@example.test"},
    ]
    assert find_mentions(text, people) == expected


def test_members_list_and_counts_leave_out_closed_accounts(asha, bina):
    left = _user("Left")
    User.objects.filter(pk=left.pk).update(is_active=False)
    client = APIClient()
    client.force_authenticate(asha)
    assert [person["name"] for person in client.get(f"{ROOM}members/").data] == ["Bina Person"]
    assert _room(asha)["member_count"] == 2


def test_opening_shows_recent_or_all_unread_messages_then_only_new_ones(asha, bina):
    room = ChatRoom.objects.get()
    old = timezone.now() - timedelta(hours=1)
    ChatRoomMessage.objects.bulk_create(
        ChatRoomMessage(room=room, sender=asha, message_text=str(n)) for n in range(130)
    )
    ChatRoomMessage.objects.update(created_at=old)
    messages = _room(bina, room_after=0)["messages"]
    assert [m["message_text"] for m in messages] == [str(n) for n in range(130)]
    last = messages[-1]["id"]
    _read(bina, last)
    assert len(_room(bina, room_after=0)["messages"]) == 100
    assert _room(bina, room_after=last)["messages"] == []
    # A message with a lower id that became visible late is still delivered.
    ChatRoomMessage.objects.filter(pk=last - 1).update(created_at=timezone.now())
    assert [m["id"] for m in _room(bina, room_after=last)["messages"]] == [last - 1]


def test_validation_rate_limit_and_access(asha):
    assert _say(asha, "   ", status=400)
    assert _say(asha, "x" * 2001, status=400)
    assert _say(asha, reply_to=999999, status=400)
    new = _user("New", must_change_password=True)
    for url in (ROOM, f"{ROOM}read/"):
        assert APIClient().post(url, {}).status_code == 403
        assert _post(new, url).status_code == 403
    assert APIClient().get(f"{ROOM}members/").status_code == 403
    cache.clear()
    codes = [_post(asha, ROOM, {"message_text": "Hi"}).status_code for _ in range(31)]
    assert (codes[:30], codes[30]) == ([201] * 30, 429)


def test_membership_does_not_keep_an_unused_account_but_messages_do(asha, bina):
    admin = _user("Admin", is_superuser=True, is_staff=True)
    _say(bina)
    unused_id = asha.pk
    delete_user(actor=admin, target=asha)
    delete_user(actor=admin, target=bina)
    assert not User.objects.filter(pk=unused_id).exists()
    assert _room(admin, room_after=0)["messages"][0]["sender"]["name"] == "Bina Person"


def test_read_markers_show_how_far_others_have_read(asha, bina):
    first = _say(asha)["id"]
    _user("Gone", is_active=False)
    assert _room(asha)["reads"] is None
    assert [(r["name"], r["last_read_id"]) for r in _room(asha, room_after=0)["reads"]] == [("Bina Person", 0)]
    _read(bina, first)
    assert _room(asha, room_after=first)["reads"][0]["last_read_id"] == first
    # Someone who joins later has not seen the older message.
    _user("Late")
    late = _room(asha, room_after=first)["reads"][1]
    assert late["name"] == "Late Person"
    assert late["joined_at"] > ChatRoomMessage.objects.get(pk=first).created_at


def test_poll_cost_does_not_grow_with_messages(asha, bina, django_assert_max_num_queries):
    _say(asha)
    client = APIClient()
    client.force_authenticate(bina)
    client.post(POLL, {"room_after": 0}, format="json")
    for _ in range(5):
        _say(asha, "More", reply_to=ChatRoomMessage.objects.first().pk)
    with django_assert_max_num_queries(15):
        client.post(POLL, {"room_after": 0}, format="json")
