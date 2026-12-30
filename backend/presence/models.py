from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class PresenceSession(models.Model):
    """One online check-in and its check-out. This is not an attendance record."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="presence_sessions",
    )
    checked_in_at = models.DateTimeField()
    checked_out_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-checked_in_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(checked_out_at__isnull=True),
                name="one_active_presence_session_per_user",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(checked_out_at__isnull=True)
                    | models.Q(checked_out_at__gte=models.F("checked_in_at"))
                ),
                name="presence_checkout_on_or_after_checkin",
            ),
        ]
        indexes = [
            models.Index(fields=["checked_in_at"], name="presence_checked_in_idx"),
            models.Index(fields=["checked_out_at"], name="presence_checked_out_idx"),
        ]

    @property
    def is_online(self) -> bool:
        return self.checked_out_at is None

    @property
    def duration(self) -> timedelta | None:
        """Return the completed session length, or None while still online."""
        if self.checked_out_at is None:
            return None
        return self.checked_out_at - self.checked_in_at

    def delete(self, *args, **kwargs):
        raise ValidationError("Presence history cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.user} - {self.checked_in_at:%Y-%m-%d %H:%M}"
