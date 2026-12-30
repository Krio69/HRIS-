import json

import pytest
from django.contrib.auth.models import Group
from django.test import Client, override_settings

from accounts.models import User
from accounts.tests.factories import create_test_user


def _admin_client():
    admin = create_test_user(
        username="email-admin",
        password="admin-password-123",
        must_change_password=False,
    )
    admin.groups.add(Group.objects.get(name="HR Administrator"))
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]
    return client, csrf_token


@pytest.mark.django_db
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_BASE_URL="http://localhost:5173",
)
def test_account_creation_requires_unique_email_and_sets_it_as_username(mailoutbox):
    client, csrf_token = _admin_client()
    url = "/api/accounts/users/"

    missing = client.post(
        url,
        data=json.dumps({"full_name": "New Employee"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    invalid = client.post(
        url,
        data=json.dumps({"full_name": "New Employee", "email": "not-an-email"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert missing.status_code == 400
    assert invalid.status_code == 400

    existing = create_test_user(email="existing@example.test")
    duplicate = client.post(
        url,
        data=json.dumps({"full_name": "New Employee", "email": existing.email}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert duplicate.status_code == 400

    response = client.post(
        url,
        data=json.dumps({
            "full_name": "New Employee",
            "email": "  NEW.EMPLOYEE@EXAMPLE.TEST ",
            "employee_type": "employee",
        }),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert response.status_code == 201
    assert response.json()["email"] == "new.employee@example.test"
    assert response.json()["username"] == response.json()["email"]
    assert response.json()["email_verified"] is False
    assert response.json()["email_verification_sent"] is True
    assert "token" not in response.json()
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ["new.employee@example.test"]


@pytest.mark.django_db
def test_user_without_create_permission_cannot_create_accounts():
    employee = create_test_user(
        username="regular-employee",
        password="employee-password-123",
        must_change_password=False,
    )
    client = Client(enforce_csrf_checks=True)
    client.force_login(employee)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]

    response = client.post(
        "/api/accounts/users/",
        data=json.dumps({"full_name": "Unauthorized", "email": "unauthorized@example.test"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )

    assert response.status_code == 403
