from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.recovery_serializers import (
    EmailVerificationConfirmSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
)
from accounts.recovery_services import (
    complete_email_verification,
    complete_password_reset_otp,
    send_email_verification,
    send_password_reset_otp,
)
from accounts.throttles import PasswordRecoveryThrottle, allow_email_attempt


GENERIC_RESET_RESPONSE = {
    "detail": (
        "If an eligible account exists, recovery instructions may be sent to its registered "
        "organization email."
    )
}


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordRecoveryThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip()
        if allow_email_attempt(scope="password-reset", email=email, limit=5, period=3600):
            send_password_reset_otp(email)
        return Response(GENERIC_RESET_RESPONSE, status=status.HTTP_202_ACCEPTED)


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordRecoveryThrottle]
    throttle_scope = "password_reset_confirm"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            complete_password_reset_otp(**serializer.validated_data)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return Response({"detail": "Your password has been reset."})


class EmailVerificationRequestView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordRecoveryThrottle]
    throttle_scope = "email_verification"

    def post(self, request):
        user = request.user
        if user.email and allow_email_attempt(
            scope="email-verification",
            email=user.email,
            limit=5,
            period=3600,
        ):
            send_email_verification(user)
        return Response(
            {"detail": "If your account has an unverified email address, a verification link will be sent."},
            status=status.HTTP_202_ACCEPTED,
        )


class EmailVerificationConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordRecoveryThrottle]
    throttle_scope = "email_verification_confirm"

    def post(self, request):
        serializer = EmailVerificationConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = complete_email_verification(**serializer.validated_data)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return Response({"detail": "Your email address has been verified.", "email_verified": user.email_verified})
