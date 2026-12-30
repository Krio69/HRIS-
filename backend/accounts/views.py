from django.core.exceptions import PermissionDenied, ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.serializers import (
    UserCreateSerializer,
    UserGroupsSerializer,
    UserReadSerializer,
    UserStatusSerializer,
)
from accounts.recovery_services import send_email_verification
from accounts.services import (
    admin_reset_user_password,
    create_employee_user,
    delete_user,
    resend_user_verification_email,
    set_user_active,
)
from accounts.role_services import set_user_groups


class AdminUsersView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {"GET": "users.view", "POST": "users.create"}

    def get(self, request):
        users = User.objects.filter(deleted_at__isnull=True).select_related("employee_profile").prefetch_related("groups").order_by(
            "last_name", "first_name", "username"
        )
        return Response(UserReadSerializer(users, many=True).data)

    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, one_time_password = create_employee_user(actor=request.user, **serializer.validated_data)
        verification_sent = send_email_verification(user)
        response_data = UserReadSerializer(user).data
        response_data["one_time_password"] = one_time_password
        response_data["email_verification_sent"] = verification_sent
        return Response(response_data, status=status.HTTP_201_CREATED)


class AdminUserDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "users.deactivate"

    def delete(self, request, user_id: int):
        try:
            target = User.objects.get(pk=user_id, deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            delete_user(actor=request.user, target=target)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminUserStatusView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "users.deactivate"

    def patch(self, request, user_id: int):
        serializer = UserStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            target = User.objects.get(pk=user_id, deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            target = set_user_active(
                actor=request.user,
                target=target,
                is_active=serializer.validated_data["is_active"],
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(UserReadSerializer(target).data)


class AdminUserGroupsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "roles.assign"

    def post(self, request, user_id: int):
        serializer = UserGroupsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            target = User.objects.get(pk=user_id, deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        target = set_user_groups(
            actor=request.user,
            target=target,
            groups=set(serializer.validated_data["groups"]),
        )
        return Response(UserReadSerializer(target).data)


class AdminUserPasswordResetView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "users.reset_password"

    def post(self, request, user_id: int):
        try:
            target = User.objects.get(pk=user_id, deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            temporary_password = admin_reset_user_password(actor=request.user, target=target)
        except PermissionDenied as error:
            return Response({"detail": str(error)}, status=status.HTTP_403_FORBIDDEN)
        return Response(
            {
                "username": target.username,
                "temporary_password": temporary_password,
                "must_change_password": True,
            },
            status=status.HTTP_200_OK,
        )


class AdminUserVerificationResendView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "users.update"

    def post(self, request, user_id: int):
        try:
            target = User.objects.get(pk=user_id, deleted_at__isnull=True)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            sent = resend_user_verification_email(actor=request.user, target=target)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        if not sent:
            return Response(
                {"detail": "The verification email could not be delivered. Try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"detail": "A verification email was sent to the organization email address."})
