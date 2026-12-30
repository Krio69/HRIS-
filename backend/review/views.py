from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import EmployeeProfile
from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.scopes import scope_employee_profiles
from planning.models import Task
from planning.serializers import TaskSerializer
from planning.views import _task_queryset
from review.models import ReviewRecord
from review.serializers import ReviewRecordSerializer
from review.services import review_task


class ReviewCreateSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=ReviewRecord.Decision.choices)
    comment = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class ReviewQueueView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "tasks.review"

    def get(self, request):
        assigned_employees = scope_employee_profiles(
            EmployeeProfile.objects.all(),
            request.user,
            team_permissions=("tasks.review",),
        )
        tasks = _task_queryset(request.user).filter(
            weekly_plan__monthly_plan__employee__in=assigned_employees,
            submission_status=Task.SubmissionStatus.YES,
            submitted_at__isnull=False,
            reviewed_at__isnull=True,
            approved_at__isnull=True,
            archived_at__isnull=True,
        )
        return Response(TaskSerializer(tasks, many=True).data)


class TaskReviewView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "tasks.review"

    def post(self, request, task_id: int):
        try:
            task = _task_queryset(request.user).get(pk=task_id)
        except Task.DoesNotExist as error:
            raise Http404 from error
        serializer = ReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = review_task(
                actor=request.user,
                task=task,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            detail = error.message_dict if hasattr(error, "message_dict") else error.messages
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ReviewRecordSerializer(record).data, status=status.HTTP_201_CREATED)
