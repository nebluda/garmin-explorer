"""
Shared configuration — single source of truth for race info, goals,
activity type groups and chart constants.
"""

from dataclasses import dataclass, field
from datetime import date

# --- Seasons ---


@dataclass(frozen=True)
class Season:
    """A block of training that ends with a race."""

    name: str
    race_name: str
    race_date: date
    start: date  # km count toward this season's target from this day
    training_start: date  # first day of the training progress bar
    target_km: int  # distance target per runner
    race_date_confirmed: bool = True
    # Race goal per runner, keyed by users.name
    goals: dict[str, str] = field(default_factory=dict)


# Oldest first. To plan a new season, append it here: nothing else to change.
SEASONS = [
    Season(
        name="2026",
        race_name="Lausanne Marathon",
        race_date=date(2026, 10, 25),
        start=date(2026, 1, 1),
        training_start=date(2026, 7, 6),
        target_km=700,
        goals={
            "arnaud": "Half Marathon (21.1 km)",
            "jeff": "10 km",
            "anto": "10 km",
        },
    ),
    Season(
        name="Spring 2027",
        race_name="20 km de Lausanne",
        race_date=date(2027, 4, 24),
        race_date_confirmed=False,  # listed as 24 or 25 April
        start=date(2027, 1, 1),
        training_start=date(2027, 1, 1),
        target_km=700,
    ),
    Season(
        name="Autumn 2027",
        race_name="Lausanne Marathon",
        race_date=date(2027, 10, 24),
        start=date(2027, 4, 26),
        training_start=date(2027, 7, 5),
        target_km=700,
    ),
]

# --- Data window ---
# Activities are synced and analyzed from this date onwards (see lib/cache.py).
DATA_START_DATE = "2026-01-01"

# --- Activity type groups ---
RUNNING_TYPES = {"running", "treadmill_running", "trail_running"}
# Types that count toward training effort (skiing counts half distance, uphill only)
TRAINING_TYPES = RUNNING_TYPES | {"backcountry_skiing"}
# Parent types that bundle several sports into one Garmin activity (triathlon,
# brick workout, ...). These are split into their per-sport legs on sync — see
# lib/garmin.py: expand_multisport_activities().
MULTISPORT_TYPE_KEYS = {"multi_sport", "multisport"}

# --- Dashboard ---
USER_COLORS = ["#ff4b4b", "#4b9eff", "#4bff91", "#ffcc4b", "#cc4bff"]
