import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from accounts.models import User
from accounts.permission_codes import PERMISSION_CODENAMES
from accounts.services import create_employee_user
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent


@pytest.mark.django_db
def test_admin_creation_returns_unique_username_and_one_time_password():
    admin = create_test_user(
        username="admin",
        password="admin-password-123",
        role=User.Role.ADMIN,
    )
    admin.groups.add(Group.objects.get(name="HR Administrator"))

    first_user, first_password = create_employee_user(
        actor=admin,
        first_name="Sam",
        last_name="Lee",
        email=" SAM.LEE@EXAMPLE.TEST ",
        role=User.Role.INTERN,
    )
    second_user, second_password = create_employee_user(
        actor=admin,
        first_name="Sam",
        last_name="Lee",
        email="sam.lee2@example.test",
        role=User.Role.INTERN,
    )

    assert first_user.username == "sam.lee@example.test"
    assert second_user.username == "sam.lee2@example.test"
    assert first_user.check_password(first_password)
    assert second_user.check_password(second_password)
    assert first_user.must_change_password is True
    assert first_user.employee_profile.employee_type == "intern"
    assert first_user.groups.filter(name="Employee").exists()
    assert AuditEvent.objects.filter(action="account.created").count() == 2


@pytest.mark.django_db
def test_username_cannot_be_changed_after_creation():
    user = create_test_user(username="fixed.username", password="test-password-123")
    user.username = "new.username"

    with pytest.raises(ValidationError, match="Usernames cannot be changed"):
        user.save()


@pytest.mark.django_db
def test_superuser_bootstrap_uses_hris_admin_role():
    user = User.objects.create_superuser(
        username="initial-admin",
        email="admin@example.test",
        password="admin-password-123",
    )

    assert user.role == User.Role.ADMIN
    assert user.groups.filter(name="Super User").exists()
    assert user.is_superuser is True


@pytest.mark.django_db
def test_employee_creation_maps_attendance_flag_to_django_permission():
    admin = User.objects.create_superuser(
        username="attendance-admin",
        email="attendance-admin@example.test",
        password="admin-password-123",
    )

    employee, _ = create_employee_user(
        actor=admin,
        first_name="Pat",
        last_name="Taylor",
        email="pat.taylor@example.test",
        role=User.Role.INTERN,
        can_manage_attendance=True,
    )

    codename = PERMISSION_CODENAMES["attendance.manage"]
    assert employee.user_permissions.filter(codename=codename).exists()
    assert employee.has_perm(f"accounts.{codename}")
