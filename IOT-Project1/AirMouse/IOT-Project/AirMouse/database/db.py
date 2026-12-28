import sqlite3
from datetime import datetime
from pathlib import Path

from database.models import GESTURES_TABLE, SENSOR_TABLE

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "airmouse.db"


class GestureLog:
    def __init__(self, path=DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=5)
        # WAL: داشبورد می‌تواند همزمان با برنامه اصلی بخواند، بدون قفل شدن
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute(GESTURES_TABLE)
        self.conn.execute(SENSOR_TABLE)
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

    def latest_mode(self):
        row = self.conn.execute(
            "SELECT value FROM gestures WHERE kind='mode' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else "IDLE"

    def counts(self):
        """تعداد کل کلیک چپ، کلیک راست، درگ و اسکرول."""
        c = {"left_click": 0, "right_click": 0, "drag_start": 0, "scroll": 0}
        rows = self.conn.execute(
            "SELECT kind, value, COUNT(*) FROM gestures "
            "WHERE kind IN ('event', 'scroll') GROUP BY kind, value"
        ).fetchall()
        for kind, value, n in rows:
            if kind == "scroll":
                c["scroll"] += n
            elif value in c:
                c[value] += n
        return c

    def age_seconds(self):
        """چند ثانیه از آخرین ثبت گذشته (None اگر هنوز چیزی ثبت نشده)."""
        row = self.conn.execute("SELECT ts FROM gestures ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        last = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
        return max(0, int((datetime.now() - last).total_seconds()))

    def add_sensor(self, s):
        self.conn.execute(
            "INSERT INTO sensor_data (ts, ax, ay, az, gx, gy, gz, shake) VALUES (?,?,?,?,?,?,?,?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             s["ax"], s["ay"], s["az"], s["gx"], s["gy"], s["gz"], s["shake"]),
        )
        self.conn.commit()

    def latest_sensor(self):
        row = self.conn.execute(
            "SELECT ts, ax, ay, az, gx, gy, gz, shake FROM sensor_data ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        last = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
        return {
            "ax": row[1], "ay": row[2], "az": row[3],
            "gx": row[4], "gy": row[5], "gz": row[6], "shake": row[7],
            "age": max(0, int((datetime.now() - last).total_seconds())),
        }

    def close(self):
        self.conn.close()
