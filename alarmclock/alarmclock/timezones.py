"""Thin wrapper over the stdlib zoneinfo database (Python 3.11+)."""
from __future__ import annotations

from typing import List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones


def all_zones() -> List[str]:
    return sorted(available_timezones())


def search_zones(term: str) -> List[str]:
    term_low = term.lower()
    return [z for z in all_zones() if term_low in z.lower()]


def is_valid_zone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False
