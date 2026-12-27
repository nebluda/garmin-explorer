"""
Dashboard page — group fitness overview.

Features:
- Countdown to the next race in lib/config.py SEASONS, with per-runner goals
- Year selector (defaults to the current year)
- Cumulative group stats (running incl. trail)
- Training km target chart
- Cumulative distance / training effort / active calories charts
- Weekly km stats per user (Monday-based weeks)
- Monthly recap and recent activities table
"""

from collections import defaultdict
from datetime import date, datetime

import altair as alt
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib.config import (
    RUNNING_TYPES,
    TRAINING_TYPES,
    USER_COLORS,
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
from lib.seasons import (
    available_years,
    next_race_season,
    season_end,
    season_for_year,
    week_starts,
)
from lib.ui import render_sync_button

st.title("🏠 Dashboard")

# --- Check if we have data ---
users = get_all_users()
if not users:
    st.info("👋 Welcome! Connect your Garmin account in **Settings** to get started.")
    st.stop()

sorted_users = sorted(users, key=lambda u: u["name"])

today = date.today()
year = st.selectbox("Year", available_years(today), width=140)

# --- Layout: Countdown in left, stats in right ---
left_col, main_col = st.columns([1, 2])

with left_col:
    # Race countdown (next planned race, race day included)
    season = next_race_season(today)
    if season is None:
        st.markdown("### 🏁 No race planned")
        st.caption("Add the next season to `SEASONS` in `lib/config.py`.")
    else:
        days_to_race = (season.race_date - today).days
        race_date_str = f"{season.race_date:%B %d, %Y}"
        if not season.race_date_confirmed:
            race_date_str += " (to confirm)"
        countdown = str(days_to_race) if days_to_race else "🎉"
        countdown_label = {0: "Race day!", 1: "day to go"}.get(
            days_to_race, "days to go"
        )

        st.markdown(
            f"""
    <div style="text-align: center; padding: 1.5rem 0;">
        <h3 style="margin-bottom: 0.5rem;">🏃‍♂️ {season.race_name}</h3>
        <h1 style="font-size: 4rem; margin: 0; color: #ff4b4b;">{countdown}</h1>
        <h4 style="margin-top: 0.5rem;">{countdown_label}</h4>
        <p style="color: #888; font-size: 1rem;">{race_date_str}</p>
    </div>
    """,
            unsafe_allow_html=True,
        )

        # Race goals
        st.caption("**Race Goals**")
        if not season.goals:
            st.caption("🎯 To be decided")
        for user_info in sorted_users:
            goal = season.goals.get(user_info["name"])
            if goal:
                st.caption(f"🎯 {user_display_name(user_info)}: {goal}")

        # Training progress
        st.markdown("---")
        st.caption("Training Progress")
        total_days = (season.race_date - season.training_start).days
        days_trained = (today - season.training_start).days
        st.progress(max(0.0, min(1.0, days_trained / total_days)))
        if days_trained < 0:
            st.caption(f"Starts {season.training_start:%B %d, %Y}")
        else:
            st.caption(f"Day {days_trained} of {total_days}")

    st.markdown("---")
    # Last Sync Status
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
cached_activities = get_cached_activities(limit=None)
all_activities = [
    a for a in cached_activities if (a["start_time"] or "").startswith(str(year))
]

if not cached_activities:
    with main_col:
        st.warning("No activity data yet. Visit **Settings** to sync your Garmin data.")
    st.stop()

running_activities = [a for a in all_activities if a["activity_type"] in RUNNING_TYPES]

with main_col:
    # --- Cumulative Group Stats ---
    st.markdown(f"### 🎯 Group Stats ({year})")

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
    # Past years show their last season; the current year, the one in progress.
    target_season = season_for_year(year, today)
    target_km = (target_season.target_km if target_season else None) or 0
    if target_season:
        first_day = target_season.start.isoformat()
        last_day = season_end(target_season).isoformat()
        season_running = [
            a
            for a in running_activities
            if first_day <= a["start_time"][:10] <= last_day
        ]
        st.markdown(f"### 🎯 Training KM Target ({target_season.name})")
    else:
        season_running = running_activities
        st.markdown("### 🎯 Training KM")

    names = []
    distances = []
    efforts = []

    for user_info in sorted_users:
        user = user_info["name"]
        user_activities = [a for a in season_running if a["user_name"] == user]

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
    if target_km:
        target_bar_fig.add_hline(
            y=target_km,
            line_dash="dash",
            line_color="#ff4b4b",
            line_width=2,
            annotation_text=f"Target: {target_km} km",
            annotation_position="top left",
            annotation_font_color="#ff4b4b",
        )
    # Grow with the bars once the group runs past the target, but never shrink
    # below it — the target line has to stay on screen early in the season.
    axis_max = max([target_km, *distances, *efforts, 1]) * 1.1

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

for activity in cached_activities:
    if activity["activity_type"] not in RUNNING_TYPES:
        continue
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

# --- Weekly Distance Trend (Monday-based, selected year) ---
st.markdown("### 📈 Weekly Distance (Monday to Sunday)")

week_labels = [w.isoformat() for w in week_starts(year, today)]

weeks_data = defaultdict(lambda: defaultdict(float))
for activity in running_activities:
    week = get_week_start(activity["start_time"])
    if week in week_labels:
        weeks_data[week][activity["user_name"]] += (activity["distance_m"] or 0) / 1000

# ISO week numbers as labels (W01, W02, ...)
week_numbers = [
    f"W{date.fromisoformat(w).isocalendar()[1]:02d}" for w in week_labels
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
            scale=alt.Scale(domain=[0, max(chart_df["Distance (km)"].max(), 1) * 1.1]),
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

# --- Monthly Recap (calendar months of the selected year) ---
st.markdown(f"### 📅 Monthly Recap ({year})")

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

# All months of the year, up to the current one
last_month = today.month if year == today.year else 12
months_to_show = [
    (f"{year}-{month:02d}", date(year, month, 1).strftime("%B"))
    for month in range(1, last_month + 1)
]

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
for activity in all_activities[:20]:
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
