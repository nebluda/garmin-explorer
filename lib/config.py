"""
Shared configuration — single source of truth for race info, goals,
activity type groups and chart constants.
"""

from datetime import datetime

# --- Race ---
RACE_NAME = "Lausanne Marathon"
RACE_DATE = datetime(2026, 10, 25)
TRAINING_START_DATE = datetime(2026, 7, 6)  # 16-week block ending on race day

# Per-runner race goals, keyed by users.name
USER_GOALS = {
    "arnaud": "Half Marathon (21.1 km)",
    "jeff_lp": "10 km",
    "anto": "10 km",
}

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
TARGET_KM = 700  # season distance target per runner
USER_COLORS = ["#ff4b4b", "#4b9eff", "#4bff91", "#ffcc4b", "#cc4bff"]
