from django.urls import path
from django.views.decorators.csrf import csrf_protect

from accounts import auth_views
from accounts.recovery_views import (
    EmailVerificationConfirmView,
    EmailVerificationRequestView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
)

urlpatterns = [
    path("csrf/", auth_views.csrf_token, name="csrf-token"),
    path("login/", auth_views.session_login, name="session-login"),
    path("logout/", auth_views.session_logout, name="session-logout"),
    path("me/", auth_views.current_session, name="current-session"),
    path("change-password/", auth_views.change_password, name="change-password"),
    path(
        "password-reset/request/",
        csrf_protect(PasswordResetRequestView.as_view()),
        name="password-reset-request",
    ),
    path(
        "password-reset/confirm/",
        csrf_protect(PasswordResetConfirmView.as_view()),
        name="password-reset-confirm",
    ),
    path(
        "email-verification/request/",
        csrf_protect(EmailVerificationRequestView.as_view()),
        name="email-verification-request",
    ),
    path(
        "email-verification/confirm/",
        csrf_protect(EmailVerificationConfirmView.as_view()),
        name="email-verification-confirm",
    ),
]
