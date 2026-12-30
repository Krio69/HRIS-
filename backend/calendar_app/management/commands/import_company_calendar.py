from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from audit.services import record_event
from calendar_app.models import CalendarDay, CalendarMonth, Holiday
from calendar_app.services import BS_YEAR, sync_calendar_2083
from calendar_app.workbook import read_workbook_calendar

DEFAULT_WORKBOOK = "Kripesh Bhele - Work Sheet (Year 2083).xlsx"
# The workbook highlights holidays without naming them.
UNNAMED_HOLIDAY = "Company holiday"
SOURCE_NOTE = "Marked in the NRS Work Sheet 2083, which does not name this holiday."


def _month_ranges() -> dict[str, tuple]:
    return {
        month.name: (month.ad_start, month.ad_end)
        for month in CalendarMonth.objects.filter(bs_year=BS_YEAR)
    }


class Command(BaseCommand):
    help = (
        "Preview, or with --apply save, BS 2083 dates and holidays from the NRS "
        "workbook. Existing holidays are never changed."
    )

    def add_arguments(self, parser):
        parser.add_argument("--workbook", default=str(settings.PROJECT_ROOT / DEFAULT_WORKBOOK))
        parser.add_argument("--apply", action="store_true", help="Save the previewed changes.")

    def handle(self, *args, **options):
        path = Path(options["workbook"])
        if not path.is_file():
            raise CommandError(f"Workbook not found: {path}")
        source = read_workbook_calendar(path)
        if source.errors:
            raise CommandError("Workbook check failed:\n" + "\n".join(source.errors))
        for warning in source.warnings:
            self.stdout.write(self.style.WARNING(f"Source typo ignored: {warning}"))

        with transaction.atomic():
            before = _month_ranges()
            sync_calendar_2083()
            for name, dates in _month_ranges().items():
                if before.get(name) != dates:
                    old = " to ".join(map(str, before[name])) if name in before else "missing"
                    self.stdout.write(f"{name}: {old} -> {dates[0]} to {dates[1]}")
            created = 0
            for ad_date in source.holidays:
                holiday, is_new = Holiday.objects.get_or_create(
                    ad_date=ad_date,
                    defaults={"name": UNNAMED_HOLIDAY, "notes": SOURCE_NOTE},
                )
                day = CalendarDay.objects.select_related("bs_month").get(ad_date=ad_date)
                state = "new" if is_new else f"kept as '{holiday.name}'"
                self.stdout.write(f"Holiday {day.bs_month.name} {day.bs_day} ({ad_date}): {state}")
                if is_new:
                    created += 1
                    record_event(
                        actor=None,
                        action="calendar.holiday_imported",
                        subject=holiday,
                        details={"ad_date": ad_date.isoformat(), "source": path.name},
                    )
            if not options["apply"]:
                transaction.set_rollback(True)

        verb = "Saved" if options["apply"] else "Preview only, nothing saved. Would add"
        self.stdout.write(self.style.SUCCESS(f"{verb} {created} holidays."))
