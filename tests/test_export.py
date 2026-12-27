"""site/data.json: complete, public fields only, readable by the web server."""

import json
import stat

import lib.database as database
from lib.export import export_site_data


def test_export(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "garmin.db")
    database.init_db()
    database.upsert_user("jeff", "secret@example.com", "Jeff Private Name")
    database.upsert_activities(
        "jeff",
        [
            {
                "activityId": 7,
                "activityName": "Secret Street run",
                "startLatitude": 46.5,
                "activityType": {"typeKey": "trail_running"},
                "distance": 12_340.4,
                "elevationGain": 512.3,
                "duration": 5400,
                "calories": 800,
                "bmrCalories": 100,
                "steps": 9000,
                "startTimeLocal": "2027-01-01 08:15:30",
            }
        ],
    )
    path = tmp_path / "site" / "data.json"
    export_site_data(path)
    text = path.read_text()
    for private in ("secret", "Secret", "Private", "46.5", "activityName"):
        assert private not in text
    data = json.loads(text)
    assert data["runners"] == [{"key": "jeff", "name": "Jeff", "synced_at": None}]
    assert data["activities"] == [
        {
            "who": "jeff", "start": "2027-01-01 08:15", "type": "trail_running",
            "m": 12340, "up": 512, "s": 5400, "cal": 800, "active_cal": 700,
            "steps": 9000, "leg": False,
        }
    ]
    assert stat.S_IMODE(path.stat().st_mode) == 0o644
