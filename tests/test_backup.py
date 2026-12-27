import sqlite3
from datetime import date, timedelta

from scripts.backup_db import KEEP, backup


def test_backup_keeps_last_copies_and_leaves_manual_ones(tmp_path):
    with sqlite3.connect(tmp_path / "garmin.db") as db:
        db.execute("CREATE TABLE t (x)")
        db.execute("INSERT INTO t VALUES (42)")
    (tmp_path / "backups").mkdir()
    manual = tmp_path / "backups" / "garmin-before-rollover.db"
    manual.touch()
    for i in range(KEEP + 3):
        last = backup(tmp_path, date(2027, 1, 1) + timedelta(days=i))
    assert len(list(last.parent.glob("daily-*.db"))) == KEEP
    assert manual.exists()
    assert sqlite3.connect(last).execute("SELECT x FROM t").fetchone() == (42,)
