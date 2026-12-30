from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import EmployeeProfile
from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from calendar_app.models import CalendarMonth, CalendarWeek
from evaluation.models import EvaluationConfig
from planning.models import (
    DailyWorkEntry,
    DailyWorkReviewRecord,
    DailyWorkSubmission,
    Initiative,
    MonthlyComment,
    MonthlyFocus,
    MonthlyPlan,
    Task,
    TodoItem,
    WeeklyPlan,
)
from planning.serializers import (
    CalendarMonthSerializer,
    CalendarWeekSerializer,
    CarryForwardSerializer,
    DailyWorkEntryCreateSerializer,
    DailyWorkEntrySerializer,
    DailyWorkEntryUpdateSerializer,
    DailyWorkReviewSerializer,
    DailyWorkReviewRecordSerializer,
    DailyWorkSubmissionSerializer,
    InitiativeCreateSerializer,
    InitiativeSerializer,
    MonthlyCommentCreateSerializer,
    MonthlyCommentSerializer,
    MonthlyFocusCreateSerializer,
    MonthlyFocusSerializer,
    MonthlyPlanCreateSerializer,
    MonthlyPlanSerializer,
    MonthlyPlanUpdateSerializer,
    ProgressCreateSerializer,
    ProgressEntrySerializer,
    TaskCreateSerializer,
    TaskSerializer,
    TaskUpdateSerializer,
    TodoCreateSerializer,
    TodoItemSerializer,
    TodoStatusSerializer,
    WeeklyPlanCreateSerializer,
    WeeklyPlanSerializer,
)
from planning.services import (
    add_monthly_comment,
    add_monthly_focus,
    add_monthly_initiative,
    add_monthly_todo,
    add_progress_entry,
    archive_task,
    carry_forward_task,
    create_monthly_plan,
    create_task,
    create_weekly_plan,
    create_daily_work_entry,
    review_daily_work_submission,
    scoped_monthly_plans,
    scoped_daily_work_entries,
    scoped_daily_work_review_queue,
    submit_daily_work_entry,
    submit_task,
    update_monthly_plan,
    update_monthly_todo,
    update_daily_work_entry,
    update_task,
)

VIEW_PLAN_PERMISSIONS = ("tasks.view_own", "tasks.view_team", "tasks.view_all")


def _service_error(error: DjangoValidationError) -> Response:
    detail = error.message_dict if hasattr(error, "message_dict") else error.messages
    return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _task_queryset(user):
    return Task.objects.filter(
        weekly_plan__monthly_plan__in=scoped_monthly_plans(user)
    ).select_related(
        "weekly_plan__calendar_week",
        "weekly_plan__monthly_plan__employee__user",
        "created_by",
        "carry_forward_from",
    ).prefetch_related(
        "revisions",
        "progress_entries__author",
        "review_records__reviewer",
    )


def _get_scoped_task(user, task_id: int) -> Task:
    try:
        return _task_queryset(user).get(pk=task_id)
    except Task.DoesNotExist as error:
        raise Http404 from error


class CalendarMonthsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = VIEW_PLAN_PERMISSIONS

    def get(self, request):
        months = CalendarMonth.objects.order_by("-bs_year", "month_number")
        return Response(CalendarMonthSerializer(months, many=True).data)


class CalendarWeeksView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = VIEW_PLAN_PERMISSIONS

    def get(self, request):
        weeks = CalendarWeek.objects.all()
        bs_year = request.query_params.get("bs_year")
        if bs_year:
            weeks = weeks.filter(bs_year=bs_year)
        config_by_date = list(EvaluationConfig.objects.order_by("-effective_from"))
        results = []
        for week in weeks:
            config = next(
                (item for item in config_by_date if item.effective_from <= week.start_date),
                None,
            )
            row = CalendarWeekSerializer(week).data
            row["weekly_task_limit"] = config.weekly_task_limit if config else None
            results.append(row)
        return Response(results)


class DailyWorkEntriesView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    permission_by_method = {
        "GET": (
            "daily_work.view_own",
            "daily_work.view_team",
            "daily_work.view_all",
        ),
        "POST": "daily_work.create_own",
    }

    def get(self, request):
        entries = scoped_daily_work_entries(request.user)
        work_date = request.query_params.get("work_date")
        if work_date:
            parsed_date = parse_date(work_date)
            if parsed_date is None:
                return Response(
                    {"detail": "work_date must use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            entries = entries.filter(work_date=parsed_date)
        employee_id = request.query_params.get("employee_id")
        if employee_id:
            entries = entries.filter(employee_id=employee_id)
        return Response(DailyWorkEntrySerializer(entries, many=True).data)

    def post(self, request):
        serializer = DailyWorkEntryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            entry = create_daily_work_entry(
                actor=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        entry = scoped_daily_work_entries(request.user).get(pk=entry.pk)
        return Response(
            DailyWorkEntrySerializer(entry).data,
            status=status.HTTP_201_CREATED,
        )


class DailyWorkEntryDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    permission_by_method = {
        "GET": (
            "daily_work.view_own",
            "daily_work.view_team",
            "daily_work.view_all",
        ),
        "PATCH": "daily_work.update_own",
    }

    def _entry(self, request, entry_id):
        try:
            return scoped_daily_work_entries(request.user).get(pk=entry_id)
        except DailyWorkEntry.DoesNotExist as error:
            raise Http404 from error

    def get(self, request, entry_id: int):
        return Response(DailyWorkEntrySerializer(self._entry(request, entry_id)).data)

    def patch(self, request, entry_id: int):
        entry = self._entry(request, entry_id)
        serializer = DailyWorkEntryUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            entry = update_daily_work_entry(
                actor=request.user,
                entry=entry,
                changes=serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        entry = scoped_daily_work_entries(request.user).get(pk=entry.pk)
        return Response(DailyWorkEntrySerializer(entry).data)


class DailyWorkEntrySubmitView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = "daily_work.submit_own"

    def post(self, request, entry_id: int):
        try:
            entry = DailyWorkEntry.objects.get(
                pk=entry_id,
                employee__user=request.user,
            )
        except DailyWorkEntry.DoesNotExist as error:
            raise Http404 from error
        try:
            submission = submit_daily_work_entry(actor=request.user, entry=entry)
        except DjangoValidationError as error:
            return _service_error(error)
        submission = (
            DailyWorkSubmission.objects.select_related(
                "entry__employee__user",
                "task",
                "submitted_by",
            )
            .prefetch_related("review_record__reviewer")
            .get(pk=submission.pk)
        )
        return Response(
            DailyWorkSubmissionSerializer(submission).data,
            status=status.HTTP_201_CREATED,
        )


class DailyWorkReviewQueueView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = ("daily_work.review_team", "daily_work.review_all")

    def get(self, request):
        submissions = scoped_daily_work_review_queue(request.user)
        return Response(DailyWorkSubmissionSerializer(submissions, many=True).data)


class DailyWorkReviewView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = ("daily_work.review_team", "daily_work.review_all")

    def post(self, request, submission_id: int):
        serializer = DailyWorkReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            submission = scoped_daily_work_review_queue(request.user).get(
                pk=submission_id
            )
        except DailyWorkSubmission.DoesNotExist as error:
            raise Http404 from error
        try:
            review = review_daily_work_submission(
                actor=request.user,
                submission=submission,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        review = DailyWorkReviewRecord.objects.select_related("reviewer").get(
            pk=review.pk
        )
        return Response(DailyWorkReviewRecordSerializer(review).data)


class MonthlyPlansView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": VIEW_PLAN_PERMISSIONS,
        "POST": "tasks.create",
    }

    def get(self, request):
        plans = scoped_monthly_plans(request.user).select_related(
            "employee__user",
            "calendar_month",
        ).prefetch_related(
            "focus_areas",
            "todo_items",
            "initiatives",
            "comments__author",
            "weekly_plans__calendar_week",
        )
        month_id = request.query_params.get("calendar_month")
        if month_id:
            plans = plans.filter(calendar_month_id=month_id)
        return Response(MonthlyPlanSerializer(plans, many=True).data)

    def post(self, request):
        serializer = MonthlyPlanCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            plan = create_monthly_plan(actor=request.user, **serializer.validated_data)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(MonthlyPlanSerializer(plan).data, status=status.HTTP_201_CREATED)


class MonthlyPlanDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": VIEW_PLAN_PERMISSIONS,
        "PATCH": "tasks.update_own",
    }

    def _plan(self, request, plan_id):
        plan = scoped_monthly_plans(request.user).filter(pk=plan_id).select_related(
            "employee__user",
            "calendar_month",
        ).prefetch_related(
            "focus_areas",
            "todo_items",
            "initiatives",
            "comments__author",
            "weekly_plans__calendar_week",
        ).first()
        if plan is None:
            raise Http404
        return plan

    def get(self, request, plan_id: int):
        return Response(MonthlyPlanSerializer(self._plan(request, plan_id)).data)

    def patch(self, request, plan_id: int):
        plan = self._plan(request, plan_id)
        serializer = MonthlyPlanUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = update_monthly_plan(
                actor=request.user,
                plan=plan,
                goal=serializer.validated_data["goal"],
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(MonthlyPlanSerializer(updated).data)


class MonthlyPlanItemsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": VIEW_PLAN_PERMISSIONS,
        "POST": ("tasks.update_own", "tasks.review"),
    }

    def _plan(self, request, plan_id):
        plan = scoped_monthly_plans(request.user).filter(pk=plan_id).first()
        if plan is None:
            raise Http404
        return plan

    def get(self, request, plan_id: int, item_type: str):
        plan = self._plan(request, plan_id)
        if item_type == "focus":
            items = plan.focus_areas.all()
            serializer = MonthlyFocusSerializer
        elif item_type == "todos":
            items = plan.todo_items.all()
            serializer = TodoItemSerializer
        elif item_type == "initiatives":
            items = plan.initiatives.all()
            serializer = InitiativeSerializer
        elif item_type == "comments":
            items = plan.comments.select_related("author").all()
            serializer = MonthlyCommentSerializer
        else:
            raise Http404
        return Response(serializer(items, many=True).data)

    def post(self, request, plan_id: int, item_type: str):
        plan = self._plan(request, plan_id)
        try:
            if item_type == "focus":
                serializer = MonthlyFocusCreateSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                item = add_monthly_focus(actor=request.user, plan=plan, **serializer.validated_data)
                result_serializer = MonthlyFocusSerializer
            elif item_type == "todos":
                serializer = TodoCreateSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                item = add_monthly_todo(actor=request.user, plan=plan, **serializer.validated_data)
                result_serializer = TodoItemSerializer
            elif item_type == "initiatives":
                serializer = InitiativeCreateSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                item = add_monthly_initiative(
                    actor=request.user,
                    plan=plan,
                    **serializer.validated_data,
                )
                result_serializer = InitiativeSerializer
            elif item_type == "comments":
                serializer = MonthlyCommentCreateSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                item = add_monthly_comment(actor=request.user, plan=plan, **serializer.validated_data)
                result_serializer = MonthlyCommentSerializer
            else:
                raise Http404
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(
            result_serializer(item).data,
            status=status.HTTP_201_CREATED,
        )


class TodoItemDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "tasks.update_own"

    def patch(self, request, todo_id: int):
        try:
            item = TodoItem.objects.get(
                pk=todo_id,
                monthly_plan__in=scoped_monthly_plans(request.user),
            )
        except TodoItem.DoesNotExist as error:
            raise Http404 from error
        serializer = TodoStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = update_monthly_todo(
                actor=request.user,
                item=item,
                is_complete=serializer.validated_data["is_complete"],
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(TodoItemSerializer(updated).data)


class WeeklyPlansView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": VIEW_PLAN_PERMISSIONS,
        "POST": "tasks.create",
    }

    def get(self, request):
        plans = WeeklyPlan.objects.filter(
            monthly_plan__in=scoped_monthly_plans(request.user)
        ).select_related("calendar_week")
        monthly_plan_id = request.query_params.get("monthly_plan")
        if monthly_plan_id:
            plans = plans.filter(monthly_plan_id=monthly_plan_id)
        return Response(WeeklyPlanSerializer(plans, many=True).data)

    def post(self, request):
        serializer = WeeklyPlanCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            plan = create_weekly_plan(actor=request.user, **serializer.validated_data)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(WeeklyPlanSerializer(plan).data, status=status.HTTP_201_CREATED)


class TasksView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": VIEW_PLAN_PERMISSIONS,
        "POST": ("tasks.create", "tasks.assign"),
    }

    def get(self, request):
        tasks = _task_queryset(request.user).filter(archived_at__isnull=True)
        weekly_plan_id = request.query_params.get("weekly_plan")
        if weekly_plan_id:
            tasks = tasks.filter(weekly_plan_id=weekly_plan_id)
        return Response(TaskSerializer(tasks, many=True).data)

    def post(self, request):
        serializer = TaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        weekly_plan = data.pop("weekly_plan")
        if not scoped_monthly_plans(request.user).filter(pk=weekly_plan.monthly_plan_id).exists():
            raise Http404
        try:
            task = create_task(actor=request.user, weekly_plan=weekly_plan, **data)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(TaskSerializer(task).data, status=status.HTTP_201_CREATED)


class TaskDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": VIEW_PLAN_PERMISSIONS,
        "PATCH": "tasks.update_own",
        "DELETE": "tasks.update_own",
    }

    def get(self, request, task_id: int):
        return Response(TaskSerializer(_get_scoped_task(request.user, task_id)).data)

    def patch(self, request, task_id: int):
        task = _get_scoped_task(request.user, task_id)
        serializer = TaskUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = update_task(
                actor=request.user,
                task=task,
                changes=serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(TaskSerializer(updated).data)

    def delete(self, request, task_id: int):
        task = _get_scoped_task(request.user, task_id)
        try:
            archived = archive_task(actor=request.user, task=task)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(TaskSerializer(archived).data)


class TaskSubmitView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "tasks.submit"

    def post(self, request, task_id: int):
        task = _get_scoped_task(request.user, task_id)
        try:
            submitted = submit_task(actor=request.user, task=task)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(TaskSerializer(submitted).data)


class TaskProgressView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "tasks.update_own"

    def post(self, request, task_id: int):
        task = _get_scoped_task(request.user, task_id)
        serializer = ProgressCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            entry = add_progress_entry(
                actor=request.user,
                task=task,
                message=serializer.validated_data["message"],
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(ProgressEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class TaskCarryForwardView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "tasks.update_own"

    def post(self, request, task_id: int):
        source = _get_scoped_task(request.user, task_id)
        serializer = CarryForwardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = serializer.validated_data["target_weekly_plan"]
        if not scoped_monthly_plans(request.user).filter(pk=target.monthly_plan_id).exists():
            raise Http404
        try:
            task = carry_forward_task(
                actor=request.user,
                source=source,
                target_weekly_plan=target,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(TaskSerializer(task).data, status=status.HTTP_201_CREATED)
