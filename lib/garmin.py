"""
Garmin Connect API wrapper with persistent token management.

Each user's OAuth tokens are stored in data/tokens/{user_name}/ via Garth.
Tokens are valid for ~1 year. On subsequent calls, the client re-authenticates
from the stored token without needing email/password.
"""

import logging
from collections.abc import Collection
from datetime import date, timedelta
from pathlib import Path

from garminconnect import Garmin

from lib.config import MULTISPORT_TYPE_KEYS

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"
TOKENS_DIR = DATA_DIR / "tokens"


def get_connected_users() -> list[str]:
    """Users with stored OAuth tokens (non-empty data/tokens/<name>/ directory)."""
    if not TOKENS_DIR.exists():
        return []
    return [
        d.name
        for d in sorted(TOKENS_DIR.iterdir())
        if d.is_dir() and any(d.iterdir())
    ]


def _token_dir(user_name: str) -> str:
    """Return the token storage path for a user, creating it if needed."""
    path = TOKENS_DIR / user_name
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def login(user_name: str, email: str, password: str) -> Garmin:
    """
    Authenticate with Garmin Connect using email/password.
    Saves OAuth tokens to disk for future use.

    Returns an authenticated Garmin client.
    """
    token_dir = _token_dir(user_name)
    client = Garmin(email, password)
    client.login()
    client.garth.dump(token_dir)
    logger.info("Authenticated and saved tokens for %s", user_name)
    return client


def resume(user_name: str) -> Garmin:
    """
    Re-authenticate from stored tokens (no email/password needed).
    Raises FileNotFoundError if no tokens exist for this user.
    """
    token_dir = _token_dir(user_name)
    token_path = Path(token_dir)

    # Check that token files actually exist
    if not any(token_path.iterdir()):
        raise FileNotFoundError(
            f"No tokens found for user '{user_name}' in {token_dir}"
        )

    client = Garmin()
    client.login(token_dir)
    logger.info("Resumed session from tokens for %s", user_name)
    return client


def get_client(
    user_name: str, email: str | None = None, password: str | None = None
) -> Garmin:
    """
    Get an authenticated Garmin client.
    Tries stored tokens first; falls back to email/password if provided.
    """
    try:
        return resume(user_name)
    except (FileNotFoundError, Exception) as e:
        logger.info("Could not resume session for %s: %s", user_name, e)
        if email and password:
            return login(user_name, email, password)
        raise


def get_activities(
    client: Garmin,
    days: int = 30,
    start_date: str | None = None
) -> list[dict]:
    """
    Fetch activities from Garmin.
    If start_date provided, use it; otherwise fetch last N days.
    """
    if start_date:
        startdate = start_date
    else:
        startdate = (date.today() - timedelta(days=days)).isoformat()
    enddate = date.today().isoformat()
    return client.get_activities_by_date(startdate, enddate)


def get_display_name(client: Garmin) -> str:
    """Get user's display name from Garmin."""
    return client.get_full_name() or "Unknown"


# --- Multi-sport splitting ---


def _type_key(activity: dict) -> str:
    """typeKey of an activity-list entry."""
    return (activity.get("activityType") or {}).get("typeKey") or "unknown"


def is_multisport_parent(activity: dict) -> bool:
    """True if this activity bundles several sports (triathlon, brick, ...)."""
    if activity.get("hasChildren") or activity.get("childIds"):
        return True
    return _type_key(activity) in MULTISPORT_TYPE_KEYS


def _normalize_start_time(value: str | None) -> str | None:
    """
    Detail DTOs use '2026-05-01T10:00:00.0'; the activity-list API uses
    '2026-05-01 10:00:00'. Store the list format so every row parses alike.
    """
    if not value:
        return value
    return value.replace("T", " ").split(".")[0]


def _flatten_activity_detail(detail: dict) -> dict:
    """
    Reshape an /activity-service/activity/{id} response into the flat shape the
    activity-list API returns — the shape upsert_activities() reads.
    """
    summary = detail.get("summaryDTO") or {}
    flat = dict(summary)
    flat["activityId"] = detail.get("activityId")
    flat["activityName"] = detail.get("activityName")
    flat["activityType"] = detail.get("activityTypeDTO") or {}
    flat["startTimeLocal"] = _normalize_start_time(summary.get("startTimeLocal"))
    flat["startTimeGMT"] = _normalize_start_time(summary.get("startTimeGMT"))
    return flat


def _child_activity_ids(client: Garmin, activity: dict, parent_id: int) -> list[int]:
    """Child ids of a multi-sport parent, from the list entry or its detail."""
    child_ids = activity.get("childIds")
    if not child_ids:
        # The activity-list entry doesn't always carry childIds; the detail
        # endpoint always does, under metadataDTO.
        detail = client.get_activity(parent_id) or {}
        child_ids = (detail.get("metadataDTO") or {}).get("childIds")
    return [int(cid) for cid in (child_ids or [])]


def _fetch_children(client: Garmin, activity: dict, parent_id: int) -> list[dict]:
    """Fetch and flatten every leg of a multi-sport parent."""
    children = []
    for child_id in _child_activity_ids(client, activity, parent_id):
        detail = client.get_activity(child_id)
        if not detail:
            continue
        child = _flatten_activity_detail(detail)
        child["activityId"] = child.get("activityId") or child_id
        child["parentId"] = parent_id
        # Legs without their own timestamp inherit the session's, so the
        # sync-window filter still sees them.
        if not child.get("startTimeLocal"):
            child["startTimeLocal"] = activity.get("startTimeLocal")
            child["startTimeGMT"] = activity.get("startTimeGMT")
        children.append(child)
    return children


def expand_multisport_activities(
    client: Garmin,
    activities: list[dict],
    already_expanded: Collection[int] = (),
) -> tuple[list[dict], list[int]]:
    """
    Replace multi-sport parents with their per-sport child activities.

    Garmin returns a multi-sport session as one parent activity typed
    `multi_sport`; the individual legs are separate child activities the
    activity-list API never returns. Keeping the parent would file a whole
    triathlon under a type that matches no metric, so we swap it for its
    children — each with its own sport, distance, elevation and calories.

    `already_expanded` holds parent ids whose legs are already cached; those
    are skipped without any API call.

    Returns `(activities, expanded_parent_ids)`. A parent whose children can't
    be fetched is kept as-is rather than dropped.
    """
    already = {int(i) for i in already_expanded}
    expanded_parents: list[int] = []
    result: list[dict] = []

    for activity in activities:
        if not is_multisport_parent(activity):
            result.append(activity)
            continue

        parent_id = int(activity["activityId"])
        if parent_id in already:
            expanded_parents.append(parent_id)
            continue

        try:
            children = _fetch_children(client, activity, parent_id)
        except Exception as e:
            logger.warning("Could not split multi-sport activity %s: %s", parent_id, e)
            result.append(activity)
            continue

        if not children:
            logger.warning("Multi-sport activity %s reported no legs", parent_id)
            result.append(activity)
            continue

        result.extend(children)
        expanded_parents.append(parent_id)
        logger.info(
            "Split multi-sport activity %s into %d legs: %s",
            parent_id,
            len(children),
            ", ".join(_type_key(c) for c in children),
        )

    return result, expanded_parents
