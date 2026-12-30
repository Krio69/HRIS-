from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import EmployeeProfile
from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from calendar_app.models import CalendarMonth
from evaluation.models import EvaluationConfig, MonthlyEvaluation
from evaluation.serializers import (
    EvaluationConfigSerializer,
    EvaluationStartSerializer,
    EvaluationUnlockSerializer,
    EvaluationUpdateSerializer,
    MonthlyEvaluationSerializer,
)
from evaluation.services import (
    create_evaluation_config,
    employee_performance,
    evaluation_options,
    finalise_monthly_evaluation,
    get_monthly_workbench,
    start_monthly_evaluation,
    scoped_evaluation_employees,
    unlock_monthly_evaluation,
    update_monthly_evaluation,
)


def _service_error(error: DjangoValidationError) -> Response:
    detail = error.message_dict if hasattr(error, "message_dict") else error.messages
    return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _scoped_evaluation(evaluation_id: int, user) -> MonthlyEvaluation:
    try:
        return MonthlyEvaluation.objects.select_related(
            "employee__user",
            "calendar_month",
            "config",
        ).get(pk=evaluation_id, employee__in=scoped_evaluation_employees(user))
    except MonthlyEvaluation.DoesNotExist as error:
        raise Http404 from error


class EvaluationOptionsView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = (
        "evaluations.view_team",
        "evaluations.view_all",
        "evaluations.manage",
        "evaluations.unlock",
    )

    def get(self, request):
        return Response(evaluation_options(request.user))


class EvaluationConfigView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "evaluations.manage_settings"

    def get(self, request):
        configs = EvaluationConfig.objects.order_by("-effective_from")
        return Response(EvaluationConfigSerializer(configs, many=True).data)

    def post(self, request):
        serializer = EvaluationConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            config = create_evaluation_config(
                actor=request.user,
                values=serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(
            EvaluationConfigSerializer(config).data,
            status=status.HTTP_201_CREATED,
        )


class MonthlyEvaluationView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "evaluations.manage"

    def post(self, request):
        serializer = EvaluationStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            evaluation, created = start_monthly_evaluation(
                actor=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(
            MonthlyEvaluationSerializer(evaluation).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class MonthlyEvaluationWorkbenchView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = (
        "evaluations.view_team",
        "evaluations.view_all",
        "evaluations.manage",
        "evaluations.unlock",
    )

    def get(self, request):
        employee_id = request.query_params.get("employee_id")
        month_id = request.query_params.get("calendar_month_id")
        if not employee_id or not month_id:
            return Response(
                {"detail": "employee_id and calendar_month_id are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            employee = EmployeeProfile.objects.select_related("user").filter(
                pk=employee_id,
                pk__in=scoped_evaluation_employees(request.user),
            ).first()
            if employee is None:
                raise Http404
            calendar_month = CalendarMonth.objects.get(pk=month_id)
            result = get_monthly_workbench(
                actor=request.user,
                employee=employee,
                calendar_month=calendar_month,
            )
        except (EmployeeProfile.DoesNotExist, CalendarMonth.DoesNotExist) as error:
            raise Http404 from error
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(result)


class MonthlyEvaluationDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    permission_by_method = {
        "GET": (
            "evaluations.view_team",
            "evaluations.view_all",
            "evaluations.manage",
            "evaluations.unlock",
        ),
        "PATCH": "evaluations.manage",
    }

    def get(self, request, evaluation_id: int):
        evaluation = _scoped_evaluation(evaluation_id, request.user)
        return Response(
            get_monthly_workbench(
                actor=request.user,
                employee=evaluation.employee,
                calendar_month=evaluation.calendar_month,
            )
        )

    def patch(self, request, evaluation_id: int):
        evaluation = _scoped_evaluation(evaluation_id, request.user)
        serializer = EvaluationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = update_monthly_evaluation(
                actor=request.user,
                evaluation=evaluation,
                changes=serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(
            get_monthly_workbench(
                actor=request.user,
                employee=updated.employee,
                calendar_month=updated.calendar_month,
            )
        )


class MonthlyEvaluationFinaliseView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "evaluations.finalise"

    def post(self, request, evaluation_id: int):
        evaluation = _scoped_evaluation(evaluation_id, request.user)
        try:
            finalised = finalise_monthly_evaluation(actor=request.user, evaluation=evaluation)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(MonthlyEvaluationSerializer(finalised).data)


class MonthlyEvaluationUnlockView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "evaluations.unlock"

    def post(self, request, evaluation_id: int):
        evaluation = _scoped_evaluation(evaluation_id, request.user)
        serializer = EvaluationUnlockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            draft = unlock_monthly_evaluation(
                actor=request.user,
                evaluation=evaluation,
                reason=serializer.validated_data["reason"],
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(
            MonthlyEvaluationSerializer(draft).data,
            status=status.HTTP_201_CREATED,
        )


class EmployeePerformanceView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = "evaluations.view_own"

    def get(self, request):
        try:
            report = employee_performance(request.user)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(report)
