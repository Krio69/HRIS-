from rest_framework import serializers

from calendar_app.models import CalendarDay, CalendarMonth, Holiday
from calendar_app.tithi import tithi_name


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ("id", "ad_date", "name", "notes")


class MonthSerializer(serializers.ModelSerializer):
    class Meta:
        model = CalendarMonth
        fields = ("id", "bs_year", "month_number", "name", "ad_start", "ad_end")


class DaySerializer(serializers.ModelSerializer):
    day_type = serializers.SerializerMethodField()
    holiday = HolidaySerializer(read_only=True)
    tithi = serializers.SerializerMethodField()

    class Meta:
        model = CalendarDay
        fields = ("ad_date", "bs_day", "weekday", "is_weekend", "day_type", "holiday", "tithi")

    def get_day_type(self, day) -> str:
        if day.holiday_id:
            return "holiday"
        return "weekend" if day.is_weekend else "working"

    def get_tithi(self, day) -> str:
        return tithi_name(day.bs_year, day.bs_month.month_number, day.bs_day)


class UpcomingHolidaySerializer(DaySerializer):
    bs_month = serializers.CharField(source="bs_month.name")

    class Meta(DaySerializer.Meta):
        fields = (*DaySerializer.Meta.fields, "bs_month", "bs_year")
