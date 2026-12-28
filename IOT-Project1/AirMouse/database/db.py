"""لایه دسترسی به SQLite با سازگاری با نسخه آپلودی.

هر شیء GestureLog یک اتصال اختصاصی دارد. قفل داخلی برای استفاده از یک
اتصال در ریسه‌های مختلف و WAL برای خواندن همزمان داشبورد استفاده شده است.
"""
import json
import math
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

import config
from database.models import (
    CUSTOM_GESTURES_TABLE,
    DRAWINGS_TABLE,
    EVENTS_LOG_TABLE,
    GESTURES_TABLE,
    PROFILES_TABLE,
    SCHEMA,
    SENSOR_READINGS_VIEW,
    SENSOR_TABLE,
)

DB_PATH = Path(config.DB_PATH)
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _now():
    return datetime.now().strftime(TIME_FORMAT)


def _json_default(value):
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "tolist"):
        return value.tolist()
    raise TypeError(f"نوع {type(value).__name__} قابل تبدیل به JSON نیست")


def _json_dump(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=_json_default)


def _json_load(value, fallback):
    if value is None:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _age(timestamp):
    if not timestamp:
        return None
    try:
        last = datetime.strptime(timestamp, TIME_FORMAT)
    except (TypeError, ValueError):
        try:
            last = datetime.fromisoformat(timestamp)
        except (TypeError, ValueError):
            return None
    return max(0, int((datetime.now() - last).total_seconds()))


class GestureLog:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else Path(config.DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(
            str(self.path), timeout=5, check_same_thread=False
        )
        self._lock = threading.RLock()
        self._closed = False
        with self._lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA busy_timeout=5000")
            for statement in SCHEMA:
                self.conn.execute(statement)
            # اگر در دیتابیس قدیمی جدول sensor_readings وجود داشته باشد، ویو نمی‌سازیم.
            existing = self.conn.execute(
                "SELECT type FROM sqlite_master WHERE name='sensor_readings'"
            ).fetchone()
            if existing is None:
                self.conn.execute(SENSOR_READINGS_VIEW)
            self.conn.commit()

    # ---------------------------------------------------------------- رویدادها
    def add(self, kind, value):
        with self._lock:
            cursor = self.conn.execute(
                "INSERT INTO gestures (ts, kind, value) VALUES (?, ?, ?)",
                (_now(), str(kind), _json_dump(value)),
            )
            self.conn.commit()
            return cursor.lastrowid

    def recent(self, limit=10):
        limit = max(0, int(limit))
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, ts, kind, value FROM gestures ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {"id": row[0], "ts": row[1], "kind": row[2], "value": row[3]}
            for row in rows
        ]

    def latest_mode(self):
        with self._lock:
            row = self.conn.execute(
                "SELECT value FROM gestures WHERE kind='mode' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return row[0] if row else "IDLE"

    def counts(self):
        """شمارنده‌های استفاده‌شده در داشبورد."""
        result = {
            "left_click": 0,
            "right_click": 0,
            "double_click": 0,
            "drag_start": 0,
            "drag_end": 0,
            "scroll": 0,
            "scroll_x": 0,
        }
        with self._lock:
            rows = self.conn.execute(
                "SELECT kind, value, COUNT(*) FROM gestures "
                "WHERE kind IN ('event', 'scroll', 'scroll_x') "
                "GROUP BY kind, value"
            ).fetchall()
        for kind, value, count in rows:
            if kind in ("scroll", "scroll_x"):
                result[kind] += count
            elif value in result:
                result[value] += count
        return result

    def age_seconds(self):
        with self._lock:
            row = self.conn.execute(
                "SELECT ts FROM gestures ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return _age(row[0]) if row else None

    def log_event(self, event, details=None):
        with self._lock:
            cursor = self.conn.execute(
                "INSERT INTO events_log (ts, event, details) VALUES (?, ?, ?)",
                (_now(), str(event), _json_dump(details) if details is not None else None),
            )
            self.conn.commit()
            return cursor.lastrowid

    def recent_events(self, limit=20):
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, ts, event, details FROM events_log "
                "ORDER BY id DESC LIMIT ?",
                (max(0, int(limit)),),
            ).fetchall()
        return [
            {
                "id": row[0], "ts": row[1], "event": row[2],
                "details": _json_load(row[3], row[3]),
            }
            for row in rows
        ]

    # ---------------------------------------------------------------- حسگر
    def add_sensor(self, sample):
        required = ("ax", "ay", "az")
        try:
            values = [float(sample[key]) for key in required]
            gyro = [float(sample.get(key, 0.0)) for key in ("gx", "gy", "gz")]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("نمونه حسگر باید ax، ay و az عددی داشته باشد") from exc
        if not all(math.isfinite(value) for value in values + gyro):
            raise ValueError("مقادیر حسگر باید finite باشند")
        if sample.get("shake") is None:
            magnitude = math.sqrt(sum(value * value for value in values))
            shake = abs(magnitude - 9.81)
        else:
            shake = float(sample["shake"])
        with self._lock:
            cursor = self.conn.execute(
                "INSERT INTO sensor_data "
                "(ts, ax, ay, az, gx, gy, gz, shake) VALUES (?,?,?,?,?,?,?,?)",
                (
                    sample.get("ts") or _now(), *values, *gyro, shake,
                ),
            )
            self.conn.commit()
            return cursor.lastrowid

    @staticmethod
    def _sensor_dict(row):
        if row is None:
            return None
        return {
            "id": row[0], "ts": row[1],
            "ax": row[2], "ay": row[3], "az": row[4],
            "gx": row[5], "gy": row[6], "gz": row[7],
            "shake": row[8], "age": _age(row[1]),
        }

    def latest_sensor(self):
        with self._lock:
            row = self.conn.execute(
                "SELECT id, ts, ax, ay, az, gx, gy, gz, shake "
                "FROM sensor_data ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._sensor_dict(row)

    def sensor_readings(self, limit=10):
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, ts, ax, ay, az, gx, gy, gz, shake "
                "FROM sensor_data ORDER BY id DESC LIMIT ?",
                (max(0, int(limit)),),
            ).fetchall()
        return [self._sensor_dict(row) for row in rows]

    def sensor_history(self, limit=100):
        """آخرین نمونه‌ها به ترتیب زمانی برای نمودار زنده."""
        return list(reversed(self.sensor_readings(limit)))

    # ---------------------------------------------------------------- پروفایل
    def save_profile(self, name, settings):
        name = str(name).strip()
        if not name:
            raise ValueError("نام پروفایل خالی است")
        timestamp = _now()
        payload = _json_dump(settings)
        with self._lock:
            self.conn.execute(
                "INSERT INTO profiles (name, settings, created_at, updated_at) "
                "VALUES (?,?,?,?) ON CONFLICT(name) DO UPDATE SET "
                "settings=excluded.settings, updated_at=excluded.updated_at",
                (name, payload, timestamp, timestamp),
            )
            self.conn.commit()
        return self.get_profile(name)

    def get_profile(self, name):
        with self._lock:
            row = self.conn.execute(
                "SELECT name, settings, created_at, updated_at FROM profiles WHERE name=?",
                (str(name),),
            ).fetchone()
        if row is None:
            return None
        return {
            "name": row[0], "settings": _json_load(row[1], {}),
            "created_at": row[2], "updated_at": row[3],
        }

    def list_profiles(self):
        with self._lock:
            rows = self.conn.execute(
                "SELECT name FROM profiles ORDER BY name"
            ).fetchall()
        return [row[0] for row in rows]

    def delete_profile(self, name):
        with self._lock:
            cursor = self.conn.execute("DELETE FROM profiles WHERE name=?", (str(name),))
            self.conn.commit()
            return cursor.rowcount > 0

    # ------------------------------------------------------- ژست‌های سفارشی
    def save_custom_gesture(self, name, landmarks):
        name = str(name).strip()
        if not name:
            raise ValueError("نام ژست خالی است")
        with self._lock:
            self.conn.execute(
                "INSERT INTO custom_gestures (name, landmarks, created_at) "
                "VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET "
                "landmarks=excluded.landmarks",
                (name, _json_dump(landmarks), _now()),
            )
            self.conn.commit()
        return self.get_custom_gesture(name)

    def get_custom_gesture(self, name):
        with self._lock:
            row = self.conn.execute(
                "SELECT name, landmarks, created_at FROM custom_gestures WHERE name=?",
                (str(name),),
            ).fetchone()
        if row is None:
            return None
        return {
            "name": row[0], "landmarks": _json_load(row[1], []),
            "created_at": row[2],
        }

    def list_custom_gestures(self):
        with self._lock:
            rows = self.conn.execute(
                "SELECT name FROM custom_gestures ORDER BY name"
            ).fetchall()
        return [row[0] for row in rows]

    def delete_custom_gesture(self, name):
        with self._lock:
            cursor = self.conn.execute(
                "DELETE FROM custom_gestures WHERE name=?", (str(name),)
            )
            self.conn.commit()
            return cursor.rowcount > 0

    def custom_gesture_records(self):
        return [self.get_custom_gesture(name) for name in self.list_custom_gestures()]

    # ------------------------------------------------------- فرمان‌های داشبورد
    @staticmethod
    def _command_dict(row):
        if row is None:
            return None
        return {
            "id": row[0],
            "action": row[1],
            "status": row[2],
            "created_at": row[3],
            "processed_at": row[4],
            "result": _json_load(row[5], row[5]),
        }

    def enqueue_command(self, action):
        action = str(action).strip().lower()
        if not action:
            raise ValueError("نام فرمان خالی است")
        with self._lock:
            cursor = self.conn.execute(
                "INSERT INTO commands (action, status, created_at) VALUES (?, 'pending', ?)",
                (action, _now()),
            )
            self.conn.commit()
            command_id = cursor.lastrowid
        return self.get_command(command_id)

    def get_command(self, command_id):
        with self._lock:
            row = self.conn.execute(
                "SELECT id, action, status, created_at, processed_at, result "
                "FROM commands WHERE id=?",
                (int(command_id),),
            ).fetchone()
        return self._command_dict(row)

    def recent_commands(self, limit=10):
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, action, status, created_at, processed_at, result "
                "FROM commands ORDER BY id DESC LIMIT ?",
                (max(0, int(limit)),),
            ).fetchall()
        return [self._command_dict(row) for row in rows]

    def claim_command(self):
        """اولین فرمان pending را اتمیک به processing تغییر می‌دهد."""
        with self._lock:
            # BEGIN IMMEDIATE جلوی دو برنامه‌ی اصلی را برای claim هم‌زمان می‌گیرد.
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                row = self.conn.execute(
                    "SELECT id, action, status, created_at, processed_at, result "
                    "FROM commands WHERE status='pending' ORDER BY id LIMIT 1"
                ).fetchone()
                if row is None:
                    self.conn.commit()
                    return None
                command_id = row[0]
                cursor = self.conn.execute(
                    "UPDATE commands SET status='processing', processed_at=? "
                    "WHERE id=? AND status='pending'",
                    (_now(), command_id),
                )
                if cursor.rowcount != 1:
                    self.conn.rollback()
                    return None
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
        return self.get_command(command_id)

    def complete_command(self, command_id, result=None, error=None):
        status = "failed" if error else "done"
        payload = {"error": str(error)} if error else {"result": result}
        with self._lock:
            cursor = self.conn.execute(
                "UPDATE commands SET status=?, processed_at=?, result=? "
                "WHERE id=? AND status='processing'",
                (status, _now(), _json_dump(payload), int(command_id)),
            )
            self.conn.commit()
            return cursor.rowcount > 0

    def recover_commands(self):
        """بعد از restart، فرمان‌های نیمه‌اجرا را دوباره قابل اجرا می‌کند."""
        with self._lock:
            cursor = self.conn.execute(
                "UPDATE commands SET status='pending', processed_at=NULL, result=NULL "
                "WHERE status='processing'"
            )
            self.conn.commit()
            return cursor.rowcount

    # ---------------------------------------------------------------- نقاشی
    def add_drawing(self, points, profile="default"):
        with self._lock:
            cursor = self.conn.execute(
                "INSERT INTO drawings (ts, profile, points) VALUES (?,?,?)",
                (_now(), str(profile), _json_dump(points)),
            )
            self.conn.commit()
            return cursor.lastrowid

    def recent_drawings(self, limit=10, profile=None):
        query = "SELECT id, ts, profile, points FROM drawings"
        params = []
        if profile is not None:
            query += " WHERE profile=?"
            params.append(str(profile))
        query += " ORDER BY id DESC LIMIT ?"
        params.append(max(0, int(limit)))
        with self._lock:
            rows = self.conn.execute(query, params).fetchall()
        return [
            {
                "id": row[0], "ts": row[1], "profile": row[2],
                "points": _json_load(row[3], []),
            }
            for row in rows
        ]

    def close(self):
        with self._lock:
            if self._closed:
                return
            self.conn.close()
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
