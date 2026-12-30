from django.contrib import admin

from calendar_app.models import CalendarDay, CalendarMonth, CalendarWeek, Holiday


@admin.register(Holiday)
class HolidayAdmin(admin.ModelAdmin):
    list_display = ("name", "ad_date", "notes")
    list_filter = ("ad_date",)
    search_fields = ("name",)


admin.site.register(CalendarMonth)
admin.site.register(CalendarWeek)
admin.site.register(CalendarDay)
