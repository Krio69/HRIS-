from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class MonthlyPlan(models.Model):
    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="monthly_plans",
    )
    calendar_month = models.ForeignKey(
        "calendar_app.CalendarMonth",
        on_delete=models.PROTECT,
        related_name="monthly_plans",
    )
    goal = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-calendar_month__bs_year", "calendar_month__month_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "calendar_month"],
                name="unique_monthly_plan_per_employee",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.employee} - {self.calendar_month}"

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Monthly plans cannot be deleted.")


class MonthlyFocus(models.Model):
    class Area(models.TextChoices):
        CONSULTING = "consulting", "Consulting"
        ORGANIZATION = "organization", "Organization"
        ACCOUNTS = "accounts", "Accounts"
        ADMINISTRATION = "administration", "Administration"
        LEGAL = "legal", "Legal"
        FINANCE = "finance", "Finance"
        RESEARCH_DEVELOPMENT = "research_development", "Research and Development"
        MARKETING_SALES = "marketing_sales", "Marketing and Sales"
        HUMAN_RESOURCE = "human_resource", "Human Resource"
        DIGITAL_MARKETING = "digital_marketing", "Digital Marketing"
        OTHERS = "others", "Others"

    monthly_plan = models.ForeignKey(
        MonthlyPlan,
        on_delete=models.PROTECT,
        related_name="focus_areas",
    )
    area = models.CharField(max_length=32, choices=Area.choices)
    custom_area = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["area", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["monthly_plan", "area"],
                condition=~models.Q(area="others"),
                name="unique_monthly_focus_area",
            ),
        ]

    def clean(self) -> None:
        if self.area == self.Area.OTHERS and not self.custom_area.strip():
            raise ValidationError({"custom_area": "Describe the focus area."})
        if self.area != self.Area.OTHERS and self.custom_area:
            raise ValidationError({"custom_area": "Custom text is only used for Others."})

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Monthly focus records cannot be deleted.")


class TodoItem(models.Model):
    monthly_plan = models.ForeignKey(
        MonthlyPlan,
        on_delete=models.PROTECT,
        related_name="todo_items",
    )
    description = models.CharField(max_length=500)
    is_complete = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "pk"]

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("To-do items cannot be deleted.")


class Initiative(models.Model):
    monthly_plan = models.ForeignKey(
        MonthlyPlan,
        on_delete=models.PROTECT,
        related_name="initiatives",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Initiatives cannot be deleted.")


class WeeklyPlan(models.Model):
    monthly_plan = models.ForeignKey(
        MonthlyPlan,
        on_delete=models.PROTECT,
        related_name="weekly_plans",
    )
    calendar_week = models.ForeignKey(
        "calendar_app.CalendarWeek",
        on_delete=models.PROTECT,
        related_name="weekly_plans",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["calendar_week__week_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["monthly_plan", "calendar_week"],
                name="unique_weekly_plan_per_month",
            ),
        ]

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Weekly plans cannot be deleted.")


class Task(models.Model):
    class SubmissionStatus(models.TextChoices):
        NO = "no", "No"
        IN_PROGRESS = "in_progress", "In Progress"
        ON_HOLD = "on_hold", "On Hold"
        POSTPONED = "postponed", "Postponed to next week/s"
        YES = "yes", "Yes"

    class AddedBy(models.TextChoices):
        EMPLOYEE = "employee", "Employee"
        SUPERVISOR = "supervisor", "Supervisor"

    weekly_plan = models.ForeignKey(
        WeeklyPlan,
        on_delete=models.PROTECT,
        related_name="tasks",
    )
    description = models.CharField(max_length=500)
    completion_day = models.PositiveSmallIntegerField(
        choices=(
            (0, "Sunday"),
            (1, "Monday"),
            (2, "Tuesday"),
            (3, "Wednesday"),
            (4, "Thursday"),
            (5, "Friday"),
        ),
    )
    considerations = models.TextField(blank=True)
    link = models.URLField(max_length=500, blank=True)
    submission_status = models.CharField(
        max_length=20,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.NO,
    )
    additional_comments = models.TextField(blank=True)
    added_by = models.CharField(max_length=12, choices=AddedBy.choices)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_work_tasks",
    )
    revision_number = models.PositiveSmallIntegerField(default=1)
    submitted_revision = models.PositiveSmallIntegerField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    carry_forward_from = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="carried_forward_tasks",
        null=True,
        blank=True,
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["completion_day", "created_at", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(completion_day__gte=0, completion_day__lte=5),
                name="task_completion_day_sun_to_fri",
            ),
            models.UniqueConstraint(
                fields=["carry_forward_from"],
                condition=models.Q(carry_forward_from__isnull=False),
                name="one_carry_forward_per_source_task",
            ),
        ]

    @property
    def employee(self):
        return self.weekly_plan.monthly_plan.employee

    @property
    def is_approved(self) -> bool:
        return self.approved_at is not None

    def __str__(self) -> str:
        return self.description

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Tasks cannot be deleted; archive them instead.")


class TaskRevision(models.Model):
    task = models.ForeignKey(Task, on_delete=models.PROTECT, related_name="revisions")
    revision_number = models.PositiveSmallIntegerField()
    description = models.CharField(max_length=500)
    completion_day = models.PositiveSmallIntegerField()
    considerations = models.TextField(blank=True)
    link = models.URLField(max_length=500, blank=True)
    reason = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_task_revisions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-revision_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["task", "revision_number"],
                name="unique_task_revision_number",
            ),
        ]

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Task revisions are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Task revisions are immutable.")


class ProgressEntry(models.Model):
    task = models.ForeignKey(Task, on_delete=models.PROTECT, related_name="progress_entries")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="task_progress_entries",
    )
    message = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Progress entries are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Progress entries are append-only.")


class DailyWorkEntry(models.Model):
    employee = models.ForeignKey(
        "accounts.EmployeeProfile",
        on_delete=models.PROTECT,
        related_name="daily_work_entries",
    )
    work_date = models.DateField()
    task = models.ForeignKey(
        Task,
        on_delete=models.PROTECT,
        related_name="daily_work_entries",
        null=True,
        blank=True,
    )
    summary = models.CharField(max_length=250)
    details = models.TextField(max_length=4000, blank=True)
    current_submission_number = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-work_date", "-created_at", "-pk"]
        indexes = [
            models.Index(fields=["employee", "work_date"]),
        ]

    @property
    def latest_submission(self):
        return next(
            (
                submission
                for submission in self.submissions.all()
                if submission.submission_number == self.current_submission_number
            ),
            None,
        )

    @property
    def status(self) -> str:
        submission = self.latest_submission
        if submission is None:
            return "draft"
        review = getattr(submission, "review_record", None)
        if review is None:
            return "pending_review"
        return review.decision

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Daily work entries cannot be deleted.")


class DailyWorkSubmission(models.Model):
    entry = models.ForeignKey(
        DailyWorkEntry,
        on_delete=models.PROTECT,
        related_name="submissions",
    )
    submission_number = models.PositiveSmallIntegerField()
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="daily_work_submissions",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    work_date = models.DateField()
    task = models.ForeignKey(
        Task,
        on_delete=models.PROTECT,
        related_name="daily_work_submissions",
        null=True,
        blank=True,
    )
    summary = models.CharField(max_length=250)
    details = models.TextField(max_length=4000, blank=True)

    class Meta:
        ordering = ["-submission_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "submission_number"],
                name="unique_daily_work_submission_number",
            ),
        ]

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Daily work submissions are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Daily work submissions are append-only.")


class DailyWorkReviewRecord(models.Model):
    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        NEEDS_CHANGES = "needs_changes", "Needs changes"

    submission = models.OneToOneField(
        DailyWorkSubmission,
        on_delete=models.PROTECT,
        related_name="review_record",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="daily_work_reviews",
    )
    decision = models.CharField(max_length=20, choices=Decision.choices)
    comment = models.TextField(max_length=2000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def clean(self) -> None:
        if (
            self.decision == self.Decision.NEEDS_CHANGES
            and not self.comment.strip()
        ):
            raise ValidationError(
                {"comment": "Add feedback when requesting changes."}
            )

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Daily work reviews are append-only.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Daily work reviews are append-only.")


class MonthlyComment(models.Model):
    monthly_plan = models.ForeignKey(
        MonthlyPlan,
        on_delete=models.PROTECT,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="monthly_plan_comments",
    )
    comment = models.TextField(max_length=2000)
    review_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-review_date", "-created_at"]

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Monthly comments are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> None:
        raise ValidationError("Monthly comments are append-only.")
