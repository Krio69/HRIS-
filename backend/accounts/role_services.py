from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from accounts.models import User
from accounts.permission_codes import (
    DEFAULT_GROUP_NAMES,
    DJANGO_PERMISSION_BY_CODE,
    HR_ASSIGNABLE_PERMISSION_CODES,
    HR_ASSIGNABLE_GROUPS,
    PERMISSION_CODENAMES,
    django_permission_name,
)
from audit.services import record_event


def has_permission(user: User, code: str) -> bool:
    """Check an HRIS capability using Django's permission backend."""
    return bool(user.is_authenticated and user.has_perm(django_permission_name(code)))


def require_permission(user: User, code: str) -> None:
    """Raise PermissionDenied unless the user has the requested HRIS capability."""
    if not has_permission(user, code):
        raise PermissionDenied(f"Permission required: {code}.")


def _permission_objects(codes: set[str]) -> list[Permission]:
    codename_by_code = {code: PERMISSION_CODENAMES[code] for code in codes}
    content_type = ContentType.objects.get_for_model(User)
    permissions = list(
        Permission.objects.filter(
            content_type=content_type,
            codename__in=codename_by_code.values(),
        )
    )
    found = {permission.codename for permission in permissions}
    missing = set(codename_by_code.values()) - found
    if missing:
        raise ValidationError(f"Unknown permission records: {', '.join(sorted(missing))}.")
    return permissions


def _permission_codes(permissions) -> list[str]:
    code_by_codename = {codename: code for code, codename in PERMISSION_CODENAMES.items()}
    return sorted(
        code_by_codename[permission.codename]
        for permission in permissions
        if permission.codename in code_by_codename
    )


@transaction.atomic
def create_role(*, actor: User, name: str) -> Group:
    """Create an empty database-backed role."""
    require_permission(actor, "roles.create")
    normalized_name = name.strip()
    if not normalized_name:
        raise ValidationError("Role name cannot be blank.")
    if normalized_name in DEFAULT_GROUP_NAMES:
        raise ValidationError("That name is reserved for a default role.")
    if Group.objects.filter(name=normalized_name).exists():
        raise ValidationError("A role with that name already exists.")
    role = Group.objects.create(name=normalized_name)
    record_event(
        actor=actor,
        action="role.created",
        subject=role,
        details={"name": role.name},
    )
    return role


@transaction.atomic
def rename_role(*, actor: User, role: Group, name: str) -> Group:
    """Rename a non-default role without changing its permissions or membership."""
    require_permission(actor, "roles.update")
    if role.name in DEFAULT_GROUP_NAMES:
        raise ValidationError("Default roles cannot be renamed.")
    normalized_name = name.strip()
    if not normalized_name:
        raise ValidationError("Role name cannot be blank.")
    if Group.objects.filter(name=normalized_name).exclude(pk=role.pk).exists():
        raise ValidationError("A role with that name already exists.")
    previous_name = role.name
    role.name = normalized_name
    role.save(update_fields=["name"])
    record_event(
        actor=actor,
        action="role.renamed",
        subject=role,
        details={"old_name": previous_name, "new_name": role.name},
    )
    return role


@transaction.atomic
def set_role_permissions(*, actor: User, role: Group, codes: set[str]) -> Group:
    """Replace a role's grants; only platform superusers may edit permission grants."""
    require_permission(actor, "roles.manage_permissions")
    if not actor.is_superuser:
        raise PermissionDenied("Only a platform superuser can manage role permissions.")
    unknown_codes = codes - set(DJANGO_PERMISSION_BY_CODE)
    if unknown_codes:
        raise ValidationError(f"Unknown permission codes: {', '.join(sorted(unknown_codes))}.")

    account_permissions = role.permissions.filter(content_type__app_label="accounts")
    before = _permission_codes(account_permissions)
    requested_permissions = _permission_objects(codes) if codes else []
    managed_codenames = set(PERMISSION_CODENAMES.values())
    other_permissions = list(
        role.permissions.exclude(
            content_type__app_label="accounts",
            codename__in=managed_codenames,
        )
    )
    role.permissions.set([*other_permissions, *requested_permissions])
    record_event(
        actor=actor,
        action="role.permissions_changed",
        subject=role,
        details={"before": before, "after": sorted(codes)},
    )
    return role


def _validate_group_assignment(actor: User, groups: set[Group]) -> None:
    require_permission(actor, "roles.assign")
    if actor.is_superuser:
        return

    names = {group.name for group in groups}
    if not names.issubset(HR_ASSIGNABLE_GROUPS):
        raise PermissionDenied("HR Administrators may assign only operational roles.")

    allowed_codenames = {
        PERMISSION_CODENAMES[code] for code in HR_ASSIGNABLE_PERMISSION_CODES
    }
    for group in groups:
        assigned_codenames = set(
            group.permissions.filter(content_type__app_label="accounts").values_list(
                "codename", flat=True
            )
        )
        if not assigned_codenames.issubset(allowed_codenames):
            raise PermissionDenied("That role includes permissions outside the operational access policy.")


@transaction.atomic
def set_user_groups(*, actor: User, target: User, groups: set[Group]) -> User:
    """Assign role groups without allowing self-grants or HR privilege escalation."""
    require_permission(actor, "roles.assign")
    if actor.pk == target.pk:
        raise PermissionDenied("You cannot change your own role assignments.")
    target = User.objects.select_for_update().get(pk=target.pk)

    current_groups = set(target.groups.all())
    added_groups = groups - current_groups
    removed_groups = current_groups - groups
    _validate_group_assignment(actor, added_groups | removed_groups)
    if not added_groups and not removed_groups:
        return target

    target.groups.set(groups)
    record_event(
        actor=actor,
        action="account.groups_changed",
        subject=target,
        details={
            "added": sorted(group.name for group in added_groups),
            "removed": sorted(group.name for group in removed_groups),
        },
    )
    return target


def role_permission_codes(role: Group) -> list[str]:
    """Return registered HRIS permission codes assigned to a role."""
    return _permission_codes(role.permissions.filter(content_type__app_label="accounts"))


def permission_catalog() -> list[dict[str, str]]:
    """Return registered stable capability codes and their user-facing labels."""
    permission_by_codename = {
        permission.codename: permission.name
        for permission in _permission_objects(set(DJANGO_PERMISSION_BY_CODE))
    }
    return [
        {"code": code, "label": permission_by_codename[codename]}
        for code, codename in sorted(PERMISSION_CODENAMES.items())
    ]
