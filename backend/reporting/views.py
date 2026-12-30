from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404, HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from calendar_app.models import CalendarMonth
from reporting.services import (
    month_workbook,
    role_dashboard,
    supervisor_timeliness,
    year_workbook,
)


class RoleDashboardView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = (
        "reports.view_own",
        "reports.view_team",
        "reports.view_all",
    )

    def get(self, request):
        return Response(role_dashboard(request.user))


class SupervisorTimelinessView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = ("reports.view_team", "reports.view_all")

    def get(self, request):
        try:
            return Response(supervisor_timeliness(request.user))
        except DjangoValidationError as error:
            detail = error.message_dict if hasattr(error, "message_dict") else error.messages
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _export_response(content: bytes, filename: str) -> HttpResponse:
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


class MonthExportView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = ("reports.export",)

    def get(self, request):
        month_id = request.query_params.get("calendar_month_id")
        if not month_id or not month_id.isdecimal():
            return Response(
                {"detail": "calendar_month_id must be provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        employee_id = request.query_params.get("employee_id")
        if employee_id and not employee_id.isdecimal():
            return Response({"detail": "employee_id must be a number."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            content = month_workbook(
                actor=request.user,
                employee_id=int(employee_id) if employee_id else None,
                calendar_month_id=int(month_id),
            )
        except DjangoValidationError as error:
            detail = error.message_dict if hasattr(error, "message_dict") else error.messages
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
        except CalendarMonth.DoesNotExist as error:
            raise Http404 from error
        return _export_response(content, f"work-month-{month_id}.xlsx")


class YearExportView(APIView):
    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange, HasRequiredPermission]
    required_permission = ("reports.export",)

    def get(self, request):
        year = request.query_params.get("bs_year")
        if not year or not year.isdecimal():
            return Response({"detail": "bs_year must be provided as a number."}, status=status.HTTP_400_BAD_REQUEST)
        employee_id = request.query_params.get("employee_id")
        if employee_id and not employee_id.isdecimal():
            return Response({"detail": "employee_id must be a number."}, status=status.HTTP_400_BAD_REQUEST)
        content = year_workbook(
            actor=request.user,
            employee_id=int(employee_id) if employee_id else None,
            bs_year=int(year),
        )
        return _export_response(content, f"work-year-{year}.xlsx")
