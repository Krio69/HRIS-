from django.urls import path

from organisation.views import (
    DepartmentsView,
    DesignationsView,
    OrganisationDirectoryView,
    SupervisorAssignmentsView,
)

urlpatterns = [
    path("directory/", OrganisationDirectoryView.as_view(), name="organisation-directory"),
    path("departments/", DepartmentsView.as_view(), name="organisation-departments"),
    path("designations/", DesignationsView.as_view(), name="organisation-designations"),
    path("supervisor-assignments/", SupervisorAssignmentsView.as_view(), name="supervisor-assignments"),
]
