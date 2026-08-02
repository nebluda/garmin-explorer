"""
Generate fake users and activities for testing.
"""

import random
from datetime import datetime, timedelta

from lib.database import upsert_activities, upsert_user

# Witty fake names
FAKE_NAMES = [
    "speedy_gonzales",
    "forest_gump",
    "flash_gordon",
    "usain_bolt_wannabe",
    "couch_potato_no_more",
    "marathon_maniac",
    "slowpoke_rodriguez",
    "running_man",
    "gazelle_legs",
    "chariots_of_fire",
    "road_runner",
    "sonic_the_jogger",
    "pavement_pounder",
    "asphalt_assassin",
    "trail_blazer_99",
]

# Activity types distribution (weighted)
ACTIVITY_TYPES = [
    ("running", 0.5),
    ("trail_running", 0.1),
    ("cycling", 0.2),
    ("walking", 0.1),
    ("swimming", 0.05),
    ("hiking", 0.05),
]

# Multi-sport session templates: (session name, legs in order)
MULTISPORT_TEMPLATES = [
    (
        "Triathlon",
        ["open_water_swimming", "transition", "cycling", "transition", "running"],
    ),
    ("Duathlon", ["running", "transition", "cycling", "transition", "running"]),
    ("Brick Workout", ["cycling", "running"]),
]


def generate_fake_email(name: str) -> str:
    """Generate a fake Garmin email."""
    return f"{name}@fake-runner.test"


def generate_fake_display_name(name: str) -> str:
    """Generate a display name from username."""
    return name.replace("_", " ").title()


def generate_fake_activity(
    activity_id: int, days_ago: int, activity_type: str = "running"
) -> dict:
    """Generate a single fake activity."""
    # Random time of day (prefer morning/evening)
    hour = random.choice([6, 7, 8, 17, 18, 19, 12])
    minute = random.randint(0, 59)

    start_time = datetime.now() - timedelta(
        days=days_ago, hours=24 - hour, minutes=60 - minute
    )

    # Generate realistic distances based on activity type
    if activity_type == "running":
        distance_km = random.uniform(3.0, 21.0)  # 3-21km
        pace_min_per_km = random.uniform(4.5, 6.5)  # 4:30-6:30 min/km
    elif activity_type == "trail_running":
        distance_km = random.uniform(5.0, 25.0)
        pace_min_per_km = random.uniform(5.5, 8.0)  # slower on trails
    elif activity_type == "cycling":
        distance_km = random.uniform(15.0, 80.0)  # 15-80km
        pace_min_per_km = random.uniform(1.5, 2.5)  # faster pace
    elif activity_type == "walking":
        distance_km = random.uniform(2.0, 10.0)
        pace_min_per_km = random.uniform(10.0, 15.0)
    elif activity_type in ("swimming", "open_water_swimming"):
        distance_km = random.uniform(0.5, 3.0)
        pace_min_per_km = random.uniform(25.0, 35.0)
    elif activity_type == "transition":
        distance_km = random.uniform(0.02, 0.08)  # racking a bike, changing shoes
        pace_min_per_km = random.uniform(20.0, 40.0)
    else:  # hiking
        distance_km = random.uniform(5.0, 20.0)
        pace_min_per_km = random.uniform(8.0, 12.0)

    distance_m = distance_km * 1000
    duration_s = distance_km * pace_min_per_km * 60
    calories = int(distance_km * random.uniform(60, 80))  # ~60-80 cal/km
    active_calories = int(calories * random.uniform(0.80, 0.90))  # 80-90% of total

    # Generate realistic elevation gain based on activity type
    if activity_type == "running":
        elevation_gain = random.uniform(0, 150)  # 0-150m for runs
    elif activity_type == "trail_running":
        elevation_gain = random.uniform(100, 600)  # hilly trails
    elif activity_type == "cycling":
        elevation_gain = random.uniform(50, 500)  # More elevation for cycling
    elif activity_type == "hiking":
        elevation_gain = random.uniform(100, 800)  # Significant for hiking
    elif activity_type == "walking":
        elevation_gain = random.uniform(0, 100)
    else:  # swimming, transition
        elevation_gain = 0  # No elevation in pool

    # Generate steps (roughly 1300-1500 steps/km for running/walking)
    if activity_type in ["running", "trail_running", "walking", "hiking"]:
        steps_per_km = random.uniform(1300, 1500)
        steps = int(distance_km * steps_per_km)
    else:
        steps = 0  # No steps for cycling/swimming

    bmr_calories = int(calories * random.uniform(0.10, 0.20))
    moderate_minutes = random.randint(5, 20) if activity_type in ["running", "trail_running", "walking", "hiking"] else 0
    vigorous_minutes = random.randint(10, 40) if activity_type in ["running", "trail_running"] else 0

    return {
        "activityId": activity_id,
        "activityType": {"typeKey": activity_type},
        "distance": distance_m,
        "duration": duration_s,
        "calories": calories,
        "bmrCalories": bmr_calories,
        "moderateIntensityMinutes": moderate_minutes,
        "vigorousIntensityMinutes": vigorous_minutes,
        "steps": steps,
        "elevationGain": elevation_gain,
        "startTimeLocal": start_time.isoformat(),
        "startTimeGMT": start_time.isoformat(),
    }


def generate_fake_multisport(
    parent_id: int, days_ago: int, template: tuple[str, list[str]] | None = None
) -> list[dict]:
    """
    Generate the legs of a fake multi-sport session, already split the way
    lib/garmin.py stores a real one: one activity per sport, each carrying
    parentId so it's recognisable as part of the same session.
    """
    session_name, leg_types = template or random.choice(MULTISPORT_TEMPLATES)

    legs = []
    for idx, leg_type in enumerate(leg_types):
        leg = generate_fake_activity(
            activity_id=parent_id + 1 + idx,
            days_ago=days_ago,
            activity_type=leg_type,
        )
        leg["activityName"] = f"{session_name} — {leg_type.replace('_', ' ').title()}"
        leg["parentId"] = parent_id
        legs.append(leg)

    # Run the legs back to back, starting from the first one's timestamp
    leg_start = datetime.fromisoformat(legs[0]["startTimeLocal"])
    for leg in legs:
        leg["startTimeLocal"] = leg_start.isoformat()
        leg["startTimeGMT"] = leg_start.isoformat()
        leg_start += timedelta(seconds=leg["duration"])

    return legs


def create_fake_user(
    name: str | None = None,
    activity_count: int = 30,
    multisport_count: int = 1,
) -> dict:
    """
    Create a fake user with realistic activities.

    Args:
        name: Username (will pick random if None)
        activity_count: Number of activities to generate (default 30)
        multisport_count: Number of multi-sport sessions to add on top (default 1)

    Returns:
        dict with user info and activities created
    """
    if name is None:
        # Pick random unused name
        name = random.choice(FAKE_NAMES)

    email = generate_fake_email(name)
    display_name = generate_fake_display_name(name)

    # Register user
    upsert_user(name, garmin_email=email, display_name=display_name)

    # Generate activities spread over last 90 days
    activities = []
    for i in range(activity_count):
        # Pick activity type based on weighted distribution
        activity_type = random.choices(
            [t[0] for t in ACTIVITY_TYPES],
            weights=[t[1] for t in ACTIVITY_TYPES],
        )[0]

        # Spread activities over 90 days, with some clustering
        days_ago = random.randint(0, 90)

        activity = generate_fake_activity(
            activity_id=100000 + random.randint(1000, 99999),
            days_ago=days_ago,
            activity_type=activity_type,
        )
        activities.append(activity)

    # Multi-sport sessions, stored as their individual legs
    multisport_legs = 0
    for i in range(multisport_count):
        legs = generate_fake_multisport(
            parent_id=900000 + (i * 100) + random.randint(0, 99),
            days_ago=random.randint(0, 90),
        )
        activities.extend(legs)
        multisport_legs += len(legs)

    # Insert activities into database
    new_count = upsert_activities(name, activities)

    return {
        "name": name,
        "email": email,
        "display_name": display_name,
        "activities_created": new_count,
        "total_activities": activity_count,
        "multisport_sessions": multisport_count,
        "multisport_legs": multisport_legs,
    }


def get_available_fake_names() -> list[str]:
    """Get list of fake names that aren't already used."""
    from lib.database import get_all_users

    existing_users = {u["name"] for u in get_all_users()}
    return [name for name in FAKE_NAMES if name not in existing_users]
