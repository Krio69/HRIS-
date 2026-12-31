from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import User
from accounts.role_services import require_permission
from audit.services import record_event
from calendar_app.models import CalendarDay, CalendarMonth, CalendarWeek, Holiday

BS_YEAR = 2083
START_DATE = date(2026, 4, 14)
# Month lengths as printed in the NRS "Work Sheet (Year 2083)" workbook.
MONTHS = (
    ("Baisakh", 31),
    ("Jestha", 31),
    ("Ashadh", 32),
    ("Shrawan", 31),
    ("Bhadra", 31),
    ("Ashoj", 31),
    ("Kartik", 30),
    ("Mangsir", 29),
    ("Poush", 30),
    ("Magh", 29),
    ("Falgun", 30),
    ("Chaitra", 30),
)


def bs_weekday(ad_date: date) -> int:
    """Return the weekday number used by CalendarDay, where Sunday is 0."""
    return (ad_date.weekday() + 1) % 7


@transaction.atomic
def sync_calendar_2083() -> int:
    """Create or correct BS 2083 while keeping month and week identities.

    Plans, attendance and evaluations reference months and weeks, so those rows
    are updated in place. Day rows are referenced by nothing and are rebuilt.
    Holidays are never changed. Returns the number of days.
    """
    day_rows = []
    month_start = START_DATE
    for month_number, (name, day_count) in enumerate(MONTHS, start=1):
        month, _ = CalendarMonth.objects.update_or_create(
            bs_year=BS_YEAR,
            month_number=month_number,
            defaults={
                "name": name,
                "ad_start": month_start,
                "ad_end": month_start + timedelta(days=day_count - 1),
            },
        )
        for offset in range(day_count):
            ad_date = month_start + timedelta(days=offset)
            weekday = bs_weekday(ad_date)
            day_rows.append(
                CalendarDay(
                    ad_date=ad_date,
                    bs_year=BS_YEAR,
                    bs_month=month,
                    bs_day=offset + 1,
                    weekday=weekday,
                    is_weekend=weekday == CalendarDay.Weekday.SATURDAY,
                )
            )
        month_start += timedelta(days=day_count)

    holidays = {
        holiday.ad_date: holiday
        for holiday in Holiday.objects.filter(ad_date__range=(START_DATE, day_rows[-1].ad_date))
    }
    for day in day_rows:
        day.holiday = holidays.get(day.ad_date)
    CalendarDay.objects.filter(bs_year=BS_YEAR).delete()
    CalendarDay.objects.bulk_create(day_rows)

    week_start = START_DATE - timedelta(days=bs_weekday(START_DATE))
    week_number = 1
    while week_start < month_start:
        CalendarWeek.objects.update_or_create(
            bs_year=BS_YEAR,
            week_number=week_number,
            defaults={
                "start_date": week_start,
                "end_date": week_start + timedelta(days=5),
            },
        )
        week_start += timedelta(days=7)
        week_number += 1
    return len(day_rows)


def month_for_date(ad_date: date) -> CalendarMonth | None:
    """Return the month containing a date, or the nearest configured month."""
    months = CalendarMonth.objects.all()
    return (
        months.filter(ad_start__lte=ad_date, ad_end__gte=ad_date).first()
        or months.filter(ad_start__lte=ad_date).order_by("-ad_start").first()
        or months.order_by("ad_start").first()
    )


def month_days(month: CalendarMonth) -> QuerySet[CalendarDay]:
    """Return a month's stored days in date order."""
    return month.days.select_related("holiday", "bs_month").order_by("ad_date")


def upcoming_holidays(limit: int = 5) -> QuerySet[CalendarDay]:
    """Return the next stored company holidays, including today."""
    return (
        CalendarDay.objects.filter(
            holiday__isnull=False,
            ad_date__gte=timezone.localdate(),
        )
        .select_related("holiday", "bs_month")
        .order_by("ad_date")[:limit]
    )


def _holiday_details(holiday: Holiday) -> dict[str, str]:
    return {
        "ad_date": holiday.ad_date.isoformat(),
        "name": holiday.name,
        "notes": holiday.notes,
    }


def _save_holiday(holiday: Holiday) -> Holiday:
    if not CalendarDay.objects.filter(ad_date=holiday.ad_date).exists():
        raise ValidationError({"ad_date": "This date is outside the company calendar."})
    holiday.name = holiday.name.strip()
    holiday.notes = holiday.notes.strip()
    holiday.full_clean()
    holiday.save()
    return holiday


@transaction.atomic
def create_holiday(*, actor: User, ad_date: date, name: str, notes: str = "") -> Holiday:
    """Add a company holiday to a stored calendar date."""
    require_permission(actor, "calendar.manage")
    holiday = _save_holiday(Holiday(ad_date=ad_date, name=name, notes=notes))
    record_event(
        actor=actor,
        action="calendar.holiday_created",
        subject=holiday,
        details=_holiday_details(holiday),
    )
    return holiday


@transaction.atomic
def update_holiday(*, actor: User, holiday: Holiday, changes: dict[str, object]) -> Holiday:
    """Change a holiday's date, name or description and audit both versions."""
    require_permission(actor, "calendar.manage")
    holiday = Holiday.objects.select_for_update().get(pk=holiday.pk)
    before = _holiday_details(holiday)
    for field, value in changes.items():
        setattr(holiday, field, value)
    holiday = _save_holiday(holiday)
    after = _holiday_details(holiday)
    if after != before:
        record_event(
            actor=actor,
            action="calendar.holiday_updated",
            subject=holiday,
            details={"before": before, "after": after},
        )
    return holiday


@transaction.atomic
def delete_holiday(*, actor: User, holiday: Holiday) -> None:
    """Remove a holiday mark; the calendar day and audit history remain."""
    require_permission(actor, "calendar.manage")
    record_event(
        actor=actor,
        action="calendar.holiday_deleted",
        subject=holiday,
        details=_holiday_details(holiday),
    )
    holiday.delete()
