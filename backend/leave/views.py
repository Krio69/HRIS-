from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from leave.models import LeaveApplication, LeaveType
from leave.serializers import (
    LeaveApplicationSerializer,
    LeaveDecisionSerializer,
    LeaveRequestCreateSerializer,
    LeaveTypeSerializer,
)
from leave.services import (
    cancel_leave_request,
    decide_leave_request,
    scoped_leave_applications,
    submit_leave_request,
)


def _service_error(error: DjangoValidationError) -> Response:
    detail = error.message_dict if hasattr(error, "message_dict") else error.messages
    return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _load_application_for_response(application_id: int) -> LeaveApplication:
    return LeaveApplication.objects.select_related(
        "employee__user",
        "leave_type",
        "decided_by",
    ).prefetch_related("decisions__reviewer").get(pk=application_id)


class LeaveTypesView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = (
        "leave.view_own",
        "leave.view_team",
        "leave.view_all",
        "leave.apply",
    )

    def get(self, request):
        types = LeaveType.objects.filter(is_active=True)
        return Response(LeaveTypeSerializer(types, many=True).data)


class LeaveRequestsView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    permission_by_method = {
        "GET": ("leave.view_own", "leave.view_team", "leave.view_all"),
        "POST": "leave.apply",
    }

    def get(self, request):
        applications = scoped_leave_applications(request.user)
        status_filter = request.query_params.get("status")
        if status_filter:
            valid_statuses = {choice[0] for choice in LeaveApplication.Status.choices}
            if status_filter not in valid_statuses:
                return Response(
                    {"detail": "Choose a valid leave request status."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            applications = applications.filter(status=status_filter)
        return Response(LeaveApplicationSerializer(applications, many=True).data)

    def post(self, request):
        serializer = LeaveRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = submit_leave_request(
                actor=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        application = _load_application_for_response(application.pk)
        return Response(
            LeaveApplicationSerializer(application).data,
            status=status.HTTP_201_CREATED,
        )


class LeaveRequestDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    permission_by_method = {
        "GET": ("leave.view_own", "leave.view_team", "leave.view_all"),
    }

    def get(self, request, request_id: int):
        try:
            application = scoped_leave_applications(request.user).get(pk=request_id)
        except LeaveApplication.DoesNotExist as error:
            raise Http404 from error
        return Response(LeaveApplicationSerializer(application).data)


class LeaveRequestCancelView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = "leave.cancel_own"

    def post(self, request, request_id: int):
        try:
            application = LeaveApplication.objects.get(
                pk=request_id,
                employee__user=request.user,
            )
        except LeaveApplication.DoesNotExist as error:
            raise Http404 from error
        try:
            application = cancel_leave_request(
                actor=request.user,
                application=application,
                reason=request.data.get("reason", ""),
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(LeaveApplicationSerializer(application).data)


class LeaveRequestDecisionView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = ("leave.review_team", "leave.review_all")

    def post(self, request, request_id: int):
        serializer = LeaveDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = scoped_leave_applications(request.user).get(pk=request_id)
        except LeaveApplication.DoesNotExist as error:
            raise Http404 from error
        try:
            application = decide_leave_request(
                actor=request.user,
                application=application,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        application = _load_application_for_response(application.pk)
        return Response(LeaveApplicationSerializer(application).data)
