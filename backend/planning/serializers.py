from rest_framework import serializers

from calendar_app.models import CalendarMonth, CalendarWeek
from planning.models import (
    Initiative,
    DailyWorkEntry,
    DailyWorkReviewRecord,
    DailyWorkSubmission,
    MonthlyComment,
    MonthlyFocus,
    MonthlyPlan,
    ProgressEntry,
    Task,
    TaskRevision,
    TodoItem,
    WeeklyPlan,
)
from review.models import ReviewRecord


class CalendarMonthSerializer(serializers.ModelSerializer):
    class Meta:
        model = CalendarMonth
        fields = ("id", "bs_year", "month_number", "name", "ad_start", "ad_end")


class CalendarWeekSerializer(serializers.ModelSerializer):
    class Meta:
        model = CalendarWeek
        fields = ("id", "bs_year", "week_number", "start_date", "end_date")


class MonthlyFocusSerializer(serializers.ModelSerializer):
    class Meta:
        model = MonthlyFocus
        fields = ("id", "area", "custom_area")
        read_only_fields = ("id",)


class TodoItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = TodoItem
        fields = ("id", "description", "is_complete", "position", "created_at")
        read_only_fields = ("id", "created_at")


class InitiativeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Initiative
        fields = ("id", "title", "description", "created_at")
        read_only_fields = ("id", "created_at")


class MonthlyCommentSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = MonthlyComment
        fields = ("id", "author_name", "comment", "review_date", "created_at")

    def get_author_name(self, item):
        return item.author.get_full_name() or item.author.username


class MonthlyPlanSerializer(serializers.ModelSerializer):
    employee_name = serializers.SerializerMethodField()
    calendar_month = CalendarMonthSerializer(read_only=True)
    focus_areas = MonthlyFocusSerializer(many=True, read_only=True)
    todo_items = TodoItemSerializer(many=True, read_only=True)
    initiatives = InitiativeSerializer(many=True, read_only=True)
    comments = MonthlyCommentSerializer(many=True, read_only=True)
    weekly_plans = serializers.SerializerMethodField()

    class Meta:
        model = MonthlyPlan
        fields = (
            "id",
            "employee",
            "employee_name",
            "calendar_month",
            "goal",
            "focus_areas",
            "todo_items",
            "initiatives",
            "comments",
            "weekly_plans",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_employee_name(self, plan):
        user = plan.employee.user
        return user.get_full_name() or user.username

    def get_weekly_plans(self, plan):
        return WeeklyPlanSerializer(plan.weekly_plans.select_related("calendar_week"), many=True).data


class WeeklyPlanSerializer(serializers.ModelSerializer):
    calendar_week = CalendarWeekSerializer(read_only=True)

    class Meta:
        model = WeeklyPlan
        fields = ("id", "monthly_plan", "calendar_week", "created_at")
        read_only_fields = fields


class TaskRevisionSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = TaskRevision
        fields = (
            "revision_number",
            "description",
            "completion_day",
            "considerations",
            "link",
            "reason",
            "author_name",
            "created_at",
        )

    def get_author_name(self, revision):
        return revision.created_by.get_full_name() or revision.created_by.username


class ProgressEntrySerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = ProgressEntry
        fields = ("id", "author_name", "message", "created_at")

    def get_author_name(self, entry):
        return entry.author.get_full_name() or entry.author.username


class DailyWorkReviewRecordSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()

    class Meta:
        model = DailyWorkReviewRecord
        fields = ("id", "decision", "comment", "reviewer_name", "created_at")
        read_only_fields = fields

    def get_reviewer_name(self, review):
        return review.reviewer.get_full_name() or review.reviewer.username


class DailyWorkSubmissionSerializer(serializers.ModelSerializer):
    entry_id = serializers.IntegerField(read_only=True)
    employee_name = serializers.SerializerMethodField()
    submitted_by_name = serializers.SerializerMethodField()
    task_id = serializers.IntegerField(read_only=True)
    review_record = DailyWorkReviewRecordSerializer(read_only=True, allow_null=True)

    class Meta:
        model = DailyWorkSubmission
        fields = (
            "id",
            "entry_id",
            "employee_name",
            "submission_number",
            "submitted_by_name",
            "submitted_at",
            "work_date",
            "task_id",
            "summary",
            "details",
            "review_record",
        )
        read_only_fields = fields

    def get_submitted_by_name(self, submission):
        return submission.submitted_by.get_full_name() or submission.submitted_by.username

    def get_employee_name(self, submission):
        user = submission.entry.employee.user
        return user.get_full_name() or user.username


class DailyWorkEntrySerializer(serializers.ModelSerializer):
    employee_id = serializers.IntegerField(read_only=True)
    employee_name = serializers.SerializerMethodField()
    task_id = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)
    submission_history = DailyWorkSubmissionSerializer(
        source="submissions",
        many=True,
        read_only=True,
    )

    class Meta:
        model = DailyWorkEntry
        fields = (
            "id",
            "employee_id",
            "employee_name",
            "work_date",
            "task_id",
            "summary",
            "details",
            "status",
            "current_submission_number",
            "submission_history",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_employee_name(self, entry):
        user = entry.employee.user
        return user.get_full_name() or user.username


class DailyWorkEntryCreateSerializer(serializers.Serializer):
    work_date = serializers.DateField()
    task_id = serializers.PrimaryKeyRelatedField(
        source="task",
        queryset=Task.objects.all(),
        required=False,
        allow_null=True,
    )
    summary = serializers.CharField(max_length=250, trim_whitespace=True)
    details = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")


class DailyWorkEntryUpdateSerializer(serializers.Serializer):
    work_date = serializers.DateField(required=False)
    task_id = serializers.PrimaryKeyRelatedField(
        source="task",
        queryset=Task.objects.all(),
        required=False,
        allow_null=True,
    )
    summary = serializers.CharField(max_length=250, required=False, trim_whitespace=True)
    details = serializers.CharField(max_length=4000, required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide at least one daily work field to update.")
        return attrs


class DailyWorkReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=DailyWorkReviewRecord.Decision.choices)
    comment = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class ReviewRecordSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()
    decision_label = serializers.CharField(source="get_decision_display", read_only=True)

    class Meta:
        model = ReviewRecord
        fields = (
            "id",
            "revision_number",
            "reviewer_name",
            "decision",
            "decision_label",
            "comment",
            "created_at",
        )

    def get_reviewer_name(self, record):
        return record.reviewer.get_full_name() or record.reviewer.username


class TaskSerializer(serializers.ModelSerializer):
    employee_name = serializers.SerializerMethodField()
    week_number = serializers.IntegerField(source="weekly_plan.calendar_week.week_number", read_only=True)
    week_id = serializers.IntegerField(source="weekly_plan.calendar_week_id", read_only=True)
    monthly_plan_id = serializers.IntegerField(source="weekly_plan.monthly_plan_id", read_only=True)
    is_locked = serializers.SerializerMethodField()
    carry_forward_from_id = serializers.IntegerField(read_only=True)
    revisions = TaskRevisionSerializer(many=True, read_only=True)
    progress_entries = ProgressEntrySerializer(many=True, read_only=True)
    review_records = ReviewRecordSerializer(many=True, read_only=True)

    class Meta:
        model = Task
        fields = (
            "id",
            "weekly_plan",
            "monthly_plan_id",
            "week_id",
            "week_number",
            "employee_name",
            "description",
            "completion_day",
            "considerations",
            "link",
            "submission_status",
            "additional_comments",
            "added_by",
            "revision_number",
            "submitted_revision",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "is_locked",
            "carry_forward_from_id",
            "revisions",
            "progress_entries",
            "review_records",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_employee_name(self, task):
        user = task.weekly_plan.monthly_plan.employee.user
        return user.get_full_name() or user.username

    def get_is_locked(self, task):
        return bool(
            task.approved_at
            or (task.submitted_at and task.reviewed_at is None)
            or task.archived_at
        )


class TaskCreateSerializer(serializers.Serializer):
    weekly_plan = serializers.PrimaryKeyRelatedField(queryset=WeeklyPlan.objects.all())
    description = serializers.CharField(max_length=500)
    completion_day = serializers.IntegerField(min_value=0, max_value=5)
    considerations = serializers.CharField(required=False, allow_blank=True, default="")
    link = serializers.URLField(max_length=500, required=False, allow_blank=True, default="")
    submission_status = serializers.ChoiceField(
        choices=tuple(
            (value, label)
            for value, label in Task.SubmissionStatus.choices
            if value != Task.SubmissionStatus.YES
        ),
        required=False,
        default=Task.SubmissionStatus.NO,
    )
    additional_comments = serializers.CharField(required=False, allow_blank=True, default="")


class TaskUpdateSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=500, required=False)
    completion_day = serializers.IntegerField(min_value=0, max_value=5, required=False)
    considerations = serializers.CharField(required=False, allow_blank=True)
    link = serializers.URLField(max_length=500, required=False, allow_blank=True)
    submission_status = serializers.ChoiceField(
        choices=tuple(
            (value, label)
            for value, label in Task.SubmissionStatus.choices
            if value != Task.SubmissionStatus.YES
        ),
        required=False,
    )
    additional_comments = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide at least one task field to update.")
        return attrs


class ProgressCreateSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000)


class CarryForwardSerializer(serializers.Serializer):
    target_weekly_plan = serializers.PrimaryKeyRelatedField(queryset=WeeklyPlan.objects.all())


class MonthlyPlanCreateSerializer(serializers.Serializer):
    calendar_month = serializers.PrimaryKeyRelatedField(queryset=CalendarMonth.objects.all())
    goal = serializers.CharField(required=False, allow_blank=True, default="")


class MonthlyPlanUpdateSerializer(serializers.Serializer):
    goal = serializers.CharField(allow_blank=True)


class MonthlyFocusCreateSerializer(serializers.Serializer):
    area = serializers.ChoiceField(choices=MonthlyFocus.Area.choices)
    custom_area = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")


class TodoCreateSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=500)


class InitiativeCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")


class WeeklyPlanCreateSerializer(serializers.Serializer):
    monthly_plan = serializers.PrimaryKeyRelatedField(queryset=MonthlyPlan.objects.all())
    calendar_week = serializers.PrimaryKeyRelatedField(queryset=CalendarWeek.objects.all())


class MonthlyCommentCreateSerializer(serializers.Serializer):
    comment = serializers.CharField(max_length=2000)
    review_date = serializers.DateField()


class TodoStatusSerializer(serializers.Serializer):
    is_complete = serializers.BooleanField()
