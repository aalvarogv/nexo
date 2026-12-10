"""Garmin integration.

See `docs/decisions/0007-garmin-integration.md` for why this is a provider
*interface* with a mock implementation rather than a real Garmin client:
Garmin has no free, owner-friendly official API, and the unofficial
libraries that reverse-engineer the Connect app carry real account-ban and
breakage risk the owner hasn't signed off on yet.
"""

import hashlib
from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass
class GarminDailySummary:
    date: date
    sleep_hours: float
    steps: int
    workout_logged: bool


class GarminProvider(Protocol):
    def fetch_daily_summary(self, for_date: date) -> GarminDailySummary: ...


class MockGarminProvider:
    """Deterministic fake data — no network call, no personal data.

    The same `for_date` always returns the same values (derived from a hash
    of the date, not real randomness), so tests and a dry-run preview stay
    stable across repeated runs on the same day.
    """

    def fetch_daily_summary(self, for_date: date) -> GarminDailySummary:
        seed = int(hashlib.sha256(for_date.isoformat().encode()).hexdigest(), 16)
        steps = 4_000 + seed % 8_000  # a realistic 4,000-11,999 daily range
        sleep_hours = round(5.5 + (seed // 8_000) % 30 / 10, 1)  # 5.5-8.4h
        workout_logged = seed % 3 == 0  # roughly one day in three
        return GarminDailySummary(
            date=for_date,
            sleep_hours=sleep_hours,
            steps=steps,
            workout_logged=workout_logged,
        )
