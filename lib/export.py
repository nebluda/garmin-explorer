"""
Writes site/data.json, the only file the public site reads.

Everything in it is public: keep emails, activity names and locations out.
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from lib.config import SEASONS
from lib.database import get_all_users, get_cached_activities

logger = logging.getLogger(__name__)

SITE_DATA = Path(__file__).parent.parent / "site" / "data.json"


def _utc_iso(value: str | None) -> str | None:
    """last_synced_at is stored in server local time without a zone."""
    if not value:
        return None
    local = datetime.fromisoformat(value).astimezone()
    return local.astimezone(timezone.utc).isoformat(timespec="seconds")


def build_site_data() -> dict:
    """Public snapshot of runners, seasons and activities (newest first)."""
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runners": [
            {
                "key": u["name"],
                "name": u["name"].replace("_", " ").title(),
                "synced_at": _utc_iso(u["last_synced_at"]),
            }
            for u in get_all_users()
        ],
        "seasons": [
            {
                "name": s.name,
                "race": s.race_name,
                "race_date": s.race_date.isoformat(),
                "confirmed": s.race_date_confirmed,
                "start": s.start.isoformat(),
                "training_start": s.training_start.isoformat(),
                "target_km": s.target_km,
                "goals": s.goals,
            }
            for s in SEASONS
        ],
        "activities": [
            {
                "who": a["user_name"],
                "start": a["start_time"][:16].replace("T", " "),
                "type": a["activity_type"] or "unknown",
                "m": round(a["distance_m"] or 0),
                "up": round(a["elevation_gain_m"] or 0),
                "s": round(a["duration_s"] or 0),
                "cal": a["calories"] or 0,
                "active_cal": a["active_calories"] or 0,
                "steps": a["steps"] or 0,
                "leg": a["parent_garmin_id"] is not None,
            }
            for a in get_cached_activities(limit=None)
            if a["start_time"]
        ],
    }


def export_site_data(path: Path = SITE_DATA) -> None:
    """Write the snapshot atomically and world-readable (Caddy serves it)."""
    data = build_site_data()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":")))
    os.chmod(tmp, 0o644)  # the services run with UMask=0077
    tmp.replace(path)
    logger.info("Exported %d activities to %s", len(data["activities"]), path)
