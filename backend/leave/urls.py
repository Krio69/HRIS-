from django.urls import path

from leave.views import (
    LeaveRequestCancelView,
    LeaveRequestDecisionView,
    LeaveRequestDetailView,
    LeaveRequestsView,
    LeaveTypesView,
)

urlpatterns = [
    path("types/", LeaveTypesView.as_view(), name="leave-types"),
    path("requests/", LeaveRequestsView.as_view(), name="leave-requests"),
    path(
        "requests/<int:request_id>/",
        LeaveRequestDetailView.as_view(),
        name="leave-request-detail",
    ),
    path(
        "requests/<int:request_id>/cancel/",
        LeaveRequestCancelView.as_view(),
        name="leave-request-cancel",
    ),
    path(
        "requests/<int:request_id>/decision/",
        LeaveRequestDecisionView.as_view(),
        name="leave-request-decision",
    ),
]
