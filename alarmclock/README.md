# alarmclock

A terminal alarm clock CLI. Add alarms, list them, and start a watcher
that beeps and shows a banner when one is due. Alarms only fire while
`run` is going — there's no background daemon.

## Requirements

- Python 3.11+ (standard library only; `pytest` for tests)
- **Windows only:** the `tzdata` package (installed automatically via
  `pip install -e .`). Windows has no built-in IANA timezone database,
  so `zoneinfo` needs `tzdata` as a data source. Not needed on
  Linux/macOS, which read timezone data from the OS.

## Install

```bash
pip install -e ".[test]"
```

This installs the `alarmclock` console script (also runnable as
`python -m alarmclock`).

**Windows note:** unlike Linux/macOS, Windows has no built-in IANA
timezone database, so `zoneinfo` has nothing to read from out of the
box. `pip install -e ".[test]"` pulls in the `tzdata` package
automatically on Windows to supply it (a no-op on Linux/macOS, which
use the OS's own tz database instead). If you installed before this
was added and see `ZoneInfoNotFoundError`, just run `pip install tzdata`.

## Usage

```bash
alarmclock add HH:MM [--label TEXT] [--repeat mon,tue] [--tz ZONE]
alarmclock list
alarmclock remove ID
alarmclock enable ID
alarmclock disable ID
alarmclock run                       # watcher loop, Ctrl-C to stop
alarmclock timezones [--search TERM]
alarmclock config set-tz ZONE
alarmclock config show
```

Example:

```bash
alarmclock add 07:00 --label "Wake up" --repeat mon,tue,wed,thu,fri --tz Asia/Kolkata
alarmclock add 22:30 --label "Wind down"          # one-shot, uses the default timezone
alarmclock list
alarmclock run
```

Alarms are stored as JSON in `~/.alarmclock/alarms.json`; the default
timezone (used when `--tz` is omitted) lives in `~/.alarmclock/config.json`
and starts out as `Asia/Kolkata`.

## Design notes

- **`now` is always passed in, never fetched internally.** The scheduler
  (`alarmclock/scheduler.py`) never calls `datetime.now()` — `cli.py`'s
  `run` loop is the only place that touches the real clock, so the
  firing logic is fully unit-testable without sleeping.
- **Alarms fire on a window, not an exact match.** `is_due(alarm,
  last_check, now)` checks whether the alarm's scheduled instant fell
  in `(last_check, now]`. If the process stalls or the laptop sleeps,
  the alarm fires late instead of silently vanishing.
- **Wall-clock time + zone name is what's stored, not a UTC
  timestamp.** A 9am alarm stays 9am after a DST change; the instant
  it maps to in UTC is recomputed on every check.
- **Every datetime the scheduler touches is timezone-aware.** A naive
  one is treated as a bug (`is_due` raises `ValueError`).
- **Writes are atomic.** `storage.py` writes to a temp file in the
  same directory and `os.replace`s it into place, so a crash mid-write
  can't corrupt `alarms.json`.
- **Known DST gaps** (documented in `scheduler.py`): on the
  spring-forward transition the nonexistent wall-clock time resolves
  via UTC-offset arithmetic rather than raising; on the autumn fold,
  candidates are always built with `fold=0`, so a repeated alarm fires
  on the first occurrence of a doubled local time, not both.

## Project layout

```
alarmclock/
  models.py      # Alarm dataclass
  storage.py     # JSON persistence, atomic writes
  scheduler.py   # pure windowed firing logic (no real clock access)
  timezones.py   # zoneinfo lookup/search helpers
  cli.py         # argparse commands + the live watcher loop
tests/
  test_scheduler.py
  test_storage.py
  test_cli.py
```

## Testing

```bash
pytest -v
```

## Out of scope

Background daemon, cron/systemd integration, custom sounds, "in 20
minutes"-style relative time parsing, multi-process file locking.
