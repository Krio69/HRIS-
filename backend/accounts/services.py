import secrets

from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError, Q
from django.db import transaction
from django.utils import timezone

from accounts.email_utils import normalize_organization_email
from accounts.models import EmployeeProfile, PasswordResetOTP, User
from accounts.permission_codes import PERMISSION_CODENAMES
from accounts.recovery_services import send_email_verification
from accounts.role_services import require_permission, set_user_groups
from audit.services import record_event
from notifications.models import NotificationPreference
from organisation.models import Department, Designation, SupervisorAssignment
from organisation.services import assign_supervisor
from presence.models import PresenceSession


def _release_deleted_account_email(*, actor: User, email: str) -> None:
    """Free an email held by a deleted account, leaving its records in place."""
    holders = User.objects.select_for_update().filter(
        Q(email__iexact=email) | Q(username__iexact=email),
        deleted_at__isnull=False,
    )
    for holder in holders:
        changes = {}
        if holder.email.lower() == email.lower():
            changes.update(email="", email_verified=False)
        if holder.username.lower() == email.lower():
            changes["username"] = f"deleted-{holder.pk}"
        # save() keeps usernames immutable for accounts in use, so update directly.
        User.objects.filter(pk=holder.pk).update(**changes)
        record_event(
            actor=actor,
            action="account.email_released",
            subject=holder,
            details={"email": email},
        )


@transaction.atomic
def create_employee_user(
    *,
    actor: User,
    first_name: str,
    last_name: str,
    email: str,
    role: str = User.Role.INTERN,
    can_manage_attendance: bool = False,
    employee_type: str | None = None,
    groups=None,
    department: Department | None = None,
    designation: Designation | None = None,
    supervisor: User | None = None,
) -> tuple[User, str]:
    """Create an organization-email account and return its one-time password once."""
    require_permission(actor, "users.create")
    if can_manage_attendance and not actor.is_superuser:
        raise PermissionDenied("Only a platform superuser can grant individual attendance access.")
    normalized_email = normalize_organization_email(email)
    _release_deleted_account_email(actor=actor, email=normalized_email)
    if User.objects.filter(email__iexact=normalized_email).exists():
        raise ValidationError({"email": "An account with this organization email already exists."})
    if User.objects.filter(username__iexact=normalized_email).exists():
        raise ValidationError({"email": "This organization email is already used as a login username."})
    one_time_password = secrets.token_urlsafe(15)
    if employee_type is None and role in (User.Role.INTERN, User.Role.ELUCIDATOR):
        employee_type = role
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                username=normalized_email,
                first_name=first_name,
                last_name=last_name,
                email=normalized_email,
                role=role,
                can_manage_attendance=can_manage_attendance,
                must_change_password=True,
                password=one_time_password,
            )
    except IntegrityError as error:
        raise ValidationError({"email": "An account with this organization email already exists."}) from error
    profile = EmployeeProfile.objects.create(
        user=user,
        employee_type=employee_type,
        department=department,
        designation=designation,
    )
    from django.contrib.auth.models import Group

    employee_group = Group.objects.get(name="Employee")
    groups = {*groups, employee_group} if groups is not None else {employee_group}
    if can_manage_attendance:
        content_type = ContentType.objects.get_for_model(User)
        permission = Permission.objects.get(
            content_type=content_type,
            codename=PERMISSION_CODENAMES["attendance.manage"],
        )
        user.user_permissions.add(permission)
    set_user_groups(actor=actor, target=user, groups=set(groups))
    if supervisor is not None:
        assign_supervisor(
            actor=actor,
            employee=profile,
            supervisor=supervisor,
            valid_from=timezone.localdate(),
        )
    record_event(
        actor=actor,
        action="account.created",
        subject=user,
        details={
            "username": normalized_email,
            "role": role,
            "employee_type": employee_type,
            "groups": sorted(user.groups.values_list("name", flat=True)),
            "can_manage_attendance": can_manage_attendance,
        },
    )
    return user, one_time_password


def resend_user_verification_email(*, actor: User, target: User) -> bool:
    """Resend an account verification message with an audit event and no token exposure."""
    require_permission(actor, "users.update")
    if target.email_verified:
        raise ValidationError("This organization email is already verified.")
    if not target.email:
        raise ValidationError("This account has no organization email address.")
    sent = send_email_verification(target)
    record_event(
        actor=actor,
        action="account.email_verification_resent",
        subject=target,
        details={"delivery_succeeded": sent},
    )
    return sent


@transaction.atomic
def set_user_active(*, actor: User, target: User, is_active: bool) -> User:
    """Activate or deactivate an account without deleting its history."""
    require_permission(actor, "users.deactivate")
    if target.is_active == is_active:
        return target
    if target.is_superuser and not actor.is_superuser:
        raise PermissionDenied("Only a platform superuser can change a system administrator's status.")
    if target.is_superuser and target.is_active and not is_active:
        active_superusers = list(
            User.objects.select_for_update().filter(
                is_active=True,
                is_superuser=True,
            ).values_list("pk", flat=True)
        )
        if len(active_superusers) <= 1:
            raise ValidationError("The last active system administrator cannot be deactivated.")
    target.is_active = is_active
    target.save(update_fields=["is_active"])
    record_event(
        actor=actor,
        action="account.activated" if is_active else "account.deactivated",
        subject=target,
        details={},
    )
    return target


def _erase_unused_account(*, actor: User, target: User) -> bool:
    """Permanently remove an account with no history, or change nothing."""
    # Django admin log entries cascade, so they must be checked explicitly.
    if target.logentry_set.exists():
        return False
    try:
        with transaction.atomic():
            # Only setup data goes with the account. Every other relation is
            # PROTECT, so any real record stops the deletion and rolls it back.
            SupervisorAssignment.objects.filter(employee__user=target).delete()
            NotificationPreference.objects.filter(user=target).delete()
            PasswordResetOTP.objects.filter(user=target).delete()
            EmployeeProfile.objects.filter(user=target).delete()
            record_event(
                actor=actor,
                action="account.deleted",
                subject=target,
                details={
                    "username": target.username,
                    "name": target.get_full_name(),
                    "records_kept": False,
                },
            )
            target.delete()
    except ProtectedError:
        return False
    return True


@transaction.atomic
def delete_user(*, actor: User, target: User) -> None:
    """Delete an account, keeping the account row when it has any history."""
    require_permission(actor, "users.deactivate")
    if actor.pk == target.pk:
        raise ValidationError("You cannot delete your own account.")
    if target.is_superuser and not actor.is_superuser:
        raise PermissionDenied("Only a platform superuser can delete a system administrator.")
    if _erase_unused_account(actor=actor, target=target):
        return

    # Read again: the rolled-back attempt may have altered the instance.
    target = User.objects.select_for_update().get(pk=target.pk)
    now = timezone.now()
    for session in PresenceSession.objects.filter(user=target, checked_out_at__isnull=True):
        session.checked_out_at = max(now, session.checked_in_at)
        session.save(update_fields=["checked_out_at"])
    target.is_active = False
    target.deleted_at = now
    target.save(update_fields=["is_active", "deleted_at"])
    record_event(
        actor=actor,
        action="account.deleted",
        subject=target,
        details={
            "username": target.username,
            "name": target.get_full_name(),
            "records_kept": True,
        },
    )


@transaction.atomic
def change_user_password(*, user: User, current_password: str, new_password: str) -> User:
    """Validate and update a user's password, clearing the first-login requirement."""
    if not user.check_password(current_password):
        raise ValidationError("Current password is incorrect.")
    validate_password(new_password, user)
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])
    record_event(
        actor=user,
        action="account.password_changed",
        subject=user,
        details={},
    )
    return user


@transaction.atomic
def admin_reset_user_password(*, actor: User, target: User) -> str:
    """Issue a one-time password and require the target to change it at sign-in."""
    require_permission(actor, "users.reset_password")
    if actor.pk == target.pk:
        raise PermissionDenied("Use password recovery to reset your own password.")
    if target.is_superuser and not actor.is_superuser:
        raise PermissionDenied("Only a platform superuser can reset a system administrator password.")
    temporary_password = secrets.token_urlsafe(18)
    validate_password(temporary_password, target)
    target.set_password(temporary_password)
    target.must_change_password = True
    target.save(update_fields=["password", "must_change_password"])
    record_event(
        actor=actor,
        action="account.password_reset_by_admin",
        subject=target,
        details={"must_change_password": True},
    )
    return temporary_password
