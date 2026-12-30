from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCompletedInitialPasswordChange, HasRequiredPermission
from accounts.role_services import has_permission
from calendar_app.models import CalendarMonth, Holiday
from calendar_app.serializers import (
    DaySerializer,
    HolidaySerializer,
    MonthSerializer,
    UpcomingHolidaySerializer,
)
from calendar_app.services import (
    create_holiday,
    delete_holiday,
    month_days,
    month_for_date,
    upcoming_holidays,
    update_holiday,
)


def _service_error(error: DjangoValidationError) -> Response:
    detail = error.message_dict if hasattr(error, "message_dict") else {"detail": error.messages}
    return Response(detail, status=status.HTTP_400_BAD_REQUEST)


class CompanyCalendarView(APIView):
    """Any signed-in user may read the company calendar."""

    permission_classes = [IsAuthenticated, HasCompletedInitialPasswordChange]

    def get(self, request, month_id: int | None = None):
        today = timezone.localdate()
        if month_id is None:
            month = month_for_date(today)
        else:
            month = get_object_or_404(CalendarMonth, pk=month_id)
        months = list(CalendarMonth.objects.order_by("ad_start"))
        days = month_days(month) if month else []
        return Response(
            {
                "today": today,
                "month": MonthSerializer(month).data if month else None,
                "months": MonthSerializer(months, many=True).data,
                "days": DaySerializer(days, many=True).data,
                "upcoming_holidays": UpcomingHolidaySerializer(
                    upcoming_holidays(), many=True
                ).data,
                "can_manage": has_permission(request.user, "calendar.manage"),
            }
        )


class HolidaysView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasCompletedInitialPasswordChange,
        HasRequiredPermission,
    ]
    required_permission = "calendar.manage"

    def post(self, request):
        serializer = HolidaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            holiday = create_holiday(actor=request.user, **serializer.validated_data)
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(HolidaySerializer(holiday).data, status=status.HTTP_201_CREATED)


class HolidayDetailView(APIView):
    permission_classes = HolidaysView.permission_classes
    required_permission = "calendar.manage"

    def patch(self, request, holiday_id: int):
        holiday = get_object_or_404(Holiday, pk=holiday_id)
        serializer = HolidaySerializer(holiday, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            holiday = update_holiday(
                actor=request.user,
                holiday=holiday,
                changes=serializer.validated_data,
            )
        except DjangoValidationError as error:
            return _service_error(error)
        return Response(HolidaySerializer(holiday).data)

    def delete(self, request, holiday_id: int):
        delete_holiday(actor=request.user, holiday=get_object_or_404(Holiday, pk=holiday_id))
        return Response(status=status.HTTP_204_NO_CONTENT)
