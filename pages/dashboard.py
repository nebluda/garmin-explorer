"""
Dashboard page — group fitness overview.

Features:
- Race countdown (Lausanne Marathon, Oct 25 2026) with per-runner goals
- Cumulative group stats (running incl. trail)
- Training km target chart
- Cumulative distance / training effort / active calories charts
- Weekly km stats per user (Monday-based weeks)
- Monthly recap and recent activities table
"""

from collections import defaultdict
from datetime import datetime, timedelta

import altair as alt
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib.config import (
    DATA_START_DATE,
    RACE_DATE,
    RACE_NAME,
    RUNNING_TYPES,
    TARGET_KM,
    TRAINING_START_DATE,
    TRAINING_TYPES,
    USER_COLORS,
    USER_GOALS,
)
from lib.database import get_all_users, get_cached_activities
from lib.metrics import (
    calculate_effort_distance,
    calculate_training_effort,
    format_activity_type,
    format_activity_type_row,
    format_duration,
    format_time_ago,
    get_current_monday,
    get_month_key,
    get_week_start,
    user_display_name,
)
from lib.ui import render_sync_button

st.title("🏠 Dashboard")

# --- Check if we have data ---
users = get_all_users()
if not users:
    st.info("👋 Welcome! Connect your Garmin account in **Settings** to get started.")
    st.stop()

sorted_users = sorted(users, key=lambda u: u["name"])

# --- Layout: Countdown in left, stats in right ---
left_col, main_col = st.columns([1, 2])

with left_col:
    # Race Countdown
    days_to_race = (RACE_DATE - datetime.now()).days
    race_date_str = RACE_DATE.strftime("%B %d, %Y")

    st.markdown(
        f"""
    <div style="text-align: center; padding: 1.5rem 0;">
        <h3 style="margin-bottom: 0.5rem;">🏃‍♂️ {RACE_NAME}</h3>
        <h1 style="font-size: 4rem; margin: 0; color: #ff4b4b;">{days_to_race}</h1>
        <h4 style="margin-top: 0.5rem;">days to go</h4>
        <p style="color: #888; font-size: 1rem;">{race_date_str}</p>
    </div>
    """,
        unsafe_allow_html=True,
    )

    # Race goals
    st.caption("**Race Goals**")
    for user_info in sorted_users:
        goal = USER_GOALS.get(user_info["name"])
        if goal:
            st.caption(f"🎯 {user_display_name(user_info)}: {goal}")

    # Training progress
    total_training_days = (RACE_DATE - TRAINING_START_DATE).days
    days_trained = (datetime.now() - TRAINING_START_DATE).days
    training_progress = max(0, min(1, days_trained / total_training_days))

    st.markdown("---")
    st.caption("Training Progress")
    st.progress(training_progress)
    st.caption(f"Day {max(0, days_trained)} of {total_training_days}")

    # Last Sync Status
    st.markdown("---")
    st.caption("**Last Sync**")

    for user_info in sorted_users:
        display_name = user_display_name(user_info)
        last_synced = user_info.get("last_synced_at")
        if last_synced:
            try:
                dt = datetime.fromisoformat(last_synced)
                st.caption(f"🟢 {display_name}: {format_time_ago(dt)}")
            except (ValueError, TypeError):
                st.caption(f"🟡 {display_name}: Never")
        else:
            st.caption(f"🟡 {display_name}: Never")

    render_sync_button()

# --- Fetch all activities ---
all_activities = get_cached_activities(limit=1000)

if not all_activities:
    with main_col:
        st.warning("No activity data yet. Visit **Settings** to sync your Garmin data.")
    st.stop()

running_activities = [a for a in all_activities if a["activity_type"] in RUNNING_TYPES]

with main_col:
    # --- Cumulative Group Stats ---
    st.markdown("### 🎯 Group Stats (All Time)")

    # Custom CSS to make metric values larger
    st.markdown(
        """
    <style>
    [data-testid="stMetricValue"] {
        font-size: 2rem;
    }
    [data-testid="stMetricLabel"] {
        font-size: 1.1rem;
    }
    </style>
    """,
        unsafe_allow_html=True,
    )

    total_distance = sum((a["distance_m"] or 0) for a in running_activities) / 1000
    total_activities = len(running_activities)
    total_duration = sum((a["duration_s"] or 0) for a in running_activities)
    total_calories = sum((a["calories"] or 0) for a in running_activities)
    total_steps = sum((a.get("steps") or 0) for a in running_activities)

    activity_types = defaultdict(int)
    for a in running_activities:
        activity_types[a["activity_type"]] += 1

    if activity_types:
        most_common_type, most_common_count = max(
            activity_types.items(), key=lambda x: x[1]
        )
        most_common_name = format_activity_type(most_common_type)
    else:
        most_common_name = "N/A"
        most_common_count = 0

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("🏃 Total Distance", f"{total_distance:.1f} km")
    col2.metric("📊 Total Activities", f"{total_activities}")
    col3.metric("⏱️ Total Time", f"{format_duration(total_duration)}")
    col4.metric("🔥 Total Calories", f"{total_calories:,}")
    col5.metric("👣 Total Steps", f"{total_steps:,}")

    st.caption(
        f"🏃 Running activities (incl. trail & treadmill) • "
        f"Most popular: **{most_common_name}** ({most_common_count} times)"
    )

    st.markdown("")
    st.markdown("---")

    # --- Per-Person Target Bar Chart ---
    st.markdown("### 🎯 Training KM Target")

    names = []
    distances = []
    efforts = []

    for user_info in sorted_users:
        user = user_info["name"]
        user_activities = [a for a in running_activities if a["user_name"] == user]

        dist_km = sum((a.get("distance_m") or 0) / 1000 for a in user_activities)
        effort_km = sum(
            calculate_effort_distance(
                a.get("distance_m") or 0, a.get("elevation_gain_m") or 0
            )
            for a in user_activities
        )

        names.append(user_display_name(user_info))
        distances.append(dist_km)
        efforts.append(effort_km)

    target_bar_fig = go.Figure()
    target_bar_fig.add_trace(
        go.Bar(
            x=names,
            y=distances,
            name="Distance",
            marker_color="#4b9eff",
            text=[f"{d:.0f}" for d in distances],
            textposition="auto",
        )
    )
    target_bar_fig.add_trace(
        go.Bar(
            x=names,
            y=efforts,
            name="Effort Distance",
            marker_color="#4bff91",
            text=[f"{e:.0f}" for e in efforts],
            textposition="auto",
        )
    )
    target_bar_fig.add_hline(
        y=TARGET_KM,
        line_dash="dash",
        line_color="#ff4b4b",
        line_width=2,
        annotation_text=f"Target: {TARGET_KM} km",
        annotation_position="top left",
        annotation_font_color="#ff4b4b",
    )
    # Grow with the bars once the group runs past the target, but never shrink
    # below it — the target line has to stay on screen early in the season.
    axis_max = max([TARGET_KM, *distances, *efforts]) * 1.1

    target_bar_fig.update_layout(
        template="plotly_dark",
        height=350,
        margin=dict(l=0, r=0, t=10, b=0),
        barmode="group",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        yaxis_title="km",
        yaxis=dict(range=[0, axis_max]),
    )
    st.plotly_chart(target_bar_fig, use_container_width=True)

st.markdown("---")


def plot_cumulative_per_user(
    activities: list[dict],
    value_fn,
    yaxis_title: str,
    hover_suffix: str,
) -> go.Figure:
    """Line chart of a per-activity value accumulated over time, one trace per user."""
    fig = go.Figure()

    for idx, user_info in enumerate(sorted_users):
        user = user_info["name"]
        display_name = user_display_name(user_info)
        color = USER_COLORS[idx % len(USER_COLORS)]

        user_acts = [
            a for a in activities if a["user_name"] == user and a.get("start_time")
        ]
        user_acts.sort(key=lambda a: a["start_time"])
        if not user_acts:
            continue

        dates = []
        cumulative = []
        running_total = 0.0
        for a in user_acts:
            running_total += value_fn(a)
            dates.append(a["start_time"][:10])  # YYYY-MM-DD
            cumulative.append(running_total)

        fig.add_trace(
            go.Scatter(
                x=dates,
                y=cumulative,
                mode="lines+markers",
                name=display_name,
                line=dict(color=color, width=2),
                marker=dict(size=4),
                hovertemplate="%{x}<br><b>%{y:.1f} " + hover_suffix + "</b><extra>"
                + display_name
                + "</extra>",
            )
        )

    fig.update_layout(
        template="plotly_dark",
        height=380,
        margin=dict(l=0, r=0, t=10, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        xaxis_title=None,
        yaxis_title=yaxis_title,
        hovermode="x unified",
    )
    return fig


# --- Cumulative Running Distance ---
st.markdown("### 📈 Cumulative Running Distance")
st.plotly_chart(
    plot_cumulative_per_user(
        running_activities,
        lambda a: (a.get("distance_m") or 0) / 1000,
        yaxis_title="Cumulative km",
        hover_suffix="km",
    ),
    use_container_width=True,
)

st.markdown("---")

# --- Cumulative Training Effort (Running + Backcountry Skiing) ---
st.markdown("### ⛷️ Cumulative Training Effort")
st.caption(
    "Running + Backcountry Skiing • Skiing counts half distance (uphill only) + full elevation"
)

training_activities = [
    a for a in all_activities if a["activity_type"] in TRAINING_TYPES
]
st.plotly_chart(
    plot_cumulative_per_user(
        training_activities,
        calculate_training_effort,
        yaxis_title="Cumulative effort km",
        hover_suffix="km effort",
    ),
    use_container_width=True,
)

st.markdown("---")

# --- Cumulative Active Calories ---
st.markdown("### 🔥 Cumulative Active Calories")
st.caption(
    "Calories burned during activities only (excludes resting/BMR) • All activity types"
)
st.plotly_chart(
    plot_cumulative_per_user(
        all_activities,
        lambda a: a.get("active_calories") or 0,
        yaxis_title="Active calories",
        hover_suffix="cal",
    ),
    use_container_width=True,
)

st.markdown("---")

# --- Weekly Stats (Current Week) ---
st.markdown("### 📊 This Week (Starting Monday)")

current_week_start = get_current_monday().strftime("%Y-%m-%d")
weekly_data = defaultdict(
    lambda: {
        "distance": 0,
        "effort_distance": 0,
        "duration": 0,
        "activities": 0,
        "active_calories": 0,
    }
)

for activity in running_activities:
    if get_week_start(activity["start_time"]) != current_week_start:
        continue
    user = activity["user_name"]
    weekly_data[user]["distance"] += (activity["distance_m"] or 0) / 1000
    weekly_data[user]["effort_distance"] += calculate_effort_distance(
        activity.get("distance_m") or 0, activity.get("elevation_gain_m") or 0
    )
    weekly_data[user]["duration"] += activity["duration_s"] or 0
    weekly_data[user]["activities"] += 1
    weekly_data[user]["active_calories"] += activity.get("active_calories") or 0

cols = st.columns(len(sorted_users))
for idx, user_info in enumerate(sorted_users):
    data = weekly_data[user_info["name"]]
    with cols[idx]:
        st.metric(
            label=f"🏃 {user_display_name(user_info)}",
            value=f"{data['distance']:.1f} km ({data['effort_distance']:.1f} km_effort)",
            delta=f"{data['activities']} activities",
        )
        st.caption(
            f"⏱️ {format_duration(data['duration'])} | 🔥 {data['active_calories']} cal"
        )

st.markdown("---")

# --- Weekly Distance Trend (Monday-based, from data start) ---
st.markdown("### 📈 Weekly Distance (Monday to Sunday)")

data_start = datetime.fromisoformat(DATA_START_DATE)
first_monday = data_start + timedelta(days=(7 - data_start.weekday()) % 7)
current_monday = get_current_monday()
week_labels = []
m = first_monday
while m <= current_monday:
    week_labels.append(m.strftime("%Y-%m-%d"))
    m += timedelta(weeks=1)

weeks_data = defaultdict(lambda: defaultdict(float))
for activity in running_activities:
    week = get_week_start(activity["start_time"])
    if week in week_labels:
        weeks_data[week][activity["user_name"]] += (activity["distance_m"] or 0) / 1000

# ISO week numbers as labels (W01, W02, ...)
week_numbers = [
    f"W{datetime.strptime(w, '%Y-%m-%d').isocalendar()[1]:02d}" for w in week_labels
]

chart_rows = []
for week_idx, week in enumerate(week_labels):
    for user_info in sorted_users:
        chart_rows.append(
            {
                "Week": week_numbers[week_idx],
                "Runner": user_display_name(user_info),
                "Distance (km)": weeks_data[week][user_info["name"]],
            }
        )

chart_df = pd.DataFrame(chart_rows)

chart = (
    alt.Chart(chart_df)
    .mark_bar()
    .encode(
        x=alt.X("Week:N", title="Week", sort=week_numbers),
        y=alt.Y(
            "Distance (km):Q",
            scale=alt.Scale(domain=[0, chart_df["Distance (km)"].max() * 1.1]),
        ),
        color=alt.Color(
            "Runner:N", scale=alt.Scale(range=USER_COLORS[: len(sorted_users)])
        ),
        xOffset="Runner:N",
    )
    .properties(height=400)
)

st.altair_chart(chart, use_container_width=True)

st.markdown("---")

# --- Monthly Recap (calendar months, data start → current month) ---
st.markdown("### 📅 Monthly Recap (2026)")

monthly_data = defaultdict(
    lambda: defaultdict(
        lambda: {"distance": 0, "effort_distance": 0, "activities": 0, "duration": 0}
    )
)

for activity in running_activities:
    month = get_month_key(activity["start_time"])
    user = activity["user_name"]
    monthly_data[month][user]["distance"] += (activity["distance_m"] or 0) / 1000
    monthly_data[month][user]["effort_distance"] += calculate_effort_distance(
        activity.get("distance_m") or 0, activity.get("elevation_gain_m") or 0
    )
    monthly_data[month][user]["activities"] += 1
    monthly_data[month][user]["duration"] += activity["duration_s"] or 0

# All months from data start through the current month
months_to_show = []
month_cursor = data_start.replace(day=1)
now = datetime.now()
while month_cursor <= now:
    months_to_show.append((month_cursor.strftime("%Y-%m"), month_cursor.strftime("%B")))
    month_cursor = (month_cursor.replace(day=28) + timedelta(days=4)).replace(day=1)

table_data = []
for user_info in sorted_users:
    row = {"Runner": user_display_name(user_info)}
    for month_key, month_name in months_to_show:
        data = monthly_data[month_key][user_info["name"]]
        has_data = data["activities"] > 0
        row[f"{month_name} [km]"] = round(data["distance"], 1) if has_data else None
        row[f"{month_name} [km effort]"] = (
            round(data["effort_distance"], 1) if has_data else None
        )
        row[f"{month_name} [#]"] = data["activities"] if has_data else None
    table_data.append(row)

if table_data:
    df = pd.DataFrame(table_data)
    st.dataframe(df, hide_index=True, use_container_width=True)

st.markdown("---")

# --- Recent Activities (all types) ---
st.markdown("### 🏃 Recent Activities")

users_by_name = {u["name"]: u for u in users}
activity_rows = []
for activity in get_cached_activities(limit=20):
    user_info = users_by_name.get(activity["user_name"])
    display_name = (
        user_display_name(user_info)
        if user_info
        else activity["user_name"].capitalize()
    )

    dt = datetime.fromisoformat(activity["start_time"].replace("Z", "+00:00"))
    distance_km = (activity["distance_m"] or 0) / 1000
    elevation_gain = activity.get("elevation_gain_m") or 0

    activity_rows.append(
        {
            "Date": dt.strftime("%b %d, %H:%M"),
            "Who": display_name,
            "Type": format_activity_type_row(activity),
            "Distance [km]": round(distance_km, 1),
            "Elevation [m]": int(elevation_gain) if elevation_gain > 0 else None,
            "Effort Dist [km]": round(
                calculate_effort_distance(
                    activity["distance_m"] or 0, elevation_gain
                ),
                1,
            ),
            "Duration": format_duration(activity["duration_s"] or 0),
        }
    )

if activity_rows:
    df = pd.DataFrame(activity_rows)
    st.dataframe(df, hide_index=True, use_container_width=True, height=500)
