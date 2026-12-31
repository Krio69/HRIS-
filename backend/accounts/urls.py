from django.urls import path

from accounts.personal_details_views import (
    EmployeeEmploymentView,
    EmployeeProfileDetailView,
    EmployeeProfileHistoryView,
    EmployeeProfileReviewView,
    EmployeeProfilesView,
    MyPersonalDetailsView,
    ProfileFormOptionsView,
    SubmitMyPersonalDetailsView,
)
from accounts.role_views import RoleDetailView, RolePermissionsView, RolesView
from accounts.views import (
    AdminUserDetailView,
    AdminUserGroupsView,
    AdminUserPasswordResetView,
    AdminUserStatusView,
    AdminUserVerificationResendView,
    AdminUsersView,
)

urlpatterns = [
    path("me/details/", MyPersonalDetailsView.as_view(), name="my-personal-details"),
    path("me/details/options/", ProfileFormOptionsView.as_view(), name="profile-form-options"),
    path("me/details/submit/", SubmitMyPersonalDetailsView.as_view(), name="submit-my-personal-details"),
    path("profiles/", EmployeeProfilesView.as_view(), name="employee-profiles"),
    path("profiles/<int:user_id>/", EmployeeProfileDetailView.as_view(), name="employee-profile-detail"),
    path("profiles/<int:user_id>/history/", EmployeeProfileHistoryView.as_view(), name="employee-profile-history"),
    path("profiles/<int:user_id>/review/", EmployeeProfileReviewView.as_view(), name="employee-profile-review"),
    path("profiles/<int:user_id>/employment/", EmployeeEmploymentView.as_view(), name="employee-profile-employment"),
    path("users/", AdminUsersView.as_view(), name="admin-users"),
    path("users/<int:user_id>/", AdminUserDetailView.as_view(), name="admin-user-detail"),
    path("users/<int:user_id>/status/", AdminUserStatusView.as_view(), name="admin-user-status"),
    path("users/<int:user_id>/groups/", AdminUserGroupsView.as_view(), name="admin-user-groups"),
    path(
        "users/<int:user_id>/resend-verification/",
        AdminUserVerificationResendView.as_view(),
        name="admin-user-resend-verification",
    ),
    path("users/<int:user_id>/reset-password/", AdminUserPasswordResetView.as_view(), name="admin-user-reset-password"),
    path("roles/", RolesView.as_view(), name="roles"),
    path("roles/<int:role_id>/", RoleDetailView.as_view(), name="role-detail"),
    path("roles/<int:role_id>/permissions/", RolePermissionsView.as_view(), name="role-permissions"),
]
