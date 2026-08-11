"""Pure scheduling logic.

Nothing in this module calls `datetime.now()` - `now` and `last_check`
are always passed in by the caller (see `cli.now_utc`, the one place
that touches the real clock). That's what lets the firing logic be
tested without sleeping or mocking the clock.

Firing model: window, not exact match. An alarm fires if its scheduled
instant (computed from its own wall-clock time + zone) falls in the
half-open interval (last_check, now]. That means a stalled process
(GC pause, laptop sleep, slow machine) makes an alarm *late* instead of
*silently skipped* - the window simply grows to cover the gap.

Known gaps (see spec):
- DST spring-forward: the wall-clock time may not exist for that
  calendar date. zoneinfo resolves it via UTC-offset arithmetic rather
  than raising, so the alarm fires near the gap boundary instead of at
  a precisely-defined instant. Documented, not special-cased.
- DST autumn fold: the wall-clock time happens twice. Candidates are
  always built with fold=0, so a repeat alarm fires on the first
  occurrence only.
"""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import List
from zoneinfo import ZoneInfo

from .models import Alarm, VALID_DAYS

_DAY_ABBR = VALID_DAYS  # ("mon", ..., "sun") - index matches date.weekday()


def _require_aware(dt: datetime, label: str) -> None:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware, got naive datetime {dt!r}")


def _candidate_utc(alarm: Alarm, on_date: date) -> datetime:
    """The alarm's configured wall-clock time on `on_date`, in the
    alarm's own timezone, converted to UTC."""
    hh, mm = alarm.parsed_time()
    zone = ZoneInfo(alarm.tz)
    local_dt = datetime.combine(on_date, dtime(hh, mm), tzinfo=zone).replace(fold=0)
    return local_dt.astimezone(timezone.utc)


def _day_matches(alarm: Alarm, on_date: date) -> bool:
    if not alarm.repeat:
        # One-shot: matches any date. The caller disables the alarm
        # after it fires, so it naturally won't fire again.
        return True
    return _DAY_ABBR[on_date.weekday()] in alarm.repeat


def is_due(alarm: Alarm, last_check: datetime, now: datetime) -> bool:
    """Did `alarm` cross its fire instant during (last_check, now]?"""
    _require_aware(last_check, "last_check")
    _require_aware(now, "now")
    if now <= last_check:
        return False
    if not alarm.enabled:
        return False

    zone = ZoneInfo(alarm.tz)
    start_local_date = last_check.astimezone(zone).date()
    end_local_date = now.astimezone(zone).date()

    d = start_local_date
    while d <= end_local_date:
        if _day_matches(alarm, d):
            candidate = _candidate_utc(alarm, d)
            if last_check < candidate <= now:
                return True
        d += timedelta(days=1)
    return False


def get_due_alarms(alarms: List[Alarm], last_check: datetime, now: datetime) -> List[Alarm]:
    return [a for a in alarms if is_due(a, last_check, now)]
