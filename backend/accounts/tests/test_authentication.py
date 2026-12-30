import json

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from accounts.models import User


@pytest.mark.django_db
def test_login_requires_csrf_and_sets_a_session_for_valid_credentials():
    user = User.objects.create_user(
        username="intern.one",
        email="intern.one@example.test",
        password="test-password-123",
        role=User.Role.INTERN,
        must_change_password=True,
    )
    client = Client(enforce_csrf_checks=True)
    csrf_response = client.get("/api/auth/csrf/")
    csrf_token = csrf_response.json()["csrfToken"]

    missing_token = client.post(
        "/api/auth/login/",
        data=json.dumps({"username": user.username, "password": "test-password-123"}),
        content_type="application/json",
    )
    assert missing_token.status_code == 403

    response = client.post(
        "/api/auth/login/",
        data=json.dumps({"username": user.username, "password": "test-password-123"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert response.status_code == 200
    assert response.json()["user"]["must_change_password"] is True
    assert client.get("/api/auth/me/").status_code == 200


@pytest.mark.django_db
def test_invalid_credentials_do_not_create_a_session():
    response = Client().post(
        "/api/auth/login/",
        data=json.dumps({"username": "nobody", "password": "incorrect"}),
        content_type="application/json",
    )
    assert response.status_code == 401
    assert Client().get("/api/auth/me/").status_code == 401


@pytest.mark.django_db
def test_login_normalizes_organization_email_case_and_whitespace():
    user = User.objects.create_user(
        username="intern.one",
        email="intern.one@example.test",
        password="test-password-123",
    )
    client = Client(enforce_csrf_checks=True)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]

    response = client.post(
        "/api/auth/login/",
        data=json.dumps({
            "username": " INTERN.ONE@EXAMPLE.TEST ",
            "password": "test-password-123",
        }),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )

    assert response.status_code == 200
    assert response.json()["user"]["id"] == user.pk


@pytest.mark.django_db
def test_legacy_account_can_sign_in_by_email_without_changing_its_username():
    user = User.objects.create_user(
        username="legacy-login",
        email="legacy@example.test",
        password="test-password-123",
    )
    User.objects.filter(pk=user.pk).update(username="legacy-login")
    client = Client(enforce_csrf_checks=True)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]

    response = client.post(
        "/api/auth/login/",
        data=json.dumps({
            "username": "LEGACY@EXAMPLE.TEST",
            "password": "test-password-123",
        }),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )

    assert response.status_code == 200
    assert response.json()["user"]["username"] == "legacy-login"
    user.refresh_from_db()
    assert user.username == "legacy-login"


@pytest.mark.django_db
def test_first_login_password_change_clears_the_forced_change_flag():
    user = User.objects.create_user(
        username="new.employee",
        email="new.employee@example.test",
        password="temporary-password-987",
        must_change_password=True,
    )
    client = Client(enforce_csrf_checks=True)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]
    login_response = client.post(
        "/api/auth/login/",
        data=json.dumps({"username": user.username, "password": "temporary-password-987"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert login_response.status_code == 200

    next_csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]
    response = client.post(
        "/api/auth/change-password/",
        data=json.dumps({
            "current_password": "temporary-password-987",
            "new_password": "New-safe-HRIS-Pass-882!",
        }),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=next_csrf_token,
    )
    assert response.status_code == 200
    assert response.json()["user"]["must_change_password"] is False
    user.refresh_from_db()
    assert user.check_password("New-safe-HRIS-Pass-882!")


@pytest.mark.django_db
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
def test_login_is_rate_limited_after_five_failures():
    cache.clear()
    client = Client()
    payload = json.dumps({
        "username": "employee@example.test",
        "password": "incorrect",
    })

    responses = [
        client.post(
            "/api/auth/login/",
            data=payload,
            content_type="application/json",
        )
        for _ in range(5)
    ]
    blocked = client.post(
        "/api/auth/login/",
        data=payload,
        content_type="application/json",
    )

    assert all(response.status_code == 401 for response in responses)
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == responses[0].json()["detail"]


@pytest.mark.django_db
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
def test_successful_login_clears_its_failure_counter_and_is_audited():
    cache.clear()
    user = User.objects.create_user(
        email="employee@example.test",
        password="test-password-123",
    )
    client = Client()
    wrong_payload = json.dumps({
        "username": user.email,
        "password": "incorrect",
    })
    for _ in range(4):
        assert client.post(
            "/api/auth/login/",
            data=wrong_payload,
            content_type="application/json",
        ).status_code == 401

    valid_response = client.post(
        "/api/auth/login/",
        data=json.dumps({
            "username": user.email,
            "password": "test-password-123",
        }),
        content_type="application/json",
    )
    assert valid_response.status_code == 200
    assert user.audit_events.filter(action="auth.login_succeeded").exists()

    for _ in range(5):
        assert client.post(
            "/api/auth/login/",
            data=wrong_payload,
            content_type="application/json",
        ).status_code == 401
