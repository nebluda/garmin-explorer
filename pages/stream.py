"""
Activity stream — shows all activities across all connected users.
Useful for debugging and seeing who did what.
"""

from datetime import datetime, timedelta

import streamlit as st

from lib.database import get_all_users, get_cached_activities
from lib.garmin import get_connected_users
from lib.metrics import (
    calculate_effort_distance,
    format_activity_type,
    format_activity_type_row,
    format_time_ago,
)
from lib.ui import render_sync_button

st.title("📡 Stream")
st.markdown("---")

# --- Sync controls ---
connected = get_connected_users()

if not connected:
    st.warning(
        "No accounts connected yet. Go to **Settings** to connect a Garmin account."
    )
    st.stop()

col1, col2 = st.columns([3, 1])
with col1:
    # Build status with last sync times
    db_users = {u["name"]: u for u in get_all_users()}
    status_parts = []
    for u in connected:
        user_info = db_users.get(u)
        if user_info and user_info.get("last_synced_at"):
            try:
                dt = datetime.fromisoformat(user_info["last_synced_at"])
                status_parts.append(f"{u.title()} ({format_time_ago(dt)})")
            except (ValueError, TypeError):
                status_parts.append(u.title())
        else:
            status_parts.append(f"{u.title()} (never)")

    st.caption(f"**{len(connected)}** connected: {', '.join(status_parts)}")
with col2:
    render_sync_button()

st.markdown("---")

# --- Activity feed ---
activities = get_cached_activities(limit=None)

if not activities:
    st.info("No cached activities yet. Hit **Sync now** to fetch from Garmin.")
    st.stop()

# --- Quick filters ---
st.subheader(f"Recent activities ({len(activities)})")

filter_col1, filter_col2, filter_col3, filter_col4 = st.columns([1, 1, 1, 3])

with filter_col1:
    filter_week = st.button("This week", use_container_width=True)
with filter_col2:
    filter_month = st.button("This month", use_container_width=True)
with filter_col3:
    filter_year = st.button("This year", use_container_width=True)

# Activity type filter
all_types = sorted({(a.get("activity_type") or "unknown") for a in activities})
all_types_display = {format_activity_type(t): t for t in all_types}

type_col1, type_col2, type_col3 = st.columns([4, 1, 1])
with type_col2:
    if st.button("All", use_container_width=True):
        st.session_state["type_filter"] = list(all_types_display.keys())
        st.rerun()
with type_col3:
    if st.button("None", use_container_width=True):
        st.session_state["type_filter"] = []
        st.rerun()
with type_col1:
    selected_display = st.multiselect(
        "Activity types",
        key="type_filter",
        options=list(all_types_display.keys()),
        default=list(all_types_display.keys()),
        label_visibility="collapsed",
    )

selected_types = {all_types_display[d] for d in selected_display}

# Apply filters
now = datetime.now()
filtered_activities = [
    a for a in activities if (a.get("activity_type") or "unknown") in selected_types
]

if filter_week:
    monday = now - timedelta(days=now.weekday())
    monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    filtered_activities = [
        a
        for a in filtered_activities
        if a.get("start_time")
        and datetime.fromisoformat(a["start_time"].replace("Z", "+00:00")) >= monday
    ]
elif filter_month:
    first_day = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    filtered_activities = [
        a
        for a in filtered_activities
        if a.get("start_time")
        and datetime.fromisoformat(a["start_time"].replace("Z", "+00:00")) >= first_day
    ]
elif filter_year:
    filtered_activities = [
        a
        for a in filtered_activities
        if a.get("start_time") and a["start_time"].startswith(str(now.year))
    ]

st.caption(f"Showing {len(filtered_activities)} of {len(activities)} activities")

if any(a.get("parent_garmin_id") for a in filtered_activities):
    st.caption("🔗 = one leg of a multi-sport session, listed under its own sport")

st.markdown("")

# Build a clean table
rows = []
for a in filtered_activities:
    # Parse start time for display
    start = a.get("start_time", "")
    try:
        dt = datetime.fromisoformat(start)
        date_str = dt.strftime("%a %d %b %H:%M")
    except (ValueError, TypeError):
        date_str = start or "—"

    dist_m = a.get("distance_m", 0) or 0
    dist_km = dist_m / 1000
    elevation_gain = a.get("elevation_gain_m") or 0
    effort_km = calculate_effort_distance(dist_m, elevation_gain)

    dur_s = a.get("duration_s", 0) or 0
    dur_min = dur_s / 60

    # Pace (min/km)
    pace = ""
    if dist_km > 0 and dur_min > 0:
        pace_val = dur_min / dist_km
        pace_mins = int(pace_val)
        pace_secs = int((pace_val - pace_mins) * 60)
        pace = f"{pace_mins}:{pace_secs:02d} /km"

    rows.append(
        {
            "When": date_str,
            "Who": a.get("user_name", "?").title(),
            "Type": format_activity_type_row(a),
            "Distance [km]": round(dist_km, 1) if dist_km > 0 else None,
            "Elevation [m]": int(elevation_gain) if elevation_gain > 0 else None,
            "Effort Dist [km]": round(effort_km, 1) if dist_km > 0 else None,
            "Duration [min]": round(dur_min) if dur_min > 0 else None,
            "Pace [/km]": pace or None,
            "Calories": a.get("calories", 0) or None,
        }
    )

st.dataframe(
    rows,
    use_container_width=True,
    hide_index=True,
    height=600,
)
