import sqlite3
from datetime import datetime
from pathlib import Path

from database.models import GESTURES_TABLE

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "airmouse.db"


class GestureLog:
    def __init__(self, path=DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.execute(GESTURES_TABLE)
        self.conn.commit()

    def add(self, kind, value):
        self.conn.execute(
            "INSERT INTO gestures (ts, kind, value) VALUES (?, ?, ?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), kind, str(value)),
        )
        self.conn.commit()

    def recent(self, limit=10):
        rows = self.conn.execute(
            "SELECT id, ts, kind, value FROM gestures ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [
            {"id": row[0], "ts": row[1], "kind": row[2], "value": row[3]}
            for row in rows.fetchall()
        ]

    def close(self):
        self.conn.close()
