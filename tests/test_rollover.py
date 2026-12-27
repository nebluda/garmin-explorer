"""Year rollover: sync window, seasons, and both pages on awkward dates."""

import sqlite3
from datetime import date

import pytest
import time_machine
from streamlit.testing.v1 import AppTest

import lib.cache as cache
import lib.database as database
from lib.seasons import next_race_season, season_end, season_for_year, week_starts

ACTIVITY = {"activityType": {"typeKey": "running"}, "distance": 10_000, "duration": 3600}


def activity(garmin_id, start):
    return {**ACTIVITY, "activityId": garmin_id, "startTimeLocal": start}


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "garmin.db")
    database.init_db()
    for name in ("anto", "arnaud", "jeff"):
        database.upsert_user(name, display_name=name.title())
    database.upsert_activities(
        "anto",
        [
            activity(1, "2026-01-02 08:00:00"),
            activity(2, "2026-12-30 08:00:00"),
        ],
    )


def test_sync_keeps_2027_and_drops_2025(db, monkeypatch):
    fetched = [
        activity(10, "2025-12-31 08:00:00"),
        activity(11, "2026-12-31 08:00:00"),
        activity(12, "2027-01-01 08:00:00"),
        activity(13, "2028-02-29 08:00:00"),
    ]
    monkeypatch.setattr(cache, "resume", lambda name: None)
    monkeypatch.setattr(cache, "get_display_name", lambda client: "Jeff")
    monkeypatch.setattr(cache, "get_activities", lambda client, start_date: fetched)
    assert cache.sync_user("jeff")["fetched"] == 3
    ids = {a["garmin_id"] for a in database.get_cached_activities("jeff")}
    assert ids == {11, 12, 13}


def test_limit_none_returns_everything(db):
    database.upsert_activities(
        "jeff", [activity(i, "2027-03-01 08:00:00") for i in range(100, 1300)]
    )
    assert len(database.get_cached_activities(limit=None)) == 1202
    assert len(database.get_cached_activities(limit=20)) == 20


@pytest.mark.parametrize(
    "today, name",
    [
        (date(2026, 10, 25), "2026"),
        (date(2026, 10, 26), "Spring 2027"),
        (date(2027, 4, 24), "Spring 2027"),
        (date(2027, 4, 25), "Autumn 2027"),
        (date(2027, 10, 25), None),
    ],
)
def test_next_race(today, name):
    season = next_race_season(today)
    assert (season.name if season else None) == name


def test_season_windows():
    spring = season_for_year(2027, date(2027, 1, 1))
    assert spring.name == "Spring 2027"
    assert season_end(spring) == date(2027, 4, 25)
    assert season_for_year(2027, date(2027, 4, 26)).name == "Autumn 2027"
    assert season_end(season_for_year(2026, date(2028, 1, 1))) == date(2026, 12, 31)
    assert season_for_year(2028, date(2028, 1, 1)) is None


def test_week_starts_never_empty_on_new_year():
    for year in range(2026, 2040):
        assert len(week_starts(year, date(year, 1, 1))) == 1


@pytest.mark.parametrize("page", ["pages/dashboard.py", "pages/stream.py"])
@pytest.mark.parametrize(
    "today",
    [
        "2026-10-25", "2026-12-27", "2026-12-31", "2027-01-01", "2027-01-04",
        "2027-04-24", "2027-04-26", "2027-10-24", "2027-12-31", "2028-01-01",
        "2028-02-29",
    ],
)
def test_pages_render(db, page, today):
    with time_machine.travel(f"{today} 12:00:00+00:00", tick=True):
        app = AppTest.from_file(f"../{page}", default_timeout=30).run()
        assert not app.exception
        if "dashboard" in page:
            assert app.selectbox[0].value == int(today[:4])
            text = " ".join(m.value for m in app.markdown)
            assert ">-" not in text  # no negative countdown
            for year in app.selectbox[0].options:
                app.selectbox[0].set_value(int(year)).run()
                assert not app.exception
