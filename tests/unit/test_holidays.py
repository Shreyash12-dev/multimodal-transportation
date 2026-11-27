"""is_holiday / event_flag / day_type (app/data/holidays.py)."""

from __future__ import annotations

import datetime as dt

from app.data.holidays import HolidayCalendar, HolidayEvent
from app.utils.time import IST

CAL = HolidayCalendar(
    [
        HolidayEvent(dt.date(2026, 11, 10), "public_holiday", "Diwali (Balipratipada)", "festival_major"),
        HolidayEvent(dt.date(2026, 11, 11), "state_office_holiday", "Bhaubeej", "festival"),
        HolidayEvent(dt.date(2026, 9, 16), "festival", "Ganeshotsav", "festival_major", city="pune"),
        HolidayEvent(dt.date(2026, 9, 16), "exam", "Exam", "exam", city="pune"),
        HolidayEvent(dt.date(2026, 2, 19), "public_holiday", "Shivaji Jayanti", "festival"),
        HolidayEvent(dt.date(2026, 3, 2), "public_holiday", "Local holiday", "none", city="mumbai"),
    ]
)


def test_public_holiday_and_day_type() -> None:
    demo = dt.datetime(2026, 11, 10, 7, 40, tzinfo=IST)
    assert CAL.is_holiday(demo, "pune") and CAL.day_type(demo, "pune") == "holiday"
    assert CAL.event_flag(demo.date(), "pune") == "festival_major"


def test_state_office_holiday_is_not_a_transit_holiday() -> None:
    d = dt.datetime(2026, 11, 11, 9, 0, tzinfo=IST)
    assert not CAL.is_holiday(d, "pune")
    assert CAL.day_type(d, "pune") == "weekday" and CAL.event_flag(d, "pune") == "festival"


def test_city_specific_rows() -> None:
    assert CAL.event_flag(dt.date(2026, 9, 16), "pune") == "festival_major"  # strongest flag wins
    assert CAL.event_flag(dt.date(2026, 9, 16), "mumbai") == "none"
    assert CAL.is_holiday(dt.date(2026, 3, 2), "mumbai") and not CAL.is_holiday(dt.date(2026, 3, 2), "pune")


def test_ordinary_days_and_empty_calendar() -> None:
    sat = dt.datetime(2026, 11, 14, 10, 0, tzinfo=IST)
    assert CAL.day_type(sat, "pune") == "saturday"
    assert HolidayCalendar().day_type(dt.datetime(2026, 11, 10, 8, 0, tzinfo=IST)) == "weekday"
    assert HolidayCalendar().event_flag(dt.date(2026, 11, 10)) == "none"


def test_utc_datetime_uses_the_ist_date() -> None:
    late_utc = dt.datetime(2026, 11, 9, 20, 0, tzinfo=dt.UTC)  # 01:30 IST on 10 Nov
    assert CAL.is_holiday(late_utc, "pune")
