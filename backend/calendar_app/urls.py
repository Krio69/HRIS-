from django.urls import path

from calendar_app.views import CompanyCalendarView, HolidayDetailView, HolidaysView

urlpatterns = [
    path("", CompanyCalendarView.as_view(), name="company-calendar"),
    path("months/<int:month_id>/", CompanyCalendarView.as_view(), name="company-calendar-month"),
    path("holidays/", HolidaysView.as_view(), name="company-holidays"),
    path("holidays/<int:holiday_id>/", HolidayDetailView.as_view(), name="company-holiday"),
]
