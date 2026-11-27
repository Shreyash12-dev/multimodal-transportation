"""(+) is_holiday, event_flag and day_type lookup over holidays_events (dataset D7).

- is_holiday: a public_holiday row for the date, either state-wide (city NULL) or for that city.
  state_office_holiday (e.g. Bhaubeej 2026, government offices only) does NOT make the day a holiday for
  transit.
- event_flag: the strongest flag of all rows that day (festival_major > festival > event > exam > none); exam
windows
  and festivals such as Ganeshotsav raise crowds without being holidays.
- day_type: weekday / saturday / sunday / holiday - the key used by headways, the crowd cache and the stubs.
HolidayCalendar is pure (built from DB rows or processed/holidays_events.csv); an empty calendar means "no
holidays
known", never an error.
"""

from __future__ import annotations

import csv
import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from app.data.cache import DayType
from app.data.cache import day_type as _day_type
from app.utils.time import IST

FLAG_PRIORITY: Final = {"festival_major": 4, "festival": 3, "event": 2, "exam": 1, "none": 0}
HOLIDAY_KINDS: Final = frozenset({"public_holiday"})


@dataclass(frozen=True)
class HolidayEvent:
    date: dt.date
    kind: str
    name: str
    event_flag: str = "none"
    city: str | None = None


def _as_date(value: dt.date | dt.datetime) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.astimezone(IST).date() if value.tzinfo else value.date()
    return value


class HolidayCalendar:
    def __init__(self, events: Iterable[HolidayEvent] = ()) -> None:
        self._by_date: dict[dt.date, list[HolidayEvent]] = defaultdict(list)
        for e in events:
            self._by_date[e.date].append(e)

    def __len__(self) -> int:
        return sum(len(v) for v in self._by_date.values())

    def events_on(self, day: dt.date | dt.datetime, city: str | None = None) -> list[HolidayEvent]:
        d = _as_date(day)
        return [e for e in self._by_date.get(d, []) if e.city is None or city is None or e.city == city]

    def is_holiday(self, day: dt.date | dt.datetime, city: str | None = None) -> bool:
        return any(e.kind in HOLIDAY_KINDS for e in self.events_on(day, city))

    def event_flag(self, day: dt.date | dt.datetime, city: str | None = None) -> str:
        flags = [e.event_flag for e in self.events_on(day, city)]
        return max(flags, key=lambda f: FLAG_PRIORITY.get(f, 0), default="none")

    def day_type(self, when: dt.datetime, city: str | None = None) -> DayType:
        return _day_type(when, self.is_holiday(when, city))


def _field(row: Any, key: str) -> Any:
    """Column of a dict (CSV) or a SQLAlchemy row."""
    return row.get(key) if isinstance(row, dict) else getattr(row, key, None)


def event_from_row(row: Any) -> HolidayEvent:
    def get(key: str) -> Any:
        return _field(row, key)

    d = get("date")
    return HolidayEvent(
        date=d if isinstance(d, dt.date) else dt.date.fromisoformat(str(d)),
        kind=str(get("kind")),
        name=str(get("name")),
        event_flag=str(get("event_flag") or "none"),
        city=get("city") or None,
    )


def load_csv(path: Path) -> HolidayCalendar:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return HolidayCalendar(event_from_row(r) for r in csv.DictReader(fh) if not r["date"].startswith("#"))


async def load_from_db(
    session: Any, start: dt.date | None = None, end: dt.date | None = None
) -> HolidayCalendar:
    from sqlalchemy import text

    rows = await session.execute(
        text(
            "SELECT date, city, kind, name, event_flag FROM holidays_events "
            "WHERE (CAST(:start AS date) IS NULL OR date >= :start) "
            "AND (CAST(:end AS date) IS NULL OR date <= :end)"
        ),
        {"start": start, "end": end},
    )
    return HolidayCalendar(event_from_row(dict(r._mapping)) for r in rows)
