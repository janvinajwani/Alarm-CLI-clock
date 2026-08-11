"""JSON persistence for alarms and config, with atomic writes.

Writes go to a temp file in the same directory, then `os.replace` swaps
it into place. `os.replace` is atomic on POSIX and Windows, so a crash
or power loss mid-write can never leave `alarms.json` half-written -
readers always see either the old file or the fully-written new one.

No multi-process file locking (explicitly out of scope): if two
processes write concurrently, last write wins.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import List, Union

from .models import Alarm

APP_DIR = Path.home() / ".alarmclock"
ALARMS_FILE = APP_DIR / "alarms.json"
CONFIG_FILE = APP_DIR / "config.json"

DEFAULT_CONFIG = {"default_tz": "Asia/Kolkata"}


def _ensure_app_dir() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)


def _atomic_write(path: Path, data: Union[dict, list]) -> None:
    _ensure_app_dir()
    fd, tmp_path = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def load_alarms() -> List[Alarm]:
    if not ALARMS_FILE.exists():
        return []
    with open(ALARMS_FILE, "r") as f:
        raw = json.load(f)
    return [Alarm.from_dict(d) for d in raw]


def save_alarms(alarms: List[Alarm]) -> None:
    _atomic_write(ALARMS_FILE, [a.to_dict() for a in alarms])


def next_id(alarms: List[Alarm]) -> int:
    """Smallest positive id not currently in use, so removed ids get
    reused rather than growing forever."""
    used = {a.id for a in alarms}
    i = 1
    while i in used:
        i += 1
    return i


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return dict(DEFAULT_CONFIG)
    with open(CONFIG_FILE, "r") as f:
        data = json.load(f)
    merged = dict(DEFAULT_CONFIG)
    merged.update(data)
    return merged


def save_config(config: dict) -> None:
    _atomic_write(CONFIG_FILE, config)
