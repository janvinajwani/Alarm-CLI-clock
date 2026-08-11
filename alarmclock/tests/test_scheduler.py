from datetime import datetime, timedelta, timezone

import pytest
from zoneinfo import ZoneInfo

from alarmclock.models import Alarm
from alarmclock.scheduler import get_due_alarms, is_due


def make_alarm(**kwargs) -> Alarm:
    defaults = dict(id=1, time="09:00", tz="Asia/Kolkata", label="", repeat=[], enabled=True)
    defaults.update(kwargs)
    return Alarm(**defaults)


def test_fires_within_window():
    alarm = make_alarm(time="09:00", tz="UTC")
    last_check = datetime(2026, 1, 1, 8, 59, tzinfo=timezone.utc)
    now = datetime(2026, 1, 1, 9, 1, tzinfo=timezone.utc)
    assert is_due(alarm, last_check, now)


def test_does_not_fire_before_window():
    alarm = make_alarm(time="09:00", tz="UTC")
    last_check = datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc)
    now = datetime(2026, 1, 1, 8, 30, tzinfo=timezone.utc)
    assert not is_due(alarm, last_check, now)


def test_does_not_refire_after_window_passed():
    alarm = make_alarm(time="09:00", tz="UTC")
    last_check = datetime(2026, 1, 1, 9, 1, tzinfo=timezone.utc)
    now = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    assert not is_due(alarm, last_check, now)


def test_stalled_process_still_fires_late():
    # Simulates a laptop sleeping for 3 hours: the missed instant still
    # falls inside the (last_check, now] window, so it fires late
    # instead of silently vanishing.
    alarm = make_alarm(time="09:00", tz="UTC")
    last_check = datetime(2026, 1, 1, 6, 0, tzinfo=timezone.utc)
    now = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    assert is_due(alarm, last_check, now)


def test_disabled_alarm_never_fires():
    alarm = make_alarm(time="09:00", tz="UTC", enabled=False)
    last_check = datetime(2026, 1, 1, 8, 59, tzinfo=timezone.utc)
    now = datetime(2026, 1, 1, 9, 1, tzinfo=timezone.utc)
    assert not is_due(alarm, last_check, now)


def test_repeat_only_matches_chosen_weekday():
    # 2026-01-05 is a Monday, 2026-01-06 is a Tuesday.
    alarm = make_alarm(time="09:00", tz="UTC", repeat=["mon"])

    mon_last_check = datetime(2026, 1, 5, 8, 59, tzinfo=timezone.utc)
    mon_now = datetime(2026, 1, 5, 9, 1, tzinfo=timezone.utc)
    assert is_due(alarm, mon_last_check, mon_now)

    tue_last_check = datetime(2026, 1, 6, 8, 59, tzinfo=timezone.utc)
    tue_now = datetime(2026, 1, 6, 9, 1, tzinfo=timezone.utc)
    assert not is_due(alarm, tue_last_check, tue_now)


def test_naive_datetime_is_rejected():
    alarm = make_alarm()
    with pytest.raises(ValueError):
        is_due(alarm, datetime(2026, 1, 1, 8, 0), datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc))


def test_stays_at_9am_across_dst_change():
    # US/Eastern DST ends 2026-11-01. A daily 09:00 alarm should read
    # 09:00 local both before and after the change - its UTC instant
    # shifts by an hour rather than the local time drifting. That's
    # what "store wall clock + zone, not a UTC timestamp" buys us.
    tz = ZoneInfo("America/New_York")
    alarm = make_alarm(time="09:00", tz="America/New_York", repeat=[])

    before_local = datetime(2026, 10, 25, 9, 0, tzinfo=tz)  # EDT, UTC-4
    after_local = datetime(2026, 11, 8, 9, 0, tzinfo=tz)  # EST, UTC-5
    assert before_local.utcoffset() != after_local.utcoffset()

    lc1 = before_local.astimezone(timezone.utc) - timedelta(minutes=1)
    now1 = before_local.astimezone(timezone.utc) + timedelta(minutes=1)
    assert is_due(alarm, lc1, now1)

    lc2 = after_local.astimezone(timezone.utc) - timedelta(minutes=1)
    now2 = after_local.astimezone(timezone.utc) + timedelta(minutes=1)
    assert is_due(alarm, lc2, now2)


def test_autumn_fold_fires_once_not_twice():
    # 2026-11-01, America/New_York falls back at 02:00 -> 01:00, so
    # 01:30 local happens twice. Candidates are built with fold=0, so
    # only the *first* pass through 01:30 should register as due.
    tz = ZoneInfo("America/New_York")
    alarm = make_alarm(time="01:30", tz="America/New_York", repeat=[])

    first_occurrence = datetime(2026, 11, 1, 1, 30, tzinfo=tz, fold=0)
    first_utc = first_occurrence.astimezone(timezone.utc)

    window1_start = first_utc - timedelta(minutes=1)
    window1_end = first_utc + timedelta(minutes=1)
    assert is_due(alarm, window1_start, window1_end)

    # A tight window right after the first fire, covering only the
    # second (folded) local occurrence, should not re-match.
    window2_start = window1_end
    window2_end = window1_end + timedelta(minutes=2)
    assert not is_due(alarm, window2_start, window2_end)


def test_one_shot_matches_any_day():
    alarm = make_alarm(time="09:00", tz="UTC", repeat=[])
    for day in range(1, 8):
        last_check = datetime(2026, 1, day, 8, 59, tzinfo=timezone.utc)
        now = datetime(2026, 1, day, 9, 1, tzinfo=timezone.utc)
        assert is_due(alarm, last_check, now)


def test_window_spanning_midnight_in_alarm_zone():
    # last_check/now straddle midnight *in the alarm's own timezone*,
    # even though both instants share the same UTC calendar date.
    # Asia/Kolkata is UTC+5:30, so 23:50 IST is still the same UTC day
    # as 00:10 IST the next morning is not - exercise that boundary.
    alarm = make_alarm(time="00:05", tz="Asia/Kolkata", repeat=[])
    ist = ZoneInfo("Asia/Kolkata")
    last_check = datetime(2026, 1, 1, 23, 59, tzinfo=ist).astimezone(timezone.utc)
    now = datetime(2026, 1, 2, 0, 10, tzinfo=ist).astimezone(timezone.utc)
    assert is_due(alarm, last_check, now)


def test_get_due_alarms_filters_list():
    due_alarm = make_alarm(id=1, time="09:00", tz="UTC")
    not_due_alarm = make_alarm(id=2, time="15:00", tz="UTC")
    last_check = datetime(2026, 1, 1, 8, 59, tzinfo=timezone.utc)
    now = datetime(2026, 1, 1, 9, 1, tzinfo=timezone.utc)
    result = get_due_alarms([due_alarm, not_due_alarm], last_check, now)
    assert [a.id for a in result] == [1]
