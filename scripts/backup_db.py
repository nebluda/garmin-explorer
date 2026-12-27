#!/usr/bin/env python3
"""Copy the database to data/backups/daily-YYYY-MM-DD.db, keeping the last 14."""

import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
KEEP = 14


def backup(data: Path = DATA, today: date | None = None) -> Path:
    folder = data / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / f"daily-{today or date.today()}.db"
    tmp = target.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    source_uri = f"file:{data / 'garmin.db'}?mode=ro"
    with (
        closing(sqlite3.connect(source_uri, uri=True)) as source,
        closing(sqlite3.connect(tmp)) as copy,
    ):
        source.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            sys.exit("Backup failed its integrity check")
    tmp.chmod(0o600)
    tmp.replace(target)
    for old in sorted(folder.glob("daily-*.db"))[:-KEEP]:
        old.unlink()
    return target


if __name__ == "__main__":
    print(f"Backed up to {backup()}")
