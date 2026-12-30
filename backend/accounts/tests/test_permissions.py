import pytest
from django.contrib.auth.models import AnonymousUser, Group, Permission
from rest_framework.test import APIRequestFactory

from accounts.models import User
from accounts.permission_codes import PERMISSION_CODENAMES
from accounts.permissions import (
    CanManageAttendance,
    HasRequiredPermission,
    IsAdminRole,
    IsSupervisorOrAdmin,
)
from accounts.tests.factories import create_test_user


def _grant_direct_permission(user, code):
    permission = Permission.objects.get(
        content_type__app_label="accounts",
        codename=PERMISSION_CODENAMES[code],
    )
    user.user_permissions.add(permission)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("legacy_role", "group_name", "attendance_flag", "admin_allowed", "supervisor_allowed", "attendance_allowed"),
    [
        (User.Role.INTERN, None, False, False, False, False),
        (User.Role.ELUCIDATOR, None, False, False, False, False),
        (User.Role.SUPERVISOR, "Supervisor", False, False, True, False),
        (User.Role.INTERN, None, True, False, False, True),
        (User.Role.ADMIN, "HR Administrator", False, True, True, True),
    ],
)
def test_role_and_attendance_permission_matrix(
    legacy_role,
    group_name,
    attendance_flag,
    admin_allowed,
    supervisor_allowed,
    attendance_allowed,
):
    user = create_test_user(
        username=f"{legacy_role}-{int(attendance_flag)}-{group_name or 'none'}",
        password="test-password-123",
        role=legacy_role,
    )
    if group_name:
        user.groups.add(Group.objects.get(name=group_name))
    if attendance_flag:
        _grant_direct_permission(user, "attendance.manage")

    request = APIRequestFactory().get("/")
    request.user = user
    assert IsAdminRole().has_permission(request, None) is admin_allowed
    assert IsSupervisorOrAdmin().has_permission(request, None) is supervisor_allowed
    assert CanManageAttendance().has_permission(request, None) is attendance_allowed


@pytest.mark.django_db
def test_anonymous_users_have_no_role_permissions():
    request = APIRequestFactory().get("/")
    request.user = AnonymousUser()
    assert not IsAdminRole().has_permission(request, None)
    assert not IsSupervisorOrAdmin().has_permission(request, None)
    assert not CanManageAttendance().has_permission(request, None)


@pytest.mark.django_db
def test_required_permission_is_selected_by_http_method():
    user = create_test_user(username="viewer", password="test-password-123")
    group = Group.objects.get(name="HR Administrator")
    user.groups.add(group)
    request = APIRequestFactory().get("/")
    request.user = user
    view = type("TestView", (), {"permission_by_method": {"GET": "users.view", "POST": "users.create"}})()

    assert HasRequiredPermission().has_permission(request, view)
    request = APIRequestFactory().post("/")
    request.user = user
    assert HasRequiredPermission().has_permission(request, view)
