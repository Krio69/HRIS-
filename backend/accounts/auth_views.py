import json

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from accounts.permission_codes import DJANGO_PERMISSION_BY_CODE
from accounts.email_utils import normalize_organization_email
from accounts.services import change_user_password
from accounts.throttles import (
    clear_login_failures,
    login_is_rate_limited,
    record_login_failure,
)
from audit.services import record_event

User = get_user_model()


def _user_payload(user) -> dict:
    profile = getattr(user, "employee_profile", None)
    return {
        "id": user.pk,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "role": user.role,
        "can_manage_attendance": user.can_manage_attendance,
        "must_change_password": user.must_change_password,
        "email_verified": user.email_verified,
        "employee_profile_id": profile.pk if profile else None,
        "employee_type": profile.employee_type if profile else None,
        "is_platform_superuser": user.is_superuser,
        "groups": sorted(user.groups.values_list("name", flat=True)),
        "permissions": sorted(
            code
            for code, permission in DJANGO_PERMISSION_BY_CODE.items()
            if user.has_perm(permission)
        ),
    }


def _request_data(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({"csrfToken": get_token(request)})


@require_POST
@csrf_protect
def session_login(request):
    data = _request_data(request)
    if data is None:
        return JsonResponse({"detail": "Request must contain valid JSON."}, status=400)
    username = data.get("username", "")
    password = data.get("password", "")
    if not isinstance(username, str) or not isinstance(password, str):
        return JsonResponse({"detail": "Organization email and password must be text."}, status=400)
    remote_addr = request.META.get("REMOTE_ADDR", "")
    if login_is_rate_limited(username=username, remote_addr=remote_addr):
        return JsonResponse(
            {"detail": "Organization email or password is incorrect."},
            status=429,
        )
    user = authenticate(request, username=username, password=password)
    if user is None and "@" in username:
        try:
            normalized_email = normalize_organization_email(username)
        except ValidationError:
            normalized_email = ""
        if normalized_email:
            login_usernames = [normalized_email]
            legacy_username = User.objects.filter(
                email__iexact=normalized_email,
            ).values_list("username", flat=True).first()
            if legacy_username and legacy_username not in login_usernames:
                login_usernames.append(legacy_username)
            for login_username in login_usernames:
                user = authenticate(request, username=login_username, password=password)
                if user is not None:
                    break
    if user is None:
        record_login_failure(username=username, remote_addr=remote_addr)
        return JsonResponse({"detail": "Organization email or password is incorrect."}, status=401)
    clear_login_failures(username=username, remote_addr=remote_addr)
    login(request, user)
    record_event(
        actor=user,
        action="auth.login_succeeded",
        subject=user,
        details={},
    )
    return JsonResponse({"user": _user_payload(user)})


@require_POST
@csrf_protect
def session_logout(request):
    logout(request)
    return JsonResponse({"detail": "Signed out."})


@require_GET
def current_session(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)
    return JsonResponse({"user": _user_payload(request.user)})


@require_POST
@csrf_protect
def change_password(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)
    data = _request_data(request)
    if data is None:
        return JsonResponse({"detail": "Request must contain valid JSON."}, status=400)
    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")
    if not isinstance(current_password, str) or not isinstance(new_password, str):
        return JsonResponse({"detail": "Passwords must be text."}, status=400)
    try:
        change_user_password(
            user=request.user,
            current_password=current_password,
            new_password=new_password,
        )
    except ValidationError as error:
        return JsonResponse({"detail": list(error.messages)}, status=400)
    update_session_auth_hash(request, request.user)
    return JsonResponse({"user": _user_payload(request.user)})
