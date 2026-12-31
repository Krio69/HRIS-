from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.services import delete_user
from accounts.tests.factories import create_test_user
from messaging.models import StaffLastSeen, StaffMessage
from organisation.models import Department
from presence.models import PresenceSession
from presence.services import check_in, check_out

pytestmark = pytest.mark.django_db

POLL = "/api/messages/poll/"
SEND = "/api/messages/"


@pytest.fixture(autouse=True)
def clear_rate_limits():
    cache.clear()


def _user(first_name, **fields):
    fields.setdefault("must_change_password", False)
    return create_test_user(first_name=first_name, last_name="Person", **fields)


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def _poll(user, **body):
    response = _client(user).post(POLL, body, format="json")
    assert response.status_code == 200, response.data
    return response.data


def _send(sender, receiver, text="Hello", **extra):
    return _client(sender).post(
        SEND, {"receiver_id": receiver.pk, "message_text": text, **extra}, format="json"
    )


def test_only_people_seen_recently_are_listed_as_online():
    asha, bina, chandra = _user("Asha"), _user("Bina"), _user("Chandra")
    department = Department.objects.create(name="Finance")
    EmployeeProfile.objects.create(user=bina, department=department)
    _poll(bina)
    _poll(chandra)
    StaffLastSeen.objects.filter(user=chandra).update(
        last_seen_at=timezone.now() - timedelta(seconds=31)
    )

    people = _poll(asha)["people"]

    assert people == [
        {"id": bina.pk, "name": "Bina Person", "detail": "Intern · Finance", "online": True, "unread": 0}
    ]


def test_checked_in_people_are_online_until_they_check_out():
    asha, bina = _user("Asha"), _user("Bina")
    bina.groups.add(Group.objects.get(name="Employee"))
    check_in(actor=bina)
    # Once, even when Bina is also using HRIS.
    assert [p["online"] for p in _poll(asha)["people"]] == [True]
    _poll(bina)
    assert len(_poll(asha)["people"]) == 1
    StaffLastSeen.objects.filter(user=bina).delete()
    check_out(actor=bina)
    assert _poll(asha)["people"] == []


def test_heartbeat_is_not_written_on_every_poll():
    asha = _user("Asha")
    _poll(asha)
    first = StaffLastSeen.objects.get(user=asha).last_seen_at
    _poll(asha)
    assert StaffLastSeen.objects.get(user=asha).last_seen_at == first
    StaffLastSeen.objects.update(last_seen_at=first - timedelta(seconds=15))
    _poll(asha)
    assert StaffLastSeen.objects.get(user=asha).last_seen_at >= first


def test_signing_out_takes_a_person_offline_at_once():
    asha, bina = _user("Asha"), _user("Bina")
    client = APIClient()
    client.force_login(bina)
    assert client.post(POLL, {}, format="json").status_code == 200
    assert len(_poll(asha)["people"]) == 1
    client.post("/api/auth/logout/")
    assert _poll(asha)["people"] == []


@pytest.mark.parametrize(
    "fields",
    [{"is_active": False}, {"deleted_at": timezone.now()}, {"must_change_password": True}],
)
def test_blocked_accounts_are_neither_listed_nor_messageable(fields):
    asha, blocked = _user("Asha"), _user("Blocked", **fields)
    StaffLastSeen.objects.create(user=blocked, last_seen_at=timezone.now())
    PresenceSession.objects.create(user=blocked, checked_in_at=timezone.now())
    assert _poll(asha)["people"] == []
    assert _send(asha, blocked).status_code == 400
    assert not StaffMessage.objects.exists()


def test_unread_counts_persist_until_that_senders_thread_is_opened():
    asha, bina, chandra = _user("Asha"), _user("Bina"), _user("Chandra")
    _send(bina, asha, "One", context_topic="Leave")
    _send(bina, asha, "Two")
    last = _send(chandra, asha, "Three").data["id"]

    for _ in range(2):  # Polling alone never marks anything read.
        data = _poll(asha)
        assert data["unread_total"] == 3
        assert data["latest_unread"] == {"id": last, "sender_id": chandra.pk}
        assert data["messages"] is None
    # Neither sender is online, but their unread messages must stay reachable.
    assert {(p["id"], p["online"], p["unread"]) for p in data["people"]} == {
        (bina.pk, False, 2),
        (chandra.pk, False, 1),
    }

    data = _poll(asha, person_id=bina.pk)
    assert [(m["message_text"], m["context_topic"], m["mine"]) for m in data["messages"]] == [
        ("One", "Leave", False),
        ("Two", None, False),
    ]
    assert data["unread_total"] == 1
    assert list(StaffMessage.objects.filter(is_read=False).values_list("pk", flat=True)) == [last]


def test_opening_a_thread_does_not_mark_my_own_messages_read():
    asha, bina = _user("Asha"), _user("Bina")
    _send(asha, bina)
    assert _poll(asha, person_id=bina.pk)["messages"][0]["mine"] is True
    assert _poll(bina)["unread_total"] == 1


def test_an_unread_message_older_than_the_newest_shown_is_still_delivered():
    asha, bina = _user("Asha"), _user("Bina")
    missed = _send(bina, asha, "Sent first").data["id"]
    mine = _send(asha, bina, "My reply").data["id"]
    data = _poll(asha, person_id=bina.pk, after=mine)
    assert [m["id"] for m in data["messages"]] == [missed]
    assert _poll(asha, person_id=bina.pk, after=mine)["messages"] == []


def test_a_long_backlog_of_unread_messages_is_returned_in_full():
    asha, bina = _user("Asha"), _user("Bina")
    StaffMessage.objects.bulk_create(
        StaffMessage(sender=bina, receiver=asha, message_text=str(n)) for n in range(120)
    )
    data = _poll(asha, person_id=bina.pk)
    assert [m["message_text"] for m in data["messages"]] == [str(n) for n in range(120)]
    assert data["unread_total"] == 0
    assert len(_poll(asha, person_id=bina.pk)["messages"]) == 100


def test_nobody_else_can_see_a_conversation():
    asha, bina = _user("Asha"), _user("Bina")
    outsider = _user("Outsider", is_superuser=True, is_staff=True)
    _send(asha, bina, "Private")
    for person in (asha, bina):
        assert _poll(outsider, person_id=person.pk)["messages"] == []
    assert _poll(outsider)["unread_total"] == 0
    assert _poll(bina)["unread_total"] == 1


def test_messages_are_validated():
    asha, bina = _user("Asha"), _user("Bina")
    assert _send(asha, asha).status_code == 400
    assert _send(asha, bina, "   ").status_code == 400
    assert _send(asha, bina, "x" * 2001).status_code == 400
    assert _send(asha, bina, context_topic="x" * 121).status_code == 400
    assert not StaffMessage.objects.exists()
    # The sender always comes from the session, never from the request.
    _send(asha, bina, sender_id=bina.pk)
    assert StaffMessage.objects.get().sender == asha


def test_sending_is_rate_limited():
    asha, bina = _user("Asha"), _user("Bina")
    codes = [_send(asha, bina).status_code for _ in range(31)]
    assert codes[:30] == [201] * 30
    assert codes[30] == 429


@pytest.mark.parametrize("url", [POLL, SEND])
def test_chat_needs_a_signed_in_person_who_has_set_a_password(url):
    assert APIClient().post(url, {}, format="json").status_code == 403
    assert _client(_user("New", must_change_password=True)).post(url, {}).status_code == 403


def test_last_seen_does_not_keep_an_unused_account_but_messages_do():
    admin = _user("Admin", is_superuser=True, is_staff=True)
    unused, chatted = _user("Unused"), _user("Chatted")
    _poll(unused)
    _send(chatted, admin)
    unused_id = unused.pk
    delete_user(actor=admin, target=unused)
    delete_user(actor=admin, target=chatted)
    assert not type(admin).objects.filter(pk=unused_id).exists()
    chatted.refresh_from_db()
    assert chatted.deleted_at is not None
    assert _poll(admin, person_id=chatted.pk)["messages"][0]["message_text"] == "Hello"
