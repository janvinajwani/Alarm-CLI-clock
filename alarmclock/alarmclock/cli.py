"""Command-line interface and the live watcher loop.

This is the only module allowed to touch the real clock
(`datetime.now`) or block on `input()`. Everything it delegates to
(`scheduler`, `storage`) is pure/pure-ish and takes `now` as an
argument, so the scheduling logic itself is testable without sleeping.
"""
from __future__ import annotations

import argparse
import sys
import time as time_mod
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from . import storage
from . import timezones as tzmod
from .models import Alarm, VALID_DAYS
from .scheduler import get_due_alarms

CHECK_INTERVAL_SECONDS = 15
SNOOZE_MINUTES = 5


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- add ----

def cmd_add(args: argparse.Namespace) -> int:
    hh_mm = args.time
    if not _valid_time_str(hh_mm):
        print(f"error: invalid time '{hh_mm}', expected HH:MM (24-hour)", file=sys.stderr)
        return 1

    repeat: List[str] = []
    if args.repeat:
        parsed = _parse_repeat(args.repeat)
        if parsed is None:
            return 1
        repeat = parsed

    tz = args.tz or storage.load_config()["default_tz"]
    if not tzmod.is_valid_zone(tz):
        print(f"error: unknown timezone '{tz}'. Try `alarmclock timezones --search ...`", file=sys.stderr)
        return 1

    alarms = storage.load_alarms()
    alarm = Alarm(
        id=storage.next_id(alarms),
        time=hh_mm,
        tz=tz,
        label=args.label or "",
        repeat=repeat,
        enabled=True,
        created_at=now_utc().isoformat(),
    )
    alarms.append(alarm)
    storage.save_alarms(alarms)
    print(f"Added alarm #{alarm.id}: {_describe(alarm)}")
    return 0


def _valid_time_str(s: str) -> bool:
    parts = s.split(":")
    if len(parts) != 2:
        return False
    hh, mm = parts
    if not (hh.isdigit() and mm.isdigit()):
        return False
    hh_i, mm_i = int(hh), int(mm)
    return 0 <= hh_i <= 23 and 0 <= mm_i <= 59


def _parse_repeat(raw: str) -> Optional[List[str]]:
    days = [d.strip().lower() for d in raw.split(",") if d.strip()]
    bad = [d for d in days if d not in VALID_DAYS]
    if bad:
        print(f"error: invalid weekday(s) {bad}; use {', '.join(VALID_DAYS)}", file=sys.stderr)
        return None
    return [d for d in VALID_DAYS if d in days]  # de-duped, canonical order


# --------------------------------------------------------------- list ----

def cmd_list(args: argparse.Namespace) -> int:
    alarms = storage.load_alarms()
    if not alarms:
        print("No alarms configured.")
        return 0
    for alarm in sorted(alarms, key=lambda a: a.id):
        status = "on " if alarm.enabled else "off"
        print(f"[{alarm.id:>3}] {status}  {_describe(alarm)}")
    return 0


def _describe(alarm: Alarm) -> str:
    repeat = ",".join(alarm.repeat) if alarm.repeat else "one-shot"
    label = f' "{alarm.label}"' if alarm.label else ""
    return f"{alarm.time} {alarm.tz} [{repeat}]{label}"


# ------------------------------------------------------- remove/enable ----

def cmd_remove(args: argparse.Namespace) -> int:
    alarms = storage.load_alarms()
    remaining = [a for a in alarms if a.id != args.id]
    if len(remaining) == len(alarms):
        print(f"error: no alarm with id {args.id}", file=sys.stderr)
        return 1
    storage.save_alarms(remaining)
    print(f"Removed alarm #{args.id}")
    return 0


def _set_enabled(alarm_id: int, enabled: bool) -> int:
    alarms = storage.load_alarms()
    for a in alarms:
        if a.id == alarm_id:
            a.enabled = enabled
            storage.save_alarms(alarms)
            print(f"{'Enabled' if enabled else 'Disabled'} alarm #{alarm_id}")
            return 0
    print(f"error: no alarm with id {alarm_id}", file=sys.stderr)
    return 1


def cmd_enable(args: argparse.Namespace) -> int:
    return _set_enabled(args.id, True)


def cmd_disable(args: argparse.Namespace) -> int:
    return _set_enabled(args.id, False)


# ---------------------------------------------------------- timezones ----

def cmd_timezones(args: argparse.Namespace) -> int:
    zones = tzmod.search_zones(args.search) if args.search else tzmod.all_zones()
    if not zones:
        print("No matching timezones.")
        return 0
    for z in zones:
        print(z)
    return 0


# -------------------------------------------------------------- config ----

def cmd_config_set_tz(args: argparse.Namespace) -> int:
    if not tzmod.is_valid_zone(args.zone):
        print(f"error: unknown timezone '{args.zone}'", file=sys.stderr)
        return 1
    config = storage.load_config()
    config["default_tz"] = args.zone
    storage.save_config(config)
    print(f"Default timezone set to {args.zone}")
    return 0


def cmd_config_show(args: argparse.Namespace) -> int:
    config = storage.load_config()
    print(f"default_tz: {config['default_tz']}")
    print(f"alarms file: {storage.ALARMS_FILE}")
    return 0


# ------------------------------------------------------------------ run ----

def _fire_banner(alarm: Alarm) -> None:
    sys.stdout.write("\a")  # terminal bell
    sys.stdout.flush()
    label = f" \u2014 {alarm.label}" if alarm.label else ""
    print()
    print("=" * 44)
    print(f"  ALARM #{alarm.id}  {alarm.time} {alarm.tz}{label}")
    print("=" * 44)


def _prompt_snooze_or_dismiss() -> str:
    while True:
        try:
            choice = input("[S]nooze 5m / [D]ismiss: ").strip().lower()
        except EOFError:
            return "dismiss"
        if choice in ("s", "snooze"):
            return "snooze"
        if choice in ("d", "dismiss"):
            return "dismiss"
        print("Please enter 's' or 'd'.")


def cmd_run(args: argparse.Namespace) -> int:
    print(f"Watching for alarms (checking every {CHECK_INTERVAL_SECONDS}s). Ctrl-C to stop.")
    # `last_check` starts at the moment `run` begins - alarms that were
    # due while nothing was watching are skipped, not caught up on.
    # It's kept in memory only, so it resets each time `run` starts.
    last_check = now_utc()
    snoozed: Dict[int, datetime] = {}  # alarm id -> UTC time it should re-fire

    try:
        while True:
            time_mod.sleep(CHECK_INTERVAL_SECONDS)
            now = now_utc()
            alarms = storage.load_alarms()
            by_id = {a.id: a for a in alarms}

            due_ids: List[int] = [a.id for a in get_due_alarms(alarms, last_check, now)]
            for alarm_id, fire_at in list(snoozed.items()):
                if alarm_id in by_id and fire_at <= now:
                    due_ids.append(alarm_id)
                    del snoozed[alarm_id]

            changed = False
            for alarm_id in due_ids:
                alarm = by_id[alarm_id]
                _fire_banner(alarm)
                choice = _prompt_snooze_or_dismiss()
                if choice == "snooze":
                    snoozed[alarm_id] = now_utc() + timedelta(minutes=SNOOZE_MINUTES)
                    print(f"Snoozed #{alarm_id} for {SNOOZE_MINUTES} minutes.")
                else:
                    print(f"Dismissed #{alarm_id}.")
                    if not alarm.repeat:
                        alarm.enabled = False
                        changed = True

            if changed:
                storage.save_alarms(list(by_id.values()))

            last_check = now
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


# --------------------------------------------------------------- parser ----

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="alarmclock", description="A terminal alarm clock.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="add a new alarm")
    p_add.add_argument("time", help="HH:MM, 24-hour")
    p_add.add_argument("--label", help="short description")
    p_add.add_argument("--repeat", help="comma-separated weekdays, e.g. mon,tue")
    p_add.add_argument("--tz", help="IANA timezone, default is the configured default")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="list alarms")
    p_list.set_defaults(func=cmd_list)

    p_remove = sub.add_parser("remove", help="remove an alarm")
    p_remove.add_argument("id", type=int)
    p_remove.set_defaults(func=cmd_remove)

    p_enable = sub.add_parser("enable", help="enable an alarm")
    p_enable.add_argument("id", type=int)
    p_enable.set_defaults(func=cmd_enable)

    p_disable = sub.add_parser("disable", help="disable an alarm")
    p_disable.add_argument("id", type=int)
    p_disable.set_defaults(func=cmd_disable)

    p_run = sub.add_parser("run", help="start the watcher loop (Ctrl-C to stop)")
    p_run.set_defaults(func=cmd_run)

    p_tz = sub.add_parser("timezones", help="list/search IANA timezones")
    p_tz.add_argument("--search", help="filter by substring")
    p_tz.set_defaults(func=cmd_timezones)

    p_config = sub.add_parser("config", help="view/edit configuration")
    config_sub = p_config.add_subparsers(dest="config_command", required=True)

    p_config_set = config_sub.add_parser("set-tz", help="set the default timezone")
    p_config_set.add_argument("zone")
    p_config_set.set_defaults(func=cmd_config_set_tz)

    p_config_show = config_sub.add_parser("show", help="show current configuration")
    p_config_show.set_defaults(func=cmd_config_show)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
