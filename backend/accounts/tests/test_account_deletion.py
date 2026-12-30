import pytest
from django.contrib.auth.models import Group
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile, User
from accounts.services import create_employee_user
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent
from audit.services import record_event
from organisation.models import Department, Designation, SupervisorAssignment
from presence.models import PresenceSession

pytestmark = pytest.mark.django_db


def member(group=None, **fields):
    user = create_test_user(password="test-password-123", must_change_password=False, **fields)
    if group:
        user.groups.add(Group.objects.get(name=group))
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def url(user):
    return f"/api/accounts/users/{user.pk}/"


def test_unused_account_is_deleted_and_audited():
    hr = member("HR Administrator")
    target, _ = create_employee_user(
        actor=hr, first_name="Wrong", last_name="Entry", email="wrong@example.test",
        supervisor=member("Supervisor"),
    )
    pk = target.pk
    assert client_for(hr).delete(url(target)).status_code == 204
    assert not User.objects.filter(pk=pk).exists()
    assert not EmployeeProfile.objects.filter(user_id=pk).exists()
    event = AuditEvent.objects.get(action="account.deleted")
    assert (event.actor, event.object_id, event.details["username"]) == (hr, str(pk), "wrong@example.test")


def test_account_with_history_is_hidden_and_blocked_but_keeps_its_records():
    hr = member("HR Administrator")
    target, _ = create_employee_user(
        actor=hr, first_name="Real", last_name="Person", email="real@example.test",
        supervisor=member("Supervisor"),
    )
    record_event(actor=target, action="auth.login_succeeded", subject=target)
    session = PresenceSession.objects.create(user=target, checked_in_at=timezone.now())
    browser = Client()
    browser.force_login(target)
    assert browser.get("/api/auth/me/").status_code == 200

    client = client_for(hr)
    dashboard = client.get("/api/reporting/dashboard/").data
    employees_before = dashboard["admin"]["active_employee_count"]
    assert client.delete(url(target)).status_code == 204

    target.refresh_from_db()
    session.refresh_from_db()
    assert target.deleted_at and not target.is_active
    assert session.checked_out_at is not None
    assert SupervisorAssignment.objects.filter(employee__user=target).count() == 1
    assert AuditEvent.objects.filter(actor=target).count() == 1
    assert AuditEvent.objects.get(action="account.deleted").details["records_kept"] is True

    assert browser.get("/api/auth/me/").status_code == 401
    assert target.pk not in [item["id"] for item in client.get("/api/accounts/users/").data]
    dashboard = client.get("/api/reporting/dashboard/").data
    assert dashboard["admin"]["active_employee_count"] == employees_before - 1
    assert target.employee_profile.pk in [item["id"] for item in dashboard["export_options"]["employees"]]
    assert client.patch(f"{url(target)}status/", {"is_active": True}, format="json").status_code == 404
    reused = client.post(
        "/api/accounts/users/",
        {"full_name": "New Person", "email": "real@example.test", "employee_type": "intern"},
        format="json",
    )
    assert reused.status_code == 201
    replacement = User.objects.get(email="real@example.test")
    assert replacement.pk != target.pk and replacement.is_active
    assert not AuditEvent.objects.filter(actor=replacement).exists()

    target.refresh_from_db()
    assert (target.email, target.username) == ("", f"deleted-{target.pk}")
    assert target.deleted_at and not target.is_active
    assert SupervisorAssignment.objects.filter(employee__user=target).count() == 1
    assert AuditEvent.objects.filter(actor=target).count() == 1
    assert AuditEvent.objects.get(action="account.email_released").details == {"email": "real@example.test"}


def test_email_of_a_deactivated_account_cannot_be_reused():
    hr = member("HR Administrator")
    member(email="paused@example.test", is_active=False)
    response = client_for(hr).post(
        "/api/accounts/users/",
        {"full_name": "New Person", "email": "paused@example.test", "employee_type": "intern"},
        format="json",
    )
    assert response.status_code == 400 and "already exists" in str(response.data)


def test_deletion_restrictions():
    hr, target = member("HR Administrator"), member()
    superuser = member(is_superuser=True)
    assert client_for(member("Supervisor")).delete(url(target)).status_code == 403
    assert client_for(member("Employee")).delete(url(target)).status_code == 403
    assert client_for(hr).delete(url(superuser)).status_code == 403
    assert client_for(hr).delete(url(hr)).status_code == 400
    assert client_for(superuser).delete(url(superuser)).status_code == 400
    assert User.objects.filter(pk__in=[hr.pk, target.pk, superuser.pk]).count() == 3


@pytest.mark.parametrize(("path", "model"), [("departments", Department), ("designations", Designation)])
def test_hr_can_add_directory_entries(path, model):
    hr = client_for(member("HR Administrator"))
    endpoint = f"/api/organisation/{path}/"
    created = hr.post(endpoint, {"name": "  Finance "})
    assert created.status_code == 201 and created.data["name"] == "Finance"
    assert hr.get("/api/organisation/directory/").data[path] == [created.data]
    assert hr.post(endpoint, {"name": "finance"}).status_code == 400
    assert hr.post(endpoint, {"name": " "}).status_code == 400
    assert client_for(member("Employee")).post(endpoint, {"name": "Other"}).status_code == 403
    assert model.objects.count() == 1
