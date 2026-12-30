import os
import subprocess
import sys

import pytest
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.conf import settings

from config.database import postgres_database
from config.middleware import HostingMiddleware
from notifications.views import REMINDER_LOCK

NEON = "postgresql://hris:p%40ss%2Fword@ep-test-pooler.ap-southeast-1.aws.neon.tech/hris"
CRON_URL = "/api/notifications/cron/reminders/"
PRODUCTION = {
    "DJANGO_DEBUG": "0",
    "DJANGO_SECRET_KEY": "test-only-" + "x" * 50,
    "DJANGO_ALLOWED_HOSTS": "api.example.test",
    "CSRF_TRUSTED_ORIGINS": "",
    "FRONTEND_BASE_URL": "https://hris.example.test",
    "DATABASE_URL": NEON,
    "REDIS_URL": "rediss://default:secret@redis.example.test:6379",
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "EMAIL_HOST": "smtp.example.test",
    "EMAIL_HOST_USER": "sender",
    "EMAIL_HOST_PASSWORD": "secret",
    "DEFAULT_FROM_EMAIL": "HRIS <hris@example.test>",
    "VERCEL": "1",
    "VERCEL_URL": "hris-abc.vercel.app",
}


def _production(code, **changes):
    """Load the settings in a new process, as a production server does."""
    return subprocess.run(
        [sys.executable, "-c", f"from config import settings as s; {code}"],
        cwd=settings.BASE_DIR,
        env={**os.environ, **PRODUCTION, **changes},
        capture_output=True,
        text=True,
    )


def test_neon_url_is_decoded_and_requires_ssl():
    database = postgres_database(f"{NEON}?channel_binding=require")
    assert (database["USER"], database["PASSWORD"], database["NAME"]) == ("hris", "p@ss/word", "hris")
    assert database["OPTIONS"] == {"sslmode": "require", "channel_binding": "require"}
    assert database["DISABLE_SERVER_SIDE_CURSORS"] is True
    assert "sslmode" not in postgres_database("postgres://hris:x@db:5432/hris")["OPTIONS"]


@pytest.mark.parametrize("url", ["mysql://u:hidden@h/db", "postgresql://u:hidden@h", f"{NEON}?sslmode=disable"])
def test_unsafe_database_urls_are_refused_without_showing_the_password(url):
    with pytest.raises(ImproperlyConfigured) as error:
        postgres_database(url)
    assert "hidden" not in str(error.value)
    assert "p%40ss" not in str(error.value)


def test_vercel_production_settings_are_secure():
    result = _production(
        "assert s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE and s.SECURE_SSL_REDIRECT;"
        "assert s.SECURE_PROXY_SSL_HEADER == ('HTTP_X_FORWARDED_PROTO', 'https');"
        "assert s.ALLOWED_HOSTS == ['api.example.test', 'hris-abc.vercel.app'], s.ALLOWED_HOSTS;"
        "assert s.CSRF_TRUSTED_ORIGINS == ['https://hris.example.test'], s.CSRF_TRUSTED_ORIGINS;"
        "assert list(s.DATABASES) == ['default'];"
        "assert not hasattr(s, 'ASGI_APPLICATION')"
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DJANGO_SECRET_KEY", "replace-with-a-long-random-secret"),
        ("FRONTEND_BASE_URL", "http://hris.example.test"),
        ("DATABASE_URL", ""),
        ("REDIS_URL", ""),
    ],
)
def test_production_refuses_unsafe_or_missing_settings(name, value):
    result = _production("pass", **{name: value})
    assert result.returncode != 0
    assert name in result.stderr


@pytest.mark.parametrize(("trusted", "address"), [(True, "203.0.113.9"), (False, "10.0.0.1")])
def test_client_address_comes_only_from_a_trusted_proxy(settings, trusted, address):
    settings.TRUST_PROXY_HEADERS = trusted
    request = RequestFactory().get(
        "/", REMOTE_ADDR="10.0.0.1", HTTP_X_REAL_IP="203.0.113.9", HTTP_X_FORWARDED_FOR="1.2.3.4"
    )
    HostingMiddleware(lambda _request: HttpResponse())(request)
    assert request.META["REMOTE_ADDR"] == address


def test_api_responses_are_never_cached():
    assert Client().get("/api/auth/csrf/")["Cache-Control"] == "private, no-store"


@pytest.mark.django_db
def test_reminder_endpoint_needs_the_secret_and_runs_once_at_a_time(settings):
    client = Client()
    settings.CRON_SECRET = ""
    assert client.get(CRON_URL, headers={"Authorization": "Bearer "}).status_code == 401
    settings.CRON_SECRET = "cron-test-secret"
    assert client.get(CRON_URL).status_code == 401
    assert client.get(CRON_URL, headers={"Authorization": "Bearer wrong"}).status_code == 401

    authorized = {"Authorization": "Bearer cron-test-secret"}
    cache.add(REMINDER_LOCK, 1)
    assert client.get(CRON_URL, headers=authorized).status_code == 409
    cache.delete(REMINDER_LOCK)
    for _ in range(2):
        response = client.get(CRON_URL, headers=authorized)
        assert response.status_code == 200
        assert "Reminder run complete" in response.json()["detail"]
