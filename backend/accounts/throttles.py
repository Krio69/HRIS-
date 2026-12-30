import hashlib

from django.conf import settings
from django.core.cache import cache
from rest_framework.throttling import ScopedRateThrottle


class PasswordRecoveryThrottle(ScopedRateThrottle):
    """Apply configured per-IP rates to public password recovery endpoints."""


def _login_cache_key(username: str, remote_addr: str) -> str:
    normalized_username = username.strip().casefold()
    digest = hashlib.sha256(
        f"{normalized_username}\0{remote_addr}".encode("utf-8")
    ).hexdigest()
    return f"hris:login-failed:{digest}"


def login_is_rate_limited(*, username: str, remote_addr: str) -> bool:
    """Return whether this username/IP pair has exhausted its login attempts."""
    attempts = cache.get(_login_cache_key(username, remote_addr), 0)
    return attempts >= settings.LOGIN_MAX_ATTEMPTS


def record_login_failure(*, username: str, remote_addr: str) -> None:
    """Increment a hashed username/IP counter in the configured shared cache."""
    key = _login_cache_key(username, remote_addr)
    if cache.add(key, 1, timeout=settings.LOGIN_ATTEMPT_WINDOW_SECONDS):
        return
    try:
        cache.incr(key)
    except ValueError:
        if not cache.add(key, 1, timeout=settings.LOGIN_ATTEMPT_WINDOW_SECONDS):
            cache.incr(key)


def clear_login_failures(*, username: str, remote_addr: str) -> None:
    """Clear the matching failure counter after a successful sign-in."""
    cache.delete(_login_cache_key(username, remote_addr))


def allow_email_attempt(*, scope: str, email: str, limit: int, period: int) -> bool:
    """Apply a shared-cache rate limit keyed by a one-way email digest."""
    digest = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
    key = f"hris:email-rate:{scope}:{digest}"
    if cache.add(key, 1, timeout=period):
        return True
    try:
        count = cache.incr(key)
    except ValueError:
        if cache.add(key, 1, timeout=period):
            return True
        count = cache.incr(key)
    return count <= limit
