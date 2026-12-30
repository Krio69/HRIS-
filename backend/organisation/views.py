from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import EmployeeProfile, User
from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.role_services import has_permission
from organisation.models import Department, Designation
from accounts.scopes import scope_employee_profiles
from organisation.models import SupervisorAssignment
from organisation.serializers import (
    DirectoryEntrySerializer,
    SupervisorAssignmentCreateSerializer,
    SupervisorAssignmentReadSerializer,
)
from organisation.services import add_directory_entry, assign_supervisor


class SupervisorAssignmentsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": (
            "organisation.view",
            "organisation.supervise",
            "organisation.view_department_scope",
            "users.view_own",
        ),
        "POST": "organisation.assign_supervisor",
    }

    def get(self, request):
        employee_profiles = scope_employee_profiles(
            EmployeeProfile.objects.all(),
            request.user,
            own_permission="users.view_own",
            team_permissions=(
                "organisation.supervise",
                "organisation.view_department_scope",
            ),
            all_permission="organisation.view",
        )
        assignments = SupervisorAssignment.objects.select_related(
            "employee__user", "supervisor"
        ).filter(employee__in=employee_profiles)
        return Response(SupervisorAssignmentReadSerializer(assignments, many=True).data)

    def post(self, request):
        serializer = SupervisorAssignmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            assignment = assign_supervisor(actor=request.user, **serializer.validated_data)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            SupervisorAssignmentReadSerializer(assignment).data,
            status=status.HTTP_201_CREATED,
        )


class DirectoryEntryCreateView(APIView):
    """Base view for adding one named entry to an organisation list."""

    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    model = None

    def post(self, request):
        serializer = DirectoryEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            entry = add_directory_entry(
                actor=request.user,
                model=self.model,
                permission=self.required_permission,
                name=serializer.validated_data["name"],
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"id": entry.pk, "name": entry.name}, status=status.HTTP_201_CREATED)


class DepartmentsView(DirectoryEntryCreateView):
    model = Department
    required_permission = "organisation.manage_departments"


class DesignationsView(DirectoryEntryCreateView):
    model = Designation
    required_permission = "organisation.manage_designations"


class OrganisationDirectoryView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "users.create"

    def get(self, request):
        supervisors = [
            user
            for user in User.objects.filter(is_active=True).order_by(
                "last_name", "first_name", "username"
            )
            if has_permission(user, "organisation.supervise")
        ]
        return Response({
            "departments": list(
                Department.objects.filter(is_active=True).values("id", "name")
            ),
            "designations": list(
                Designation.objects.filter(is_active=True).values("id", "name")
            ),
            "supervisors": [
                {
                    "id": supervisor.pk,
                    "name": supervisor.get_full_name() or supervisor.username,
                }
                for supervisor in supervisors
            ],
        })
