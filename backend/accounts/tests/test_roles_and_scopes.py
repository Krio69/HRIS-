from datetime import timedelta

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile, User
from accounts.role_services import create_role, set_role_permissions, set_user_groups
from accounts.scopes import scope_employee_profiles
from accounts.services import set_user_active
from accounts.tests.factories import create_test_user
from organisation.models import Department, SupervisorAssignment


@pytest.mark.django_db
def test_groups_can_be_granted_and_revoked_by_a_platform_superuser():
    platform_admin = User.objects.create_superuser(
        username="platform-admin",
        email="platform@example.test",
        password="test-password-123",
    )
    employee = create_test_user(username="employee", password="test-password-123")
    employee_group = Group.objects.get(name="Employee")

    set_role_permissions(actor=platform_admin, role=employee_group, codes={"tasks.create"})
    set_user_groups(actor=platform_admin, target=employee, groups={employee_group})
    assert employee.has_perm("accounts.tasks_create")

    set_role_permissions(actor=platform_admin, role=employee_group, codes=set())
    employee = User.objects.get(pk=employee.pk)
    assert not employee.has_perm("accounts.tasks_create")


@pytest.mark.django_db
def test_platform_superuser_can_create_a_database_backed_role():
    platform_admin = User.objects.create_superuser(
        username="role-creator",
        email="role-creator@example.test",
        password="test-password-123",
    )

    role = create_role(actor=platform_admin, name="Project Coordinator")

    assert Group.objects.filter(pk=role.pk, name="Project Coordinator").exists()


@pytest.mark.django_db
def test_role_api_lists_dynamic_groups_and_permission_catalogue():
    platform_admin = User.objects.create_superuser(
        username="role-api-admin",
        email="role-api-admin@example.test",
        password="test-password-123",
        must_change_password=False,
    )
    client = APIClient()
    client.force_authenticate(user=platform_admin)

    response = client.get("/api/accounts/roles/")

    assert response.status_code == 200
    assert "Employee" in {role["name"] for role in response.json()["roles"]}
    assert "attendance.manage" in {permission["code"] for permission in response.json()["permissions"]}


@pytest.mark.django_db
def test_hr_admin_can_assign_operational_groups_but_not_privileged_groups():
    hr_admin = create_test_user(username="hr-admin", password="test-password-123")
    hr_admin.groups.add(Group.objects.get(name="HR Administrator"))
    target = create_test_user(username="target", password="test-password-123")

    operational = Group.objects.get(name="Supervisor")
    set_user_groups(actor=hr_admin, target=target, groups={operational})
    assert target.groups.filter(name="Supervisor").exists()

    for privileged_name in ("HR Administrator", "Super User"):
        privileged = Group.objects.get(name=privileged_name)
        with pytest.raises(PermissionDenied):
            set_user_groups(actor=hr_admin, target=target, groups={operational, privileged})

    with pytest.raises(PermissionDenied):
        set_user_groups(actor=hr_admin, target=hr_admin, groups={operational})


@pytest.mark.django_db
def test_hr_admin_cannot_assign_operational_group_after_it_receives_sensitive_grant():
    hr_admin = create_test_user(username="hr-admin-sensitive", password="test-password-123")
    hr_admin.groups.add(Group.objects.get(name="HR Administrator"))
    target = create_test_user(username="target-sensitive", password="test-password-123")
    employee_group = Group.objects.get(name="Employee")
    sensitive_permission = Permission.objects.get(
        content_type__app_label="accounts",
        codename="users_create",
    )
    employee_group.permissions.add(sensitive_permission)

    with pytest.raises(PermissionDenied, match="operational access policy"):
        set_user_groups(actor=hr_admin, target=target, groups={employee_group})


@pytest.mark.django_db
def test_hr_admin_cannot_manage_role_permissions_or_system_configuration():
    hr_admin = create_test_user(
        username="hr-admin",
        password="test-password-123",
        must_change_password=False,
    )
    hr_admin.groups.add(Group.objects.get(name="HR Administrator"))
    role = Group.objects.get(name="Employee")

    with pytest.raises(PermissionDenied):
        set_role_permissions(actor=hr_admin, role=role, codes={"users.view"})

    client = APIClient()
    client.force_authenticate(user=hr_admin)
    response = client.put(
        f"/api/accounts/roles/{role.pk}/permissions/",
        {"permissions": ["users.view"]},
        format="json",
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_supervisors_only_see_currently_assigned_employee_profiles():
    supervisor = create_test_user(username="supervisor", password="test-password-123")
    supervisor.groups.add(Group.objects.get(name="Supervisor"))
    assigned = create_test_user(username="assigned", password="test-password-123")
    unassigned = create_test_user(username="unassigned", password="test-password-123")
    assigned_profile = EmployeeProfile.objects.create(user=assigned)
    unassigned_profile = EmployeeProfile.objects.create(user=unassigned)
    SupervisorAssignment.objects.create(
        employee=assigned_profile,
        supervisor=supervisor,
        valid_from=timezone.localdate() - timedelta(days=5),
    )
    visible = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        supervisor,
        team_permissions=("tasks.view_team",),
    )

    assert list(visible) == [assigned_profile]
    assert unassigned_profile not in visible


@pytest.mark.django_db
def test_supervisor_assignment_api_returns_only_authorized_employee_scope():
    supervisor = create_test_user(
        username="api-supervisor",
        password="test-password-123",
        must_change_password=False,
    )
    supervisor.groups.add(Group.objects.get(name="Supervisor"))
    assigned = create_test_user(username="assigned-api", password="test-password-123")
    not_assigned = create_test_user(username="not-assigned-api", password="test-password-123")
    assigned_profile = EmployeeProfile.objects.create(user=assigned)
    not_assigned_profile = EmployeeProfile.objects.create(user=not_assigned)
    today = timezone.localdate()
    SupervisorAssignment.objects.create(
        employee=assigned_profile,
        supervisor=supervisor,
        valid_from=today - timedelta(days=1),
    )
    other_supervisor = create_test_user(username="other-supervisor", password="test-password-123")
    other_supervisor.groups.add(Group.objects.get(name="Supervisor"))
    SupervisorAssignment.objects.create(
        employee=not_assigned_profile,
        supervisor=other_supervisor,
        valid_from=today - timedelta(days=1),
    )

    client = APIClient()
    client.force_authenticate(user=supervisor)
    response = client.get("/api/organisation/supervisor-assignments/")

    assert response.status_code == 200
    assert [row["employee"] for row in response.json()] == [assigned_profile.pk]


@pytest.mark.django_db
def test_employee_and_department_head_scopes_do_not_leak_other_departments():
    department_one = Department.objects.create(name="Department One")
    department_two = Department.objects.create(name="Department Two")
    head = create_test_user(username="head", password="test-password-123")
    head.groups.add(Group.objects.get(name="Department Head"))
    EmployeeProfile.objects.create(user=head, department=department_one)
    same_department = EmployeeProfile.objects.create(
        user=create_test_user(username="same-dept", password="test-password-123"),
        department=department_one,
    )
    other_department = EmployeeProfile.objects.create(
        user=create_test_user(username="other-dept", password="test-password-123"),
        department=department_two,
    )
    department_scope = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        head,
        team_permissions=("tasks.view_team",),
    )
    assert same_department in department_scope
    assert other_department not in department_scope

    employee = create_test_user(
        username="employee",
        password="test-password-123",
        must_change_password=False,
    )
    employee.groups.add(Group.objects.get(name="Employee"))
    own_profile = EmployeeProfile.objects.create(user=employee)
    other_profile = EmployeeProfile.objects.create(
        user=create_test_user(username="other-employee", password="test-password-123")
    )
    own_scope = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        employee,
        own_permission="users.view_own",
    )
    assert list(own_scope) == [own_profile]
    assert other_profile not in own_scope


@pytest.mark.django_db
def test_last_active_django_superuser_cannot_be_deactivated():
    platform_admin = User.objects.create_superuser(
        username="last-platform-admin",
        email="last@example.test",
        password="test-password-123",
    )
    hr_admin = create_test_user(username="hr-admin", password="test-password-123")
    hr_admin.groups.add(Group.objects.get(name="HR Administrator"))

    with pytest.raises(ValidationError, match="last active system administrator"):
        set_user_active(actor=platform_admin, target=platform_admin, is_active=False)
    with pytest.raises(ValidationError, match="last active system administrator"):
        platform_admin.is_superuser = False
        platform_admin.save(update_fields=["is_superuser"])


@pytest.mark.django_db
def test_hr_admin_cannot_deactivate_platform_admin_even_when_another_exists():
    platform_admin = User.objects.create_superuser(
        username="platform-admin-one",
        email="platform-one@example.test",
        password="test-password-123",
    )
    User.objects.create_superuser(
        username="platform-admin-two",
        email="platform-two@example.test",
        password="test-password-123",
    )
    hr_admin = create_test_user(username="hr-admin-other", password="test-password-123")
    hr_admin.groups.add(Group.objects.get(name="HR Administrator"))

    with pytest.raises(PermissionDenied, match="Only a platform superuser"):
        set_user_active(actor=hr_admin, target=platform_admin, is_active=False)


@pytest.mark.django_db
def test_unauthorized_account_api_requests_are_rejected():
    client = APIClient()
    assert client.get("/api/accounts/users/").status_code in (401, 403)

    employee = create_test_user(username="employee", password="test-password-123")
    client.force_authenticate(user=employee)
    assert client.get("/api/accounts/users/").status_code == 403
