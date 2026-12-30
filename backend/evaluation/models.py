from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class EvaluationConfig(models.Model):
    effective_from = models.DateField(unique=True)
    work_plan_weight = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("60"))
    time_commitment_weight = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("20"))
    innovation_weight = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10"))
    teamwork_weight = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10"))
    half_day_leave_factor = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=Decimal("0.5"),
    )
    grade_a_minimum = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("90"))
    grade_b_minimum = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("80"))
    grade_c_minimum = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("70"))
    rounding_precision = models.PositiveSmallIntegerField(default=2)
    weekly_task_limit = models.PositiveSmallIntegerField(default=10)
    employees_can_view_provisional = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(half_day_leave_factor__gte=0)
                    & models.Q(half_day_leave_factor__lte=1)
                    & models.Q(weekly_task_limit__gte=1)
                    & models.Q(rounding_precision__lte=4)
                    & models.Q(grade_a_minimum__lte=100)
                    & models.Q(grade_b_minimum__lte=100)
                    & models.Q(grade_c_minimum__lte=100)
                ),
                name="evaluation_config_ranges_valid",
            ),
        ]

    def clean(self) -> None:
        weights = (
            self.work_plan_weight,
            self.time_commitment_weight,
            self.innovation_weight,
            self.teamwork_weight,
        )
        if any(weight < 0 for weight in weights):
            raise ValidationError("Evaluation weights cannot be negative.")
        if sum(weights, Decimal("0")) != Decimal("100"):
            raise ValidationError("Evaluation weights must total 100.")
        if not (
            self.grade_a_minimum > self.grade_b_minimum > self.grade_c_minimum >= 0
        ):
            raise ValidationError("Grade thresholds must descend from A to C.")
        if self.rounding_precision > 4:
            raise ValidationError({"rounding_precision": "Use a precision from 0 to 4."})
        if self.weekly_task_limit < 1:
            raise ValidationError({"weekly_task_limit": "The weekly task limit must be at least one."})
        if not Decimal("0") <= self.half_day_leave_factor <= Decimal("1"):
            raise ValidationError({"half_day_leave_factor": "The half-day factor must be from 0 to 1."})

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Evaluation configurations are versioned and immutable.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Evaluation configurations are versioned and cannot be deleted.")

    def __str__(self) -> str:
        return f"Evaluation settings from {self.effective_from}"


class MonthlyEvaluation(models.Model):
    class Status(models.TextChoices):
        PROVISIONAL = "provisional", "Provisional"
        FINAL = "final", "Final"

    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="monthly_evaluations",
    )
    calendar_month = models.ForeignKey(
        "calendar_app.CalendarMonth",
        on_delete=models.PROTECT,
        related_name="monthly_evaluations",
    )
    revision = models.PositiveSmallIntegerField(default=1)
    supersedes = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        related_name="successor",
        null=True,
        blank=True,
    )
    config = models.ForeignKey(
        EvaluationConfig,
        on_delete=models.PROTECT,
        related_name="monthly_evaluations",
    )
    attendance_record = models.ForeignKey(
        "attendance.AttendanceRecord",
        on_delete=models.PROTECT,
        related_name="monthly_evaluations",
        null=True,
        blank=True,
    )
    work_plan_score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    time_commitment_score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    innovation_score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    teamwork_score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    total_score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    grade = models.CharField(max_length=1, blank=True)
    supervisor_comment = models.TextField(blank=True)
    review_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PROVISIONAL,
    )
    input_snapshot = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_monthly_evaluations",
    )
    finalised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="finalised_monthly_evaluations",
        null=True,
        blank=True,
    )
    finalised_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-calendar_month__bs_year", "-calendar_month__month_number", "-revision"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "calendar_month", "revision"],
                name="unique_monthly_evaluation_revision",
            ),
        ]

    def clean(self) -> None:
        if self.supersedes_id:
            previous = self.supersedes
            if (
                previous.employee_id != self.employee_id
                or previous.calendar_month_id != self.calendar_month_id
                or self.revision != previous.revision + 1
            ):
                raise ValidationError("Evaluation revisions must follow the same employee-month.")
        elif self.revision != 1:
            raise ValidationError("The first evaluation must be revision 1.")
        if self.status == self.Status.FINAL and (
            not self.finalised_by_id or not self.finalised_at or not self.input_snapshot
        ):
            raise ValidationError("A final evaluation requires a finaliser and input snapshot.")

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            previous_status = type(self).objects.filter(pk=self.pk).values_list(
                "status",
                flat=True,
            ).first()
            if previous_status == self.Status.FINAL:
                raise ValidationError("Final evaluations are locked; an administrator must unlock them.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Monthly evaluation history cannot be deleted.")

    @property
    def is_locked(self) -> bool:
        return self.status == self.Status.FINAL

    def __str__(self) -> str:
        return f"Evaluation {self.employee} - {self.calendar_month} (v{self.revision})"


class QuarterlyEvaluation(models.Model):
    class Status(models.TextChoices):
        NOT_EVALUATED = "not_evaluated", "Not evaluated"
        PROVISIONAL = "provisional", "Provisional"
        FINAL = "final", "Final"

    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="quarterly_evaluations",
    )
    bs_year = models.PositiveSmallIntegerField()
    quarter = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices)
    average_score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    grade = models.CharField(max_length=1, blank=True)
    included_count = models.PositiveSmallIntegerField(default=0)
    source_snapshot = models.JSONField(default=dict, blank=True)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["bs_year", "quarter"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "bs_year", "quarter"],
                name="unique_quarterly_evaluation",
            ),
            models.CheckConstraint(
                condition=models.Q(quarter__gte=1, quarter__lte=4),
                name="quarterly_evaluation_quarter_1_to_4",
            ),
        ]

    def __str__(self) -> str:
        return f"Q{self.quarter} {self.bs_year} - {self.employee}"


class AnnualEvaluation(models.Model):
    class Status(models.TextChoices):
        NOT_EVALUATED = "not_evaluated", "Not evaluated"
        PROVISIONAL = "provisional", "Provisional"
        FINAL = "final", "Final"

    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="annual_evaluations",
    )
    bs_year = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices)
    average_score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    grade = models.CharField(max_length=1, blank=True)
    included_count = models.PositiveSmallIntegerField(default=0)
    source_snapshot = models.JSONField(default=dict, blank=True)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["bs_year"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "bs_year"],
                name="unique_annual_evaluation",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.bs_year} - {self.employee}"
