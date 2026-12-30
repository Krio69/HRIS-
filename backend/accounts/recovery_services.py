import binascii
import hashlib
import hmac
import logging
import secrets
import smtplib
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.utils.encoding import force_bytes, force_str
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from accounts.email_utils import normalize_organization_email
from accounts.models import PasswordResetOTP
from accounts.tokens import email_verification_token
from audit.services import record_event

logger = logging.getLogger(__name__)
User = get_user_model()
OTP_LIFETIME = timedelta(minutes=5)
OTP_RESEND_COOLDOWN = timedelta(seconds=60)
OTP_MAX_ATTEMPTS = 5
OTP_GENERIC_ERROR = "The recovery code is invalid, expired, or has already been used."


def _encoded_user_id(user) -> str:
    return urlsafe_base64_encode(force_bytes(user.pk))


def _decode_user_id(uid: str, *, lock: bool = False):
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        queryset = User.objects.filter(pk=user_id)
        if lock:
            queryset = queryset.select_for_update()
        return queryset.first()
    except (ValueError, TypeError, OverflowError, UnicodeDecodeError, binascii.Error):
        return None


def _frontend_link(path: str, uid: str, token: str) -> str:
    base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    query = urlencode({"uid": uid, "token": token})
    return f"{base_url}/{path}?{query}"


def _otp_digest(*, otp_id: int, salt: str, otp: str) -> str:
    message = f"password-reset:{otp_id}:{salt}:{otp}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()


@transaction.atomic
def send_password_reset_otp(email: str) -> bool:
    """Issue a hashed, expiring email OTP for one active verified account."""
    try:
        normalized_email = normalize_organization_email(email)
    except ValidationError:
        return False

    user = User.objects.select_for_update().filter(
        email=normalized_email,
        email_verified=True,
        is_active=True,
    ).first()
    if user is None:
        return False

    now = timezone.now()
    if PasswordResetOTP.objects.filter(
        user=user,
        created_at__gt=now - OTP_RESEND_COOLDOWN,
    ).exists():
        return False

    PasswordResetOTP.objects.filter(
        user=user,
        consumed_at__isnull=True,
        invalidated_at__isnull=True,
    ).update(invalidated_at=now)

    otp = f"{secrets.randbelow(1_000_000):06d}"
    salt = secrets.token_hex(16)
    record = PasswordResetOTP.objects.create(
        user=user,
        otp_digest="",
        salt=salt,
        expires_at=now + OTP_LIFETIME,
    )
    record.otp_digest = _otp_digest(otp_id=record.pk, salt=salt, otp=otp)
    record.save(update_fields=["otp_digest"])

    try:
        send_mail(
            subject="Your HRIS password recovery code",
            message=(
                f"Your HRIS password recovery code is {otp}.\n\n"
                "The code expires in 5 minutes and can be used once. "
                "If you did not request it, you can ignore this email."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except (OSError, smtplib.SMTPException):
        record.invalidated_at = timezone.now()
        record.save(update_fields=["invalidated_at"])
        logger.error("Could not deliver an HRIS password recovery message.")
        return False
    return True


def send_email_verification(user) -> bool:
    """Send a verification link to the signed-in user's current email address."""
    if not user.email or user.email_verified or not user.is_active:
        return False
    token = email_verification_token.make_token(user)
    link = _frontend_link("verify-email", _encoded_user_id(user), token)
    try:
        send_mail(
            subject="Verify your HRIS email address",
            message=(
                "Confirm that this email address belongs to you by opening the link below.\n\n"
                f"{link}"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except (OSError, smtplib.SMTPException):
        logger.error("Could not deliver an HRIS email verification message.")
        return False
    return True


def complete_password_reset_otp(*, email: str, otp: str, new_password: str):
    """Verify a one-time email code and reset the password in the same transaction."""
    try:
        normalized_email = normalize_organization_email(email)
    except ValidationError as error:
        raise ValidationError(OTP_GENERIC_ERROR) from error

    invalid_code = False
    with transaction.atomic():
        user = User.objects.select_for_update().filter(
            email=normalized_email,
            email_verified=True,
            is_active=True,
        ).first()
        if user is None:
            raise ValidationError(OTP_GENERIC_ERROR)

        record = PasswordResetOTP.objects.select_for_update().filter(
            user=user,
            consumed_at__isnull=True,
            invalidated_at__isnull=True,
        ).first()
        now = timezone.now()
        if (
            record is None
            or record.expires_at <= now
            or record.attempts >= OTP_MAX_ATTEMPTS
            or len(otp) != 6
            or not otp.isdigit()
        ):
            raise ValidationError(OTP_GENERIC_ERROR)

        expected_digest = _otp_digest(otp_id=record.pk, salt=record.salt, otp=otp)
        if not hmac.compare_digest(record.otp_digest, expected_digest):
            record.attempts += 1
            record.save(update_fields=["attempts"])
            invalid_code = True
        else:
            validate_password(new_password, user)
            user.set_password(new_password)
            user.must_change_password = False
            user.save(update_fields=["password", "must_change_password"])
            record.consumed_at = now
            record.save(update_fields=["consumed_at"])
            record_event(
                actor=None,
                action="account.password_reset_by_user",
                subject=user,
                details={},
            )
    if invalid_code:
        raise ValidationError(OTP_GENERIC_ERROR)
    return user


@transaction.atomic
def complete_email_verification(*, uid: str, token: str):
    """Verify an email once using an expiring signed token."""
    user = _decode_user_id(uid, lock=True)
    if not user or not user.is_active or user.email_verified:
        raise ValidationError("This verification link is invalid or has expired.")
    if not email_verification_token.check_token(user, token):
        raise ValidationError("This verification link is invalid or has expired.")
    if User.objects.filter(email__iexact=user.email, email_verified=True).exclude(pk=user.pk).exists():
        raise ValidationError("This email address is already verified for another account.")
    user.email_verified = True
    user.save(update_fields=["email_verified"])
    record_event(
        actor=user,
        action="account.email_verified",
        subject=user,
        details={},
    )
    return user
