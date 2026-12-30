from datetime import datetime, timedelta, timezone as datetime_timezone

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile, User
from accounts.tests.factories import create_test_user
from attendance.models import AttendanceHistory, AttendanceRecord, DailyAttendance
from audit.models import AuditEvent
from notifications.models import Notification
from organisation.models import Department, Designation, SupervisorAssignment
from presence.models import PresenceSession
from presence.services import format_duration

pytestmark = pytest.mark.django_db

ME = "/api/presence/me/"
CHECK_IN = "/api/presence/check-in/"
CHECK_OUT = "/api/presence/check-out/"
SESSIONS = "/api/presence/sessions/"
START = datetime(2026, 12, 29, 3, 15, 30, tzinfo=datetime_timezone.utc)  # 09:00:30 in Nepal


def _user(group, first_name="Test", **profile):
    user = create_test_user(
        first_name=first_name, last_name="Person", must_change_password=False
    )
    if group:
        user.groups.add(Group.objects.get(name=group))
    EmployeeProfile.objects.create(user=user, **profile)
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def clock(monkeypatch):
    """Control the server clock used by the presence service."""
    state = {"now": START}
    monkeypatch.setattr("presence.services.timezone.now", lambda: state["now"])
    return state


def test_check_in_and_out_save_server_times_and_duration(clock):
    user = _user("Employee")
    client = _client(user)
    assert client.get(ME).data == {"status": "offline", "session": None, "history": []}

    response = client.post(CHECK_IN, {"checked_in_at": "2020-01-01T00:00:00Z"}, format="json")
    assert response.status_code == 201
    assert response.data["status"] == "online"
    assert response.data["session"]["checked_in_at"] == "2026-12-29T09:00:30+05:45"
    assert response.data["session"]["duration_seconds"] is None

    clock["now"] = START + timedelta(hours=8, minutes=5, seconds=9)
    response = client.post(CHECK_OUT)
    assert response.status_code == 200
    assert response.data["status"] == "offline"
    assert response.data["session"]["duration_seconds"] == 8 * 3600 + 5 * 60 + 9

    session = PresenceSession.objects.get(user=user)
    assert session.checked_in_at == START
    assert session.checked_out_at == clock["now"]
    assert list(AuditEvent.objects.filter(actor=user).order_by("pk").values_list("action", flat=True)) == [
        "presence.checked_in",
        "presence.checked_out",
    ]


def test_invalid_transitions_are_rejected_without_new_records():
    hr = _user("HR Administrator")
    client = _client(_user("Employee"))

    assert client.post(CHECK_OUT).status_code == 409
    assert PresenceSession.objects.count() == 0

    assert client.post(CHECK_IN).status_code == 201
    duplicate = client.post(CHECK_IN)
    assert duplicate.status_code == 409
    assert duplicate.data["status"] == "online"
    assert "already online" in duplicate.data["detail"]

    assert client.post(CHECK_OUT).status_code == 200
    checked_out_at = PresenceSession.objects.get().checked_out_at
    assert client.post(CHECK_OUT).status_code == 409
    assert PresenceSession.objects.get().checked_out_at == checked_out_at
    # Retries created neither extra notices nor extra audit events.
    assert Notification.objects.filter(recipient=hr).count() == 2
    assert AuditEvent.objects.filter(action__startswith="presence.").count() == 2


def test_database_allows_one_active_session_and_history_cannot_be_deleted():
    user = _user("Employee")
    session = PresenceSession.objects.create(user=user, checked_in_at=START)
    with pytest.raises(IntegrityError), transaction.atomic():
        PresenceSession.objects.create(user=user, checked_in_at=START)
    with pytest.raises(IntegrityError), transaction.atomic():
        PresenceSession.objects.filter(pk=session.pk).update(
            checked_out_at=START - timedelta(seconds=1)
        )
    with pytest.raises(ValidationError):
        session.delete()


def test_new_check_in_keeps_previous_history():
    user = _user("Employee")
    client = _client(user)
    client.post(CHECK_IN)
    client.post(CHECK_OUT)
    client.post(CHECK_IN)
    data = client.get(ME).data
    assert data["status"] == "online"
    assert [item["is_online"] for item in data["history"]] == [True, False]


def test_only_authorized_users_are_notified_in_app(clock, mailoutbox, django_capture_on_commit_callbacks):
    hr = _user("HR Administrator")
    User.objects.filter(pk=hr.pk).update(email_verified=True)
    others = [_user("Supervisor"), _user("Department Head"), _user("Employee")]
    employee = _user("Employee", first_name="Asha")
    client = _client(employee)

    with django_capture_on_commit_callbacks(execute=True):
        client.post(CHECK_IN)
        clock["now"] = START + timedelta(hours=1, minutes=2, seconds=3)
        client.post(CHECK_OUT)

    check_in, check_out = Notification.objects.filter(recipient=hr).order_by("pk")
    assert check_in.event == "presence_checked_in"
    assert check_in.message == "Asha Person came online on 29 Dec 2026 at 09:00:30 AM."
    assert check_out.event == "presence_checked_out"
    assert check_out.message == (
        "Asha Person checked out on 29 Dec 2026 at 10:02:33 AM. Session duration: 1h 02m 03s."
    )
    assert {check_in.target_url, check_out.target_url} == {"/online-users"}
    assert not Notification.objects.filter(recipient__in=[*others, employee]).exists()
    assert mailoutbox == []


def test_presence_never_changes_attendance():
    client = _client(_user("Employee"))
    client.post(CHECK_IN)
    client.post(CHECK_OUT)
    assert not DailyAttendance.objects.exists()
    assert not AttendanceHistory.objects.exists()
    assert not AttendanceRecord.objects.exists()


@pytest.mark.parametrize("group", ["Employee", "Supervisor", "Department Head", None])
def test_organisation_list_is_denied_without_permission(group):
    department = Department.objects.create(name="Finance")
    viewer = _user(group, department=department)
    employee = _user("Employee", department=department)
    SupervisorAssignment.objects.create(
        employee=employee.employee_profile,
        supervisor=viewer,
        valid_from=timezone.localdate() - timedelta(days=1),
    )
    assert _client(viewer).get(SESSIONS).status_code == 403


def test_access_requires_sign_in_permission_and_changed_password():
    for path in (ME, SESSIONS):
        assert APIClient().get(path).status_code == 403
    for path in (CHECK_IN, CHECK_OUT):
        assert APIClient().post(path).status_code == 403
        assert _client(_user(None)).post(path).status_code == 403
    new_user = _user("Employee")
    User.objects.filter(pk=new_user.pk).update(must_change_password=True)
    new_user.refresh_from_db()
    assert _client(new_user).post(CHECK_IN).status_code == 403


def test_employee_sees_only_own_records():
    employee, colleague = _user("Employee"), _user("Employee")
    PresenceSession.objects.create(user=colleague, checked_in_at=START)
    data = _client(employee).get(ME, {"user": colleague.pk, "user_id": colleague.pk}).data
    assert data == {"status": "offline", "session": None, "history": []}


def test_hr_and_platform_superuser_can_list_and_filter():
    finance = Department.objects.create(name="Finance")
    analyst = Designation.objects.create(name="Analyst")
    asha = _user(
        "Employee",
        first_name="Asha",
        department=finance,
        designation=analyst,
        employee_type="intern",
    )
    bikash = _user("Employee", first_name="Bikash", employee_type="employee")
    now = timezone.now()
    PresenceSession.objects.create(user=asha, checked_in_at=now)
    PresenceSession.objects.create(
        user=bikash,
        checked_in_at=START - timedelta(days=30),
        checked_out_at=START - timedelta(days=30) + timedelta(hours=2),
    )
    client = _client(_user("HR Administrator"))

    def names(**filters):
        response = client.get(SESSIONS, filters)
        assert response.status_code == 200, response.data
        return [row["name"] for row in response.data["results"]]

    everything = client.get(SESSIONS).data
    assert everything["count"] == 2
    assert everything["summary"] == {"online": 1, "checked_out_today": 0}
    row = everything["results"][0]
    assert (row["department"], row["designation"], row["username"]) == (
        "Finance", "Analyst", asha.username,
    )
    assert names(status="online") == ["Asha Person"]
    assert names(status="checked_out") == ["Bikash Person"]
    assert names(search="asha per") == ["Asha Person"]
    assert names(search=bikash.username) == ["Bikash Person"]
    assert names(department=finance.pk) == ["Asha Person"]
    assert names(employee_type="employee", search="") == ["Bikash Person"]
    assert names(date="2026-11-29") == ["Bikash Person"]
    assert names(page=2) == []
    assert client.get(SESSIONS, {"date": "nonsense"}).status_code == 400

    platform = User.objects.create_superuser("root", "root@example.test", "pw-123456-x")
    platform.must_change_password = False
    assert _client(platform).get(SESSIONS).status_code == 200


def test_date_filter_uses_nepal_date():
    # 20:00 UTC on the 28th is already the 29th in Nepal.
    PresenceSession.objects.create(
        user=_user("Employee"),
        checked_in_at=datetime(2026, 12, 28, 20, 0, tzinfo=datetime_timezone.utc),
    )
    client = _client(_user("HR Administrator"))
    assert client.get(SESSIONS, {"date": "2026-12-29"}).data["count"] == 1
    assert client.get(SESSIONS, {"date": "2026-12-28"}).data["count"] == 0


def test_long_sessions_format_in_hours():
    assert format_duration(timedelta(days=1, minutes=1, seconds=1)) == "24h 01m 01s"
