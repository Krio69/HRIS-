from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.role_services import (
    create_role,
    permission_catalog,
    rename_role,
    role_permission_codes,
    set_role_permissions,
)
from accounts.serializers import RoleCreateSerializer, RolePermissionsSerializer, RoleUpdateSerializer


def _role_payload(role: Group) -> dict:
    return {
        "id": role.pk,
        "name": role.name,
        "permissions": role_permission_codes(role),
        "member_count": role.user_set.count(),
    }


class RolesView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {"GET": "roles.view", "POST": "roles.create"}

    def get(self, request):
        roles = Group.objects.prefetch_related("permissions").annotate(
            role_member_count=Count("user")
        ).order_by("name")
        return Response({
            "roles": [
                {
                    "id": role.pk,
                    "name": role.name,
                    "permissions": role_permission_codes(role),
                    "member_count": role.role_member_count,
                }
                for role in roles
            ],
            "permissions": permission_catalog(),
        })

    def post(self, request):
        serializer = RoleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            role = create_role(actor=request.user, **serializer.validated_data)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return Response(_role_payload(role), status=status.HTTP_201_CREATED)


class RoleDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "roles.update"

    def patch(self, request, role_id: int):
        role = get_object_or_404(Group, pk=role_id)
        serializer = RoleUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            role = rename_role(actor=request.user, role=role, **serializer.validated_data)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return Response(_role_payload(role))


class RolePermissionsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {"GET": "roles.view", "PUT": "roles.manage_permissions"}

    def get(self, request, role_id: int):
        role = get_object_or_404(Group, pk=role_id)
        return Response(_role_payload(role))

    def put(self, request, role_id: int):
        role = get_object_or_404(Group, pk=role_id)
        serializer = RolePermissionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            role = set_role_permissions(
                actor=request.user,
                role=role,
                codes=set(serializer.validated_data["permissions"]),
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return Response(_role_payload(role))
