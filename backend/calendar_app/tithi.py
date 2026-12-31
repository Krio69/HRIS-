"""Lunar day (tithi) for each day of BS 2083, as printed in Nepali calendars.

Copied from published calendars and not calculated: the traditional Nepali method can differ
from modern astronomy by a day. Add a table for each new year when its calendar is published.
"""

# 1 to 15 is the bright half ending at Purnima; 16 to 30 is the dark half ending at Aunsi.
TITHI_2083 = (
    "27 28 29 30 1 2 3 4 5 7 8 9 10 11 12 13 14 15 16 17 18 19 19 20 21 22 23 24 25 26 27",  # Baisakh
    "28 30 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29",  # Jestha
    "30 1 3 4 5 6 7 8 9 10 11 12 13 14 15 16 16 17 18 19 20 21 22 23 24 26 27 28 29 30 1 2",  # Ashadh
    "3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 29 30 1 2 3 4",  # Shrawan
    "5 6 7 8 9 10 11 12 12 13 14 15 16 17 18 19 21 22 23 24 25 26 27 28 29 30 1 2 3 4 5",  # Bhadra
    "6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 25 26 27 28 29 30 1 2 3 4 5 6 7",  # Ashoj
    "8 8 9 10 11 12 13 14 15 16 17 19 20 21 22 23 24 25 26 27 28 29 30 1 2 3 4 5 6 7",  # Kartik
    "8 9 10 11 12 13 14 15 16 17 18 19 20 21 23 24 25 26 27 28 29 30 1 1 2 3 4 5 6",  # Mangsir
    "7 8 9 10 11 12 13 14 15 17 18 19 20 21 22 23 24 25 26 27 28 29 30 1 2 3 3 4 5 6",  # Poush
    "7 8 9 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 1 2 3 4 5 6",  # Magh
    "7 8 9 10 11 12 13 14 16 17 18 19 20 21 22 23 24 25 26 26 27 28 29 30 1 2 3 4 5 6",  # Falgun
    "7 8 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 1 2 3 4 5 6 7",  # Chaitra
)

NAMES = (
    "Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami",
    "Ashtami", "Navami", "Dashami", "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi",
)


def _name(number: int) -> str:
    if number == 15:
        return "Purnima"
    if number == 30:
        return "Aunsi"
    return NAMES[(number - 1) % 15]


_BY_YEAR = {2083: [[_name(int(number)) for number in month.split()] for month in TITHI_2083]}


def tithi_name(bs_year: int, month_number: int, bs_day: int) -> str:
    """Return a name such as "Ekadashi", or "" for a year without a table."""
    try:
        return _BY_YEAR[bs_year][month_number - 1][bs_day - 1]
    except (KeyError, IndexError):
        return ""
