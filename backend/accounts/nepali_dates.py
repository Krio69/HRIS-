"""Convert between Nepali (BS) and English (AD) dates.

BS months have no fixed length, so conversion needs a table. The form receives the same
table from the API, so its live conversion always agrees with the check made here.
"""
import json
from datetime import date, timedelta
from pathlib import Path

from django.utils import timezone

MONTH_LENGTHS = {
    int(year): lengths
    for year, lengths in json.loads(
        (Path(__file__).parent / "data" / "bs_month_lengths.json").read_text(encoding="utf-8")
    ).items()
}
FIRST_YEAR = min(MONTH_LENGTHS)
FIRST_DAY = date(1943, 4, 14)  # 2000-01-01 BS


def bs_to_ad(text: str) -> str:
    """Return the AD date for a BS date (both YYYY-MM-DD), or "" when there is no such day."""
    try:
        year, month, day = (int(part) for part in text.split("-"))
        lengths = MONTH_LENGTHS[year]
    except (ValueError, KeyError):
        return ""
    if not (1 <= month <= 12 and 1 <= day <= lengths[month - 1]):
        return ""
    days = sum(sum(MONTH_LENGTHS[earlier]) for earlier in range(FIRST_YEAR, year))
    return (FIRST_DAY + timedelta(days=days + sum(lengths[: month - 1]) + day - 1)).isoformat()


def ad_to_bs(text: str) -> str:
    """Return the BS date for an AD date, or "" outside the years in the table."""
    try:
        days = (date.fromisoformat(text) - FIRST_DAY).days
    except ValueError:
        return ""
    if days < 0:
        return ""
    for year, lengths in sorted(MONTH_LENGTHS.items()):
        for month, length in enumerate(lengths, start=1):
            if days < length:
                return f"{year}-{month:02d}-{days + 1:02d}"
            days -= length
    return ""


def current_bs_year() -> int:
    return int(ad_to_bs(timezone.localdate().isoformat())[:4])
