"""Data model for alarms.

An Alarm always stores wall-clock time + an IANA zone name, never a
UTC timestamp - a 9am alarm must stay 9am after a DST change. All
comparisons against "now" happen in the scheduler, in UTC.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Tuple

VALID_DAYS: Tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass
class Alarm:
    id: int
    time: str  # "HH:MM", 24-hour, local to `tz`
    tz: str  # IANA zone name, e.g. "Asia/Kolkata"
    label: str = ""
    repeat: List[str] = field(default_factory=list)  # subset of VALID_DAYS; empty = one-shot
    enabled: bool = True
    created_at: str = ""  # ISO 8601 UTC timestamp, informational only

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Alarm":
        return cls(
            id=data["id"],
            time=data["time"],
            tz=data["tz"],
            label=data.get("label", ""),
            repeat=list(data.get("repeat", [])),
            enabled=data.get("enabled", True),
            created_at=data.get("created_at", ""),
        )

    def parsed_time(self) -> Tuple[int, int]:
        hh, mm = self.time.split(":")
        return int(hh), int(mm)
