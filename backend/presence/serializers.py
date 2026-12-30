from rest_framework import serializers

from accounts.models import EmployeeProfile
from presence.models import PresenceSession


class PresenceSessionSerializer(serializers.ModelSerializer):
    is_online = serializers.BooleanField(read_only=True)
    duration_seconds = serializers.SerializerMethodField()

    class Meta:
        model = PresenceSession
        fields = ("id", "is_online", "checked_in_at", "checked_out_at", "duration_seconds")
        read_only_fields = fields

    def get_duration_seconds(self, session) -> int | None:
        return None if session.duration is None else int(session.duration.total_seconds())


class OrganisationPresenceSerializer(PresenceSessionSerializer):
    name = serializers.SerializerMethodField()
    username = serializers.CharField(source="user.username", read_only=True)
    employee_id = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    designation = serializers.SerializerMethodField()
    employee_type = serializers.SerializerMethodField()

    class Meta(PresenceSessionSerializer.Meta):
        fields = (
            *PresenceSessionSerializer.Meta.fields,
            "name",
            "username",
            "employee_id",
            "department",
            "designation",
            "employee_type",
        )
        read_only_fields = fields

    @staticmethod
    def _profile(session) -> EmployeeProfile | None:
        return getattr(session.user, "employee_profile", None)

    def get_name(self, session) -> str:
        return session.user.get_full_name() or session.user.username

    def get_employee_id(self, session) -> int | None:
        profile = self._profile(session)
        return profile.pk if profile else None

    def get_department(self, session) -> str:
        profile = self._profile(session)
        return profile.department.name if profile and profile.department else ""

    def get_designation(self, session) -> str:
        profile = self._profile(session)
        return profile.designation.name if profile and profile.designation else ""

    def get_employee_type(self, session) -> str:
        profile = self._profile(session)
        return (profile.employee_type or "") if profile else ""


class PresenceFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=("online", "checked_out", "all"),
        default="all",
    )
    search = serializers.CharField(required=False, allow_blank=True, max_length=150, default="")
    department = serializers.IntegerField(required=False, min_value=1)
    employee_type = serializers.ChoiceField(
        choices=EmployeeProfile.EmployeeType.choices,
        required=False,
    )
    date = serializers.DateField(required=False)
    page = serializers.IntegerField(required=False, min_value=1, default=1)
