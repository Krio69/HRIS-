from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class DailyAttendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        HALF_DAY = "half_day", "Half Day"
        SICK_LEAVE = "sick_leave", "Sick Leave"
        FULL_DAY_LEAVE = "full_day_leave", "Full-day Leave"
        HOLIDAY = "holiday", "Holiday"
        WEEKEND = "weekend", "Weekend"

    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="daily_attendance",
    )
    attendance_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    working_hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    remarks = models.CharField(max_length=500, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="daily_attendance_records",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["attendance_date", "employee_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "attendance_date"],
                name="unique_daily_attendance_employee_date",
            ),
            models.CheckConstraint(
                condition=models.Q(working_hours__gte=0),
                name="daily_attendance_hours_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=["attendance_date", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.employee} - {self.attendance_date} ({self.status})"


class AttendanceHistory(models.Model):
    attendance = models.ForeignKey(
        DailyAttendance,
        on_delete=models.PROTECT,
        related_name="history",
    )
    previous_status = models.CharField(
        max_length=20,
        choices=DailyAttendance.Status.choices,
        blank=True,
    )
    new_status = models.CharField(max_length=20, choices=DailyAttendance.Status.choices)
    previous_values = models.JSONField(default=dict, blank=True)
    new_values = models.JSONField(default=dict, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="attendance_history_changes",
    )
    reason = models.CharField(max_length=500, blank=True)
    changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-changed_at", "-pk"]

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Attendance history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Attendance history is append-only.")


class AttendanceRecord(models.Model):
    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    calendar_month = models.ForeignKey(
        "calendar_app.CalendarMonth",
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    revision = models.PositiveSmallIntegerField()
    supersedes = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        related_name="successor",
        null=True,
        blank=True,
    )
    full_day_leave = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    half_day_leave = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    sick_leave = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    total_working_days = models.DecimalField(max_digits=6, decimal_places=2)
    total_working_hours = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("0"))
    source = models.CharField(
        max_length=10,
        choices=(("manual", "Manual"), ("daily", "Daily")),
        default="manual",
    )
    daily_present_days = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )
    absent_days = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    half_days = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_attendance",
    )
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-revision", "-recorded_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "calendar_month", "revision"],
                name="unique_attendance_revision_per_employee_month",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(full_day_leave__gte=0)
                    & models.Q(half_day_leave__gte=0)
                    & models.Q(sick_leave__gte=0)
                    & models.Q(total_working_days__gt=0)
                    & models.Q(total_working_hours__gte=0)
                    & models.Q(absent_days__gte=0)
                    & models.Q(half_days__gte=0)
                ),
                name="attendance_values_nonnegative",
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
                raise ValidationError("Attendance revisions must follow the same employee-month.")
        elif self.revision != 1:
            raise ValidationError("The first attendance record must be revision 1.")

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Attendance records are versioned and cannot be changed.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Attendance records are versioned and cannot be deleted.")

    def present_days(self, half_day_factor: Decimal) -> Decimal:
        """Return present days using the effective evaluation configuration."""
        if self.daily_present_days is not None:
            return self.daily_present_days
        leave_days = (
            self.full_day_leave
            + self.sick_leave
            + self.half_day_leave * half_day_factor
        )
        return self.total_working_days - leave_days

    def __str__(self) -> str:
        return f"Attendance {self.employee} - {self.calendar_month} (v{self.revision})"
