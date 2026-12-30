from rest_framework import serializers

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission
from organisation.models import SupervisorAssignment


class DirectoryEntrySerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)


class SupervisorAssignmentReadSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.get_full_name", read_only=True)
    employee_username = serializers.CharField(source="employee.user.username", read_only=True)
    supervisor_name = serializers.CharField(source="supervisor.get_full_name", read_only=True)
    supervisor_username = serializers.CharField(source="supervisor.username", read_only=True)

    class Meta:
        model = SupervisorAssignment
        fields = (
            "id",
            "employee",
            "employee_name",
            "employee_username",
            "supervisor",
            "supervisor_name",
            "supervisor_username",
            "valid_from",
            "valid_to",
        )


class SupervisorAssignmentCreateSerializer(serializers.Serializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee",
        queryset=EmployeeProfile.objects.select_related("user").filter(user__is_active=True),
    )
    supervisor_id = serializers.PrimaryKeyRelatedField(
        source="supervisor",
        queryset=User.objects.filter(is_active=True),
    )
    valid_from = serializers.DateField()

    def validate_supervisor_id(self, supervisor):
        if not has_permission(supervisor, "organisation.supervise"):
            raise serializers.ValidationError("The selected user is not an active supervisor.")
        return supervisor
