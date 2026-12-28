"""تعریف جداول SQLite پروژه AirMouse."""

GESTURES_TABLE = """
CREATE TABLE IF NOT EXISTS gestures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    value TEXT NOT NULL
)
"""

# نام sensor_data با نسخه آپلودی جدید سازگار است.
SENSOR_TABLE = """
CREATE TABLE IF NOT EXISTS sensor_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    ax REAL, ay REAL, az REAL,
    gx REAL, gy REAL, gz REAL,
    shake REAL
)
"""

# ویو سازگاری برای نسخه‌ای که نام sensor_readings را استفاده می‌کند.
SENSOR_READINGS_VIEW = """
CREATE VIEW IF NOT EXISTS sensor_readings AS
SELECT id, ts, ax, ay, az, gx, gy, gz, shake FROM sensor_data
"""

PROFILES_TABLE = """
CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    settings TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""

CUSTOM_GESTURES_TABLE = """
CREATE TABLE IF NOT EXISTS custom_gestures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    landmarks TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""

DRAWINGS_TABLE = """
CREATE TABLE IF NOT EXISTS drawings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    profile TEXT NOT NULL,
    points TEXT NOT NULL
)
"""

EVENTS_LOG_TABLE = """
CREATE TABLE IF NOT EXISTS events_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    event TEXT NOT NULL,
    details TEXT
)
"""

# صف فرمان‌های داشبورد. برنامه‌ی اصلی و Flask از دو اتصال SQLite استفاده
# می‌کنند؛ claim_command اتمیک، دستور را فقط یک‌بار اجرا می‌کند.
COMMANDS_TABLE = """
CREATE TABLE IF NOT EXISTS commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    processed_at TEXT,
    result TEXT
)
"""

SCHEMA = (
    GESTURES_TABLE,
    SENSOR_TABLE,
    PROFILES_TABLE,
    CUSTOM_GESTURES_TABLE,
    DRAWINGS_TABLE,
    EVENTS_LOG_TABLE,
    COMMANDS_TABLE,
)
