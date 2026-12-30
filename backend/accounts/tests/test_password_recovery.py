import re
import smtplib
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import Client, override_settings
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.models import PasswordResetOTP, User
from accounts.recovery_services import (
    OTP_GENERIC_ERROR,
    complete_email_verification,
    complete_password_reset_otp,
    send_password_reset_otp,
)
from accounts.services import admin_reset_user_password
from accounts.tests.factories import create_test_user
from accounts.throttles import allow_email_attempt
from accounts.tokens import email_verification_token
from audit.models import AuditEvent


def _request_reset(client, csrf_token, email):
    return client.post(
        "/api/auth/password-reset/request/",
        data=f'{{"email":"{email}"}}',
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )


def _reset_with_code(client, csrf_token, email, otp, password="New-strong-password-996!"):
    return client.post(
        "/api/auth/password-reset/confirm/",
        data=f'{{"email":"{email}","otp":"{otp}","new_password":"{password}"}}',
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )


def _extract_otp(message):
    match = re.search(r"\b(\d{6})\b", message)
    assert match
    return match.group(1)


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_reset_request_is_generic_and_only_sends_to_verified_active_accounts(mailoutbox):
    verified = User.objects.create_user(
        username="verified@example.test",
        email="verified@example.test",
        password="old-password-123",
        email_verified=True,
    )
    User.objects.create_user(
        username="unverified@example.test",
        email="unverified@example.test",
        password="old-password-123",
    )
    client = Client(enforce_csrf_checks=True)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]

    responses = [
        _request_reset(client, csrf_token, email)
        for email in (
            "verified@example.test",
            "unverified@example.test",
            "missing@example.test",
        )
    ]

    assert [response.status_code for response in responses] == [202, 202, 202]
    assert len({response.content for response in responses}) == 1
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [verified.email]
    assert "recovery code" in mailoutbox[0].subject.lower()
    otp = _extract_otp(mailoutbox[0].body)
    assert otp not in responses[0].content.decode()
    record = PasswordResetOTP.objects.get(user=verified)
    assert record.otp_digest != otp


@pytest.mark.django_db
def test_invalid_recovery_email_is_rejected():
    client = Client(enforce_csrf_checks=True)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]

    response = _request_reset(client, csrf_token, "not-an-email")

    assert response.status_code == 400
    assert "email" in response.json()


@pytest.mark.django_db
def test_smtp_failure_keeps_reset_request_generic_and_invalidates_code(
    monkeypatch,
    caplog,
):
    user = User.objects.create_user(
        username="smtp-failure@example.test",
        email="smtp-failure@example.test",
        email_verified=True,
        password="old-password-123",
    )
    client = Client(enforce_csrf_checks=True)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]
    smtp_error = "private SMTP diagnostic"

    def fail_sending(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, smtp_error.encode())

    monkeypatch.setattr("accounts.recovery_services.send_mail", fail_sending)
    failed_delivery = _request_reset(client, csrf_token, user.email)

    assert failed_delivery.status_code == 202
    assert "recovery instructions may be sent" in failed_delivery.json()["detail"]
    assert smtp_error not in failed_delivery.content.decode()
    assert smtp_error not in caplog.text
    otp_record = PasswordResetOTP.objects.get(user=user)
    assert otp_record.invalidated_at is not None


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_otp_reset_is_single_use_invalidates_sessions_and_changes_password(mailoutbox):
    user = User.objects.create_user(
        username="recoverable@example.test",
        email="recoverable@example.test",
        email_verified=True,
        password="old-password-123",
    )
    client = Client(enforce_csrf_checks=True)
    assert client.login(username=user.username, password="old-password-123")
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]
    _request_reset(client, csrf_token, user.email)
    otp = _extract_otp(mailoutbox[0].body)

    response = _reset_with_code(client, csrf_token, user.email, otp)

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password("New-strong-password-996!")
    assert not user.check_password("old-password-123")
    assert client.get("/api/auth/me/").status_code == 401
    assert PasswordResetOTP.objects.get(user=user).consumed_at is not None
    reused = _reset_with_code(client, csrf_token, user.email, otp)
    assert reused.status_code == 400
    assert OTP_GENERIC_ERROR in str(reused.json())


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_otp_expiry_and_incorrect_attempt_limit(mailoutbox):
    user = User.objects.create_user(
        username="otp-expiry@example.test",
        email="otp-expiry@example.test",
        email_verified=True,
        password="old-password-123",
    )
    assert send_password_reset_otp(user.email)
    record = PasswordResetOTP.objects.get(user=user)
    expired_otp = _extract_otp(mailoutbox[0].body)
    record.expires_at = timezone.now()
    record.save(update_fields=["expires_at"])
    with pytest.raises(ValidationError, match="invalid, expired"):
        complete_password_reset_otp(
            email=user.email,
            otp=expired_otp,
            new_password="New-strong-password-996!",
        )

    other_user = User.objects.create_user(
        username="otp-attempts@example.test",
        email="otp-attempts@example.test",
        email_verified=True,
        password="old-password-123",
    )
    assert send_password_reset_otp(other_user.email)
    record = PasswordResetOTP.objects.get(user=other_user)
    correct_otp = _extract_otp(mailoutbox[-1].body)
    wrong_otp = "000000" if correct_otp != "000000" else "000001"
    for _ in range(5):
        with pytest.raises(ValidationError, match="invalid, expired"):
            complete_password_reset_otp(
                email=other_user.email,
                otp=wrong_otp,
                new_password="New-strong-password-996!",
            )
    record.refresh_from_db()
    assert record.attempts == 5
    with pytest.raises(ValidationError, match="invalid, expired"):
        complete_password_reset_otp(
            email=other_user.email,
            otp="123456",
            new_password="New-strong-password-996!",
        )


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_resend_invalidates_previous_code_and_obeys_cooldown(mailoutbox):
    user = User.objects.create_user(
        username="otp-resend@example.test",
        email="otp-resend@example.test",
        email_verified=True,
        password="old-password-123",
    )
    assert send_password_reset_otp(user.email)
    old_record = PasswordResetOTP.objects.get(user=user)
    old_otp = _extract_otp(mailoutbox[0].body)
    assert not send_password_reset_otp(user.email)
    assert len(mailoutbox) == 1
    old_record.refresh_from_db()
    assert old_record.invalidated_at is None

    old_record.created_at = timezone.now() - timedelta(seconds=61)
    old_record.save(update_fields=["created_at"])
    assert send_password_reset_otp(user.email)
    old_record.refresh_from_db()
    assert old_record.invalidated_at is not None
    new_otp = _extract_otp(mailoutbox[1].body)
    assert new_otp != old_otp
    with pytest.raises(ValidationError, match="invalid, expired"):
        complete_password_reset_otp(
            email=user.email,
            otp=old_otp,
            new_password="New-strong-password-996!",
        )


@pytest.mark.django_db
def test_email_verification_token_is_single_use():
    user = User.objects.create_user(
        username="verify@example.test",
        email="verify@example.test",
        password="old-password-123",
    )
    token = email_verification_token.make_token(user)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    complete_email_verification(uid=uid, token=token)
    user.refresh_from_db()
    assert user.email_verified
    with pytest.raises(ValidationError, match="invalid or has expired"):
        complete_email_verification(uid=uid, token=token)


@pytest.mark.django_db
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_BASE_URL="http://localhost:5173",
    DEFAULT_FROM_EMAIL="NRS HRIS <sender@example.test>",
)
def test_email_verification_request_sends_single_use_link(mailoutbox):
    user = User.objects.create_user(
        username="verify-by-email@example.test",
        email="verify-by-email@example.test",
        password="old-password-123",
    )
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    csrf_token = client.get("/api/auth/csrf/").json()["csrfToken"]
    response = client.post(
        "/api/auth/email-verification/request/",
        data="{}",
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert response.status_code == 202
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [user.email]
    assert mailoutbox[0].from_email == "NRS HRIS <sender@example.test>"
    link = mailoutbox[0].body.strip().splitlines()[-1]
    query = parse_qs(urlparse(link).query)
    confirmation = client.post(
        "/api/auth/email-verification/confirm/",
        data=f'{{"uid":"{query["uid"][0]}","token":"{query["token"][0]}"}}',
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert confirmation.status_code == 200
    user.refresh_from_db()
    assert user.email_verified


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_admin_reset_requires_password_change_and_is_audited(mailoutbox):
    admin = User.objects.create_user(
        username="hr-admin@example.test",
        email="hr-admin@example.test",
        password="admin-password-123",
    )
    admin.groups.add(Group.objects.get(name="HR Administrator"))
    target = User.objects.create_user(
        username="reset-target@example.test",
        email="reset-target@example.test",
        password="old-password-123",
    )

    temporary_password = admin_reset_user_password(actor=admin, target=target)

    target.refresh_from_db()
    assert target.check_password(temporary_password)
    assert target.must_change_password
    assert AuditEvent.objects.filter(
        actor=admin,
        action="account.password_reset_by_admin",
        object_id=str(target.pk),
    ).exists()


@pytest.mark.django_db
def test_email_rate_limit_uses_normalized_address():
    from django.core.cache import cache

    cache.clear()
    assert allow_email_attempt(scope="reset-test", email="User@Example.test", limit=2, period=60)
    assert allow_email_attempt(scope="reset-test", email=" user@example.test ", limit=2, period=60)
    assert not allow_email_attempt(scope="reset-test", email="USER@example.test", limit=2, period=60)
