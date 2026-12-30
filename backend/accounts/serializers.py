from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from accounts.email_utils import normalize_organization_email
from accounts.models import EmployeeProfile, User
from accounts.permission_codes import DJANGO_PERMISSION_BY_CODE
from accounts.role_services import has_permission
from organisation.models import Department, Designation


class UserReadSerializer(serializers.ModelSerializer):
    employee_profile_id = serializers.SerializerMethodField()
    employee_type = serializers.SerializerMethodField()
    groups = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    def get_employee_profile_id(self, user):
        profile = getattr(user, "employee_profile", None)
        return profile.pk if profile else None

    def get_employee_type(self, user):
        profile = getattr(user, "employee_profile", None)
        return profile.employee_type if profile else None

    def get_groups(self, user):
        return sorted(user.groups.values_list("name", flat=True))

    def get_permissions(self, user):
        return sorted(
            code
            for code, permission in DJANGO_PERMISSION_BY_CODE.items()
            if user.has_perm(permission)
        )

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "email_verified",
            "role",
            "can_manage_attendance",
            "is_active",
            "must_change_password",
            "employee_profile_id",
            "employee_type",
            "groups",
            "permissions",
            "is_superuser",
        )


class UserCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=300, required=False, allow_blank=False)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=False)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(max_length=254, required=True, allow_blank=False)
    role = serializers.ChoiceField(choices=User.Role.choices, required=False, default=User.Role.INTERN)
    employee_type = serializers.ChoiceField(
        choices=EmployeeProfile.EmployeeType.choices,
        required=False,
        allow_null=True,
    )
    can_manage_attendance = serializers.BooleanField(required=False, default=False)
    groups = serializers.PrimaryKeyRelatedField(
        queryset=Group.objects.all(),
        many=True,
        required=False,
    )
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    designation = serializers.PrimaryKeyRelatedField(
        queryset=Designation.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    supervisor = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )

    def validate_email(self, value):
        try:
            normalized = normalize_organization_email(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError("Enter a valid organization email address.") from error
        # A deleted account gives up its email when the new account is created.
        current_users = User.objects.filter(deleted_at__isnull=True)
        if current_users.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this organization email already exists.")
        if current_users.filter(username__iexact=normalized).exists():
            raise serializers.ValidationError("This organization email is already used as a login username.")
        return normalized

    def validate(self, attrs):
        full_name = attrs.pop("full_name", None)
        if full_name:
            name_parts = full_name.strip().split()
            if not name_parts:
                raise serializers.ValidationError({"full_name": "Enter the user's full name."})
            attrs["first_name"] = name_parts[0]
            attrs["last_name"] = " ".join(name_parts[1:])
        elif not attrs.get("first_name"):
            raise serializers.ValidationError({"full_name": "Enter the user's full name."})
        attrs.setdefault("last_name", "")

        supervisor = attrs.get("supervisor")
        if supervisor and not has_permission(supervisor, "organisation.supervise"):
            raise serializers.ValidationError(
                {"supervisor": "Choose an active user with supervisor access."}
            )
        return attrs

class UserStatusSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()


class RoleCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)


class RoleUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)


class RolePermissionsSerializer(serializers.Serializer):
    permissions = serializers.ListField(
        child=serializers.ChoiceField(choices=tuple(DJANGO_PERMISSION_BY_CODE)),
        allow_empty=True,
    )


class UserGroupsSerializer(serializers.Serializer):
    groups = serializers.PrimaryKeyRelatedField(
        queryset=Group.objects.all(),
        many=True,
    )
