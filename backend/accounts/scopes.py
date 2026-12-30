from datetime import date

from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission


def scope_employee_profiles(
    queryset: QuerySet[EmployeeProfile],
    user: User,
    *,
    own_permission: str | None = None,
    team_permissions: tuple[str, ...] = (),
    all_permission: str | None = None,
    as_of: date | None = None,
) -> QuerySet[EmployeeProfile]:
    """Limit employee profiles to the caller's own, supervised, or department scope."""
    if not user.is_authenticated or not user.is_active:
        return queryset.none()
    if all_permission and has_permission(user, all_permission):
        return queryset

    scope = Q(pk__in=[])
    if own_permission and has_permission(user, own_permission):
        scope |= Q(user_id=user.pk)

    if any(has_permission(user, code) for code in team_permissions):
        effective_date = as_of or timezone.localdate()
        if has_permission(user, "organisation.supervise"):
            scope |= Q(
                supervisor_assignments__supervisor=user,
                supervisor_assignments__valid_from__lte=effective_date,
            ) & (
                Q(supervisor_assignments__valid_to__isnull=True)
                | Q(supervisor_assignments__valid_to__gt=effective_date)
            )
        if has_permission(user, "organisation.view_department_scope"):
            profile = getattr(user, "employee_profile", None)
            if profile and profile.department_id:
                scope |= Q(department_id=profile.department_id)

    return queryset.filter(scope).distinct()
