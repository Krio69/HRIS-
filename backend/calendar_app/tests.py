from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from openpyxl import Workbook
from openpyxl.styles import PatternFill
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent
from calendar_app.models import CalendarDay, CalendarMonth, CalendarWeek, Holiday
from calendar_app.services import MONTHS, START_DATE
from calendar_app.tithi import TITHI_2083, tithi_name
from planning.models import MonthlyPlan


@pytest.mark.django_db
def test_seed_calendar_builds_bs_2083_and_sunday_to_friday_weeks():
    call_command("seed_calendar_2083")

    assert CalendarMonth.objects.filter(bs_year=2083).count() == 12
    assert CalendarDay.objects.filter(bs_year=2083).count() == 365
    assert CalendarDay.objects.filter(ad_date=date(2026, 4, 14), bs_day=1).exists()
    assert CalendarDay.objects.filter(ad_date=date(2027, 4, 13), bs_month__month_number=12).exists()
    assert CalendarDay.objects.filter(weekday=CalendarDay.Weekday.SATURDAY, is_weekend=False).count() == 0
    assert CalendarWeek.objects.filter(bs_year=2083).exclude(start_date__week_day=1).count() == 0
    assert CalendarWeek.objects.filter(bs_year=2083).exclude(end_date__week_day=6).count() == 0


@pytest.mark.django_db
def test_reseeding_retains_admin_edited_holidays():
    holiday = Holiday.objects.create(ad_date=date(2026, 4, 14), name="New Year", notes="Approved")

    call_command("seed_calendar_2083")
    call_command("seed_calendar_2083")

    seeded_day = CalendarDay.objects.get(ad_date=holiday.ad_date)
    assert seeded_day.holiday == holiday
    assert seeded_day.holiday_name == "New Year"


@pytest.mark.django_db
def test_seed_matches_workbook_month_lengths_and_weekdays():
    call_command("seed_calendar_2083")

    starts = {
        month.month_number: month.ad_start
        for month in CalendarMonth.objects.filter(bs_year=2083)
    }
    assert starts[6] == date(2026, 9, 17)
    assert starts[7] == date(2026, 10, 18)
    assert starts[9] == date(2026, 12, 16)
    assert starts[12] == date(2027, 3, 15)
    for day in CalendarDay.objects.all():
        assert day.weekday == (day.ad_date.weekday() + 1) % 7
        assert day.is_weekend == (day.ad_date.weekday() == 5)


@pytest.mark.django_db
def test_reseeding_corrects_dates_without_replacing_months_or_weeks():
    call_command("seed_calendar_2083")
    month_ids = list(CalendarMonth.objects.values_list("pk", flat=True))
    week_ids = list(CalendarWeek.objects.values_list("pk", flat=True))
    kartik = CalendarMonth.objects.get(bs_year=2083, month_number=7)
    user = create_test_user()
    plan = MonthlyPlan.objects.create(
        employee=EmployeeProfile.objects.create(user=user),
        calendar_month=kartik,
    )
    CalendarMonth.objects.filter(pk=kartik.pk).update(ad_start=date(2026, 10, 17))

    call_command("seed_calendar_2083")

    assert list(CalendarMonth.objects.values_list("pk", flat=True)) == month_ids
    assert list(CalendarWeek.objects.values_list("pk", flat=True)) == week_ids
    plan.refresh_from_db()
    assert plan.calendar_month.ad_start == date(2026, 10, 18)
    assert CalendarDay.objects.count() == 365


@pytest.mark.django_db
def test_saving_a_holiday_moves_its_calendar_day_link():
    call_command("seed_calendar_2083")
    holiday = Holiday.objects.create(ad_date=date(2026, 5, 1), name="Test holiday")
    assert CalendarDay.objects.get(ad_date=date(2026, 5, 1)).holiday == holiday
    holiday.ad_date = date(2026, 5, 4)
    holiday.save()
    assert CalendarDay.objects.get(ad_date=date(2026, 5, 1)).holiday is None
    assert CalendarDay.objects.get(ad_date=date(2026, 5, 4)).holiday == holiday


def _client(group):
    user = create_test_user(must_change_password=False)
    user.groups.add(Group.objects.get(name=group))
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.mark.django_db
def test_calendar_api_returns_stored_days_and_navigable_months():
    call_command("seed_calendar_2083")
    # 1 May 2026 is a Friday and 2 May 2026 is a Saturday.
    Holiday.objects.create(ad_date=date(2026, 5, 1), name="Friday holiday", notes="Office closed")
    Holiday.objects.create(ad_date=date(2026, 5, 2), name="Saturday holiday")
    client = _client("Employee")

    current = client.get("/api/calendar/").data
    assert len(current["months"]) == 12
    assert current["can_manage"] is False

    baisakh = client.get(f"/api/calendar/months/{current['months'][0]['id']}/").data
    days = {day["ad_date"]: day for day in baisakh["days"]}
    assert len(days) == 31
    assert days["2026-04-14"]["bs_day"] == 1
    assert days["2026-04-14"]["tithi"] == "Dwadashi"
    assert days["2026-05-01"]["day_type"] == "holiday"
    assert days["2026-05-01"]["holiday"]["name"] == "Friday holiday"
    assert days["2026-05-01"]["holiday"]["notes"] == "Office closed"
    assert days["2026-05-02"]["is_weekend"] is True
    assert days["2026-05-02"]["day_type"] == "holiday"
    assert days["2026-05-03"]["day_type"] == "working"
    assert days["2026-05-08"]["day_type"] == "working"
    assert days["2026-05-09"]["day_type"] == "weekend"
    assert client.get("/api/calendar/months/999999/").status_code == 404
    assert APIClient().get("/api/calendar/").status_code == 403


@pytest.mark.django_db
def test_calendar_api_handles_an_empty_calendar():
    response = _client("Employee").get("/api/calendar/")
    assert response.status_code == 200
    assert response.data["month"] is None
    assert response.data["days"] == []


@pytest.mark.django_db
def test_upcoming_holidays_start_from_today(monkeypatch):
    call_command("seed_calendar_2083")
    for day in (1, 4, 5):
        Holiday.objects.create(ad_date=date(2026, 5, day), name=f"Holiday {day}")
    monkeypatch.setattr("calendar_app.services.timezone.localdate", lambda: date(2026, 5, 4))
    upcoming = _client("Employee").get("/api/calendar/").data["upcoming_holidays"]
    assert [item["holiday"]["name"] for item in upcoming] == ["Holiday 4", "Holiday 5"]
    assert upcoming[0]["bs_month"] == "Baisakh"


@pytest.mark.django_db
def test_hr_manages_holidays_with_audit_and_without_duplicates():
    call_command("seed_calendar_2083")
    client = _client("HR Administrator")
    payload = {"ad_date": "2026-05-01", "name": "Test holiday", "notes": "Closed"}

    created = client.post("/api/calendar/holidays/", payload, format="json")
    assert created.status_code == 201
    assert client.post("/api/calendar/holidays/", payload, format="json").status_code == 400
    outside = client.post(
        "/api/calendar/holidays/", {**payload, "ad_date": "2030-01-01"}, format="json"
    )
    assert outside.status_code == 400
    assert Holiday.objects.count() == 1

    url = f"/api/calendar/holidays/{created.data['id']}/"
    assert client.patch(url, {"name": "Renamed"}, format="json").data["name"] == "Renamed"
    assert client.delete(url).status_code == 204
    assert CalendarDay.objects.get(ad_date=date(2026, 5, 1)).holiday is None
    assert list(
        AuditEvent.objects.filter(action__startswith="calendar.")
        .order_by("pk")
        .values_list("action", flat=True)
    ) == ["calendar.holiday_created", "calendar.holiday_updated", "calendar.holiday_deleted"]


@pytest.mark.django_db
@pytest.mark.parametrize("group", ["Employee", "Supervisor", "Department Head"])
def test_unauthorized_users_cannot_modify_holidays(group):
    call_command("seed_calendar_2083")
    holiday = Holiday.objects.create(ad_date=date(2026, 5, 1), name="Original")
    client = _client(group)
    url = f"/api/calendar/holidays/{holiday.pk}/"
    payload = {"ad_date": "2026-05-04", "name": "Changed"}
    assert client.post("/api/calendar/holidays/", payload, format="json").status_code == 403
    assert client.patch(url, payload, format="json").status_code == 403
    assert client.delete(url).status_code == 403
    holiday.refresh_from_db()
    assert holiday.name == "Original"


def _write_workbook(path, holidays, ashoj_days=31):
    """Build a workbook with the same calendar layout as the NRS work sheet."""
    workbook = Workbook()
    workbook.create_sheet()
    month_start = START_DATE
    for name, day_count in MONTHS:
        sheet = workbook.create_sheet(name)
        printed_days = ashoj_days if name == "Ashoj" else day_count
        for header_row in (5, 14):
            sheet.cell(header_row, 15, "Sun")
            row = header_row + 1
            for offset in range(printed_days):
                ad_date = month_start + timedelta(days=offset)
                column = 15 + (ad_date.weekday() + 1) % 7
                value = offset + 1 if header_row == 5 else ad_date.day
                cell = sheet.cell(row, column, value)
                if ad_date in holidays:
                    cell.fill = PatternFill("solid", fgColor="FFFFFF00")
                if column == 21:
                    row += 1
        month_start += timedelta(days=day_count)
    workbook.save(path)
    return str(path)


@pytest.mark.django_db
def test_workbook_import_previews_then_saves_once_and_keeps_named_holidays(tmp_path):
    source = _write_workbook(tmp_path / "source.xlsx", {date(2026, 5, 1), date(2026, 5, 4), date(2026, 10, 18)})
    named = Holiday.objects.create(ad_date=date(2026, 5, 1), name="Named by HR")

    call_command("import_company_calendar", workbook=source)
    assert Holiday.objects.count() == 1
    assert not CalendarMonth.objects.exists()

    for _ in range(2):
        call_command("import_company_calendar", workbook=source, apply=True)
    assert Holiday.objects.count() == 3
    named.refresh_from_db()
    assert named.name == "Named by HR"
    imported = CalendarDay.objects.select_related("holiday", "bs_month").get(
        ad_date=date(2026, 10, 18)
    )
    assert (imported.bs_month.name, imported.bs_day) == ("Kartik", 1)
    assert imported.holiday_name == "Dashain: Maha Ashtami"
    unlisted = Holiday.objects.get(ad_date=date(2026, 5, 4))
    assert unlisted.name == "Company holiday"
    assert "does not name" in unlisted.notes


def test_tithi_table_covers_every_day_of_2083_in_order():
    numbers = [[int(number) for number in month.split()] for month in TITHI_2083]
    assert [len(month) for month in numbers] == [days for _, days in MONTHS]
    year = [number for month in numbers for number in month]
    # A tithi can repeat or be skipped, but never go backwards.
    assert all((after - before) % 30 in (0, 1, 2) for before, after in zip(year, year[1:]))
    assert tithi_name(2083, 10, 1) == "Saptami"  # Maghe Sankranti
    assert tithi_name(2083, 1, 18) == "Purnima"  # Buddha Jayanti
    assert tithi_name(2083, 7, 23) == "Aunsi"  # Day after Laxmi Puja
    assert tithi_name(2084, 1, 1) == ""


@pytest.mark.django_db
def test_workbook_import_refuses_a_conflicting_calendar(tmp_path):
    source = _write_workbook(tmp_path / "source.xlsx", set(), ashoj_days=30)
    with pytest.raises(CommandError, match="Ashoj"):
        call_command("import_company_calendar", workbook=source, apply=True)
    assert not CalendarMonth.objects.exists()
