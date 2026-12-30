"""Read the reference calendar printed in the NRS Work Sheet (Year 2083)."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from openpyxl import load_workbook

from calendar_app.services import MONTHS, START_DATE, bs_weekday

FIRST_MONTH_SHEET = 2
SUNDAY_COLUMN = 15
SATURDAY_COLUMN = SUNDAY_COLUMN + 6
GRID_ROWS = 8
# The workbook's User Guideline: "yellow highlights mark holidays".
HOLIDAY_FILL = "FFFFFF00"


@dataclass
class WorkbookCalendar:
    holidays: list[date] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _grid_cells(sheet, header_row: int) -> list:
    return [
        cell
        for row in sheet.iter_rows(
            min_row=header_row + 1,
            max_row=header_row + GRID_ROWS,
            min_col=SUNDAY_COLUMN,
            max_col=SATURDAY_COLUMN,
        )
        for cell in row
        if isinstance(cell.value, (int, float))
    ]


def _is_holiday(cell) -> bool:
    return (
        cell.fill.fill_type == "solid"
        and cell.fill.fgColor.type == "rgb"
        and cell.fill.fgColor.rgb == HOLIDAY_FILL
    )


def read_workbook_calendar(path: Path) -> WorkbookCalendar:
    """Check every month grid against the BS mapping and collect holiday dates."""
    result = WorkbookCalendar()
    workbook = load_workbook(path, data_only=True)
    sheets = workbook.worksheets[FIRST_MONTH_SHEET:FIRST_MONTH_SHEET + len(MONTHS)]
    if len(sheets) != len(MONTHS):
        result.errors.append("The workbook does not contain twelve month sheets.")
        return result

    month_start = START_DATE
    for (name, day_count), sheet in zip(MONTHS, sheets, strict=True):
        dates = [month_start + timedelta(days=offset) for offset in range(day_count)]
        month_start += timedelta(days=day_count)
        headers = [
            row
            for row in range(1, 40)
            if str(sheet.cell(row, SUNDAY_COLUMN).value).strip() == "Sun"
        ]
        if len(headers) != 2:
            result.errors.append(f"{name}: expected one BS and one AD calendar grid.")
            continue
        bs_cells, ad_cells = (_grid_cells(sheet, row) for row in headers)
        if [cell.value for cell in bs_cells] != list(range(1, day_count + 1)):
            result.errors.append(f"{name}: BS day numbers do not match {day_count} days.")
            continue
        if [cell.column - SUNDAY_COLUMN for cell in bs_cells] != [bs_weekday(d) for d in dates]:
            result.errors.append(f"{name}: BS weekdays do not match the AD dates.")
            continue
        if len(ad_cells) != day_count:
            result.errors.append(f"{name}: the BS and AD grids have different lengths.")
            continue
        for ad_date, bs_cell, ad_cell in zip(dates, bs_cells, ad_cells, strict=True):
            if ad_cell.value != ad_date.day:
                result.warnings.append(
                    f"{name} {int(bs_cell.value)}: cell {ad_cell.coordinate} shows "
                    f"{int(ad_cell.value)}, expected {ad_date.day} ({ad_date})."
                )
            if _is_holiday(bs_cell) != _is_holiday(ad_cell):
                result.errors.append(
                    f"{name} {int(bs_cell.value)}: only one grid marks a holiday."
                )
            elif _is_holiday(bs_cell):
                result.holidays.append(ad_date)
    return result
