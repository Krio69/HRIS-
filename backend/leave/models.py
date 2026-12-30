from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class LeaveType(models.Model):
    code = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if self.pk:
            original_code = type(self).objects.filter(pk=self.pk).values_list(
                "code", flat=True
            ).first()
            if original_code and self.code != original_code:
                raise ValidationError("Leave type codes cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Leave types cannot be deleted; deactivate them instead.")

    def __str__(self) -> str:
        return self.name


class LeaveApplication(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="leave_applications",
    )
    leave_type = models.ForeignKey(
        LeaveType,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(max_length=2000)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
    )
    decision_reason = models.TextField(max_length=2000, blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="decided_leave_applications",
        null=True,
        blank=True,
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="leave_application_end_on_or_after_start",
            ),
        ]
        indexes = [
            models.Index(fields=["employee", "status", "start_date"]),
            models.Index(fields=["status", "submitted_at"]),
        ]

    def clean(self):
        if self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})
        if self.status == self.Status.REJECTED and not self.decision_reason.strip():
            raise ValidationError(
                {"decision_reason": "A reason is required when rejecting leave."}
            )

    def delete(self, *args, **kwargs):
        raise ValidationError("Leave requests cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.employee} · {self.leave_type} · {self.start_date}"


class LeaveDecision(models.Model):
    class Decision(models.TextChoices):
        APPROVED = LeaveApplication.Status.APPROVED, "Approved"
        REJECTED = LeaveApplication.Status.REJECTED, "Rejected"

    application = models.ForeignKey(
        LeaveApplication,
        on_delete=models.PROTECT,
        related_name="decisions",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="leave_decisions",
    )
    decision = models.CharField(max_length=12, choices=Decision.choices)
    reason = models.TextField(max_length=2000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["application"],
                name="one_decision_per_leave_application",
            ),
        ]

    def clean(self):
        if self.decision == self.Decision.REJECTED and not self.reason.strip():
            raise ValidationError({"reason": "A reason is required when rejecting leave."})

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Leave decisions are append-only.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Leave decisions are append-only.")

    def __str__(self) -> str:
        return f"{self.decision} leave request {self.application_id}"
