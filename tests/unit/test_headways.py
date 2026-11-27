"""prev/next gap lookup (app/data/headways.py) with its fallback chain."""

from __future__ import annotations

from datetime import datetime

from app.data.headways import HeadwayRow, HeadwayTable
from app.utils.time import IST

ROWS = [
    HeadwayRow("PUN:125", "PUN:S_2231", 7, "weekday", 15.0),
    HeadwayRow("PUN:125", "PUN:S_2231", 8, "weekday", 10.0),
    HeadwayRow("PUN:125", "PUN:S_2231", 9, "weekday", 10.0),
    HeadwayRow("PUN:125", "PUN:S_3302", 8, "weekday", 12.0),
    HeadwayRow("PUN:125", "PUN:S_2231", 8, "sunday", 20.0),
]
TUE = datetime(2026, 11, 10, 8, 5, tzinfo=IST)


def test_exact_hour_and_previous_bus_hour() -> None:
    t = HeadwayTable(ROWS)
    g = t.gaps("PUN:125", "PUN:S_2231", TUE, "weekday")
    # next gap at 08:xx = 10; the previous bus came at ~07:55 -> hour 7 gap 15
    assert (g.prev_gap_min, g.next_gap_min, g.source) == (15.0, 10.0, "stop_hour")
    g9 = t.gaps("PUN:125", "PUN:S_2231", datetime(2026, 11, 10, 9, 30, tzinfo=IST), "weekday")
    assert (g9.prev_gap_min, g9.next_gap_min) == (10.0, 10.0)


def test_day_type_defaults_from_the_date() -> None:
    t = HeadwayTable(ROWS)
    sunday = datetime(2026, 11, 8, 8, 30, tzinfo=IST)
    assert t.gaps("PUN:125", "PUN:S_2231", sunday).next_gap_min == 20.0
    assert t.gaps("PUN:125", "PUN:S_2231", TUE).next_gap_min == 10.0


def test_nearby_hour_fallback() -> None:
    g = HeadwayTable(ROWS).gaps("PUN:125", "PUN:S_2231", datetime(2026, 11, 10, 11, 0, tzinfo=IST), "weekday")
    assert g.next_gap_min == 10.0 and g.source == "stop_nearby_hour"  # hour 9 is within 2 h


def test_route_median_fallback_for_unknown_stop_or_hour() -> None:
    t = HeadwayTable(ROWS)
    g = t.gaps("PUN:125", "PUN:S_9999", TUE, "weekday")
    assert g.next_gap_min == 11.0 and g.source == "route_median"  # median of 15, 10, 10, 12
    late = t.gaps("PUN:125", "PUN:S_3302", datetime(2026, 11, 10, 22, 0, tzinfo=IST), "weekday")
    assert late.source == "route_median"
    sat = t.gaps("PUN:125", "PUN:S_2231", datetime(2026, 11, 14, 8, 0, tzinfo=IST), "saturday")
    assert (
        sat.next_gap_min == 12.0 and sat.source == "route_median"
    )  # no Saturday rows: route median, all days


def test_unknown_route_has_no_gaps() -> None:
    g = HeadwayTable(ROWS).gaps("PUN:999", "PUN:S_2231", TUE)
    assert (g.prev_gap_min, g.next_gap_min, g.source) == (None, None, "none")
