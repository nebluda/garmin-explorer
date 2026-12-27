"""
Shared calculations and formatting helpers for activity data.

Used by pages/dashboard.py and pages/stream.py — keep page-level code free
of copy-pasted helpers.
"""

from datetime import datetime, timedelta, timezone


def parse_start_time(date_str: str) -> datetime:
    """Parse an ISO-8601 start time (handles trailing 'Z')."""
    return datetime.fromisoformat(date_str.replace("Z", "+00:00"))


def format_time_ago(dt: datetime) -> str:
    """Format datetime as 'just now' / 'Xm ago' / 'Xh ago' / 'Xd ago'."""
    now = datetime.now()
    if dt.tzinfo is not None:
        now = now.replace(tzinfo=timezone.utc)

    seconds = (now - dt).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds / 60)}m ago"
    if seconds < 86400:
        return f"{int(seconds / 3600)}h ago"
    return f"{int(seconds / 86400)}d ago"


def format_duration(seconds: float) -> str:
    """Format duration as 'Xh Ym' or 'Ym Zs'."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m {secs}s"


def format_elevation(elevation_m: float) -> str:
    """Format elevation as meters with unit."""
    return f"{int(elevation_m)}m" if elevation_m > 0 else "—"


def format_activity_type(type_key: str | None) -> str:
    """snake_case Garmin type key → display name (e.g. 'Trail Running')."""
    return (type_key or "unknown").replace("_", " ").title()


def format_activity_type_row(activity: dict) -> str:
    """
    Display type for a cached activity row, marking legs of a multi-sport
    session with 🔗 so back-to-back rows read as one session.
    """
    label = format_activity_type(activity.get("activity_type"))
    return f"{label} 🔗" if activity.get("parent_garmin_id") else label


def calculate_effort_distance(distance_m: float, elevation_gain_m: float) -> float:
    """Effort distance in km: distance + elevation/100 (100m climb = 1km)."""
    return (distance_m / 1000) + (elevation_gain_m / 100)


def calculate_training_effort(activity: dict) -> float:
    """Effort km accounting for activity type.

    Running: distance + elevation/100.
    Backcountry skiing: half distance (only uphill counts) + elevation/100.
    """
    distance_m = activity.get("distance_m") or 0
    elevation_m = activity.get("elevation_gain_m") or 0
    if activity.get("activity_type") == "backcountry_skiing":
        return (distance_m / 1000 / 2) + (elevation_m / 100)
    return calculate_effort_distance(distance_m, elevation_m)


def user_display_name(user_info: dict) -> str:
    """Display name for a users row, falling back to capitalized name."""
    return user_info.get("display_name") or user_info["name"].capitalize()


def get_week_start(date_str: str) -> str:
    """Monday (YYYY-MM-DD) of the week containing the given date."""
    dt = parse_start_time(date_str)
    monday = dt - timedelta(days=dt.weekday())
    return monday.strftime("%Y-%m-%d")


def get_month_key(date_str: str) -> str:
    """YYYY-MM of the given date."""
    return parse_start_time(date_str).strftime("%Y-%m")


def get_current_monday() -> datetime:
    """Monday 00:00 of the current week."""
    today = datetime.now()
    monday = today - timedelta(days=today.weekday())
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)
