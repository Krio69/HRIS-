from rest_framework.permissions import BasePermission

from accounts.role_services import has_permission


class IsAdminRole(BasePermission):
    message = "Only an administrator can perform this action."

    def has_permission(self, request, view) -> bool:
        return has_permission(request.user, "users.view")


class IsSupervisorOrAdmin(BasePermission):
    message = "Only a supervisor or administrator can perform this action."

    def has_permission(self, request, view) -> bool:
        return (
            has_permission(request.user, "organisation.supervise")
            or has_permission(request.user, "organisation.assign_supervisor")
        )


class CanManageAttendance(BasePermission):
    message = "You do not have permission to manage attendance."

    def has_permission(self, request, view) -> bool:
        return has_permission(request.user, "attendance.manage")


class HasRequiredPermission(BasePermission):
    message = "You do not have permission to perform this action."

    def has_permission(self, request, view) -> bool:
        permission_by_method = getattr(view, "permission_by_method", {})
        permission_code = permission_by_method.get(request.method)
        if permission_code is None:
            permission_code = getattr(view, "required_permission", None)
        if isinstance(permission_code, str):
            permission_codes = (permission_code,)
        else:
            permission_codes = tuple(permission_code or ())
        return any(has_permission(request.user, code) for code in permission_codes)


class HasCompletedInitialPasswordChange(BasePermission):
    message = "Change your one-time password before continuing."

    def has_permission(self, request, view) -> bool:
        return bool(request.user.is_authenticated and not request.user.must_change_password)
