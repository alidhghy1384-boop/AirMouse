"""تنظیمات مرکزی AirMouse.

تمام مقادیر را می‌توان بدون ویرایش کد و با متغیرهای محیطی AIRMOUSE_* عوض کرد.
رمز عبور و توکن‌ها را در فایل commit نکنید؛ از متغیرهای محیطی استفاده کنید.
"""
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "on")


# ---------- دوربین ----------
# آدرس IP Webcam گوشی (با http، نه https). برای وب‌کم لپ‌تاپ آن را خالی بگذارید.
PHONE_BASE = os.environ.get("AIRMOUSE_PHONE_BASE", "http://192.168.1.100:8080")
CAMERA_SOURCE = PHONE_BASE + "/video" if PHONE_BASE else 0
CAMERA_TRANSPORT = os.environ.get("AIRMOUSE_CAMERA_TRANSPORT", "http").lower()
FRAME_W, FRAME_H = 640, 480
MARGIN_RATIO = 0.15          # حاشیه کادر صورتی
FRAME_TIMEOUT = 1.0          # اگر فریم تازه‌تر از این (ثانیه) نرسد، دوربین قطع است
HAND_MODEL_COMPLEXITY = int(os.environ.get("AIRMOUSE_HAND_MODEL", "1"))
HAND_MIN_DETECTION_CONFIDENCE = float(
    os.environ.get("AIRMOUSE_HAND_DETECTION_CONFIDENCE", "0.5")
)
HAND_MIN_TRACKING_CONFIDENCE = float(
    os.environ.get("AIRMOUSE_HAND_TRACKING_CONFIDENCE", "0.5")
)

# ---------- ماوس و ژست‌ها ----------
SMOOTHING = 5                # برای سازگاری با نسخه قدیمی؛ فیلتر Kalman پیش‌فرض است
CLICK_THRESHOLD = 0.25       # آستانه نیشگون شست با انگشت
PINCH_THRESHOLD = 0.35       # آستانه‌ی سازگار با نسخه‌ی قدیمی
PINCH_MIN_REACH = float(os.environ.get("AIRMOUSE_PINCH_MIN_REACH", "0.9"))
FINGER_STRAIGHT_ANGLE = float(
    os.environ.get("AIRMOUSE_FINGER_STRAIGHT_ANGLE", "145")
)
MODE_STABLE_FRAMES = 3       # یک حالت باید چند فریم پشت‌سرهم دیده شود
DOUBLE_CLICK_MS = int(os.environ.get("AIRMOUSE_DOUBLE_CLICK_MS", "350"))
SCROLL_SPEED = 1500          # بیشتر = اسکرول سریع‌تر
SCROLL_DEADZONE = 0.01       # لرزش‌های کوچک نادیده گرفته می‌شوند
SCROLL_LOG_INTERVAL = 0.3    # هر چند ثانیه یک‌بار اسکرول در دیتابیس ثبت شود
POINTER_LANDMARK = int(os.environ.get("AIRMOUSE_POINTER_LANDMARK", "8"))

# ---------- پروفایل، کالیبراسیون و یادگیری ژست ----------
PROFILE = os.environ.get("AIRMOUSE_PROFILE", "default")
CUSTOM_GESTURE_THRESHOLD = float(os.environ.get("AIRMOUSE_GESTURE_THRESHOLD", "0.25"))
CUSTOM_GESTURE_STABLE_FRAMES = int(os.environ.get("AIRMOUSE_GESTURE_STABLE_FRAMES", "3"))
CUSTOM_GESTURE_COOLDOWN = float(os.environ.get("AIRMOUSE_GESTURE_COOLDOWN", "1.0"))
CUSTOM_GESTURE_K = max(1, int(os.environ.get("AIRMOUSE_GESTURE_K", "3")))
CUSTOM_GESTURE_MAX_SAMPLES = max(1, int(os.environ.get("AIRMOUSE_GESTURE_MAX_SAMPLES", "20")))
CUSTOM_GESTURE_SAMPLES = max(1, int(os.environ.get("AIRMOUSE_GESTURE_SAMPLES", "5")))

# ---------- نشانگر نئونی و نقاشی در هوا ----------
NEON_CURSOR_ENABLED = _env_bool("AIRMOUSE_NEON_CURSOR", True)
AIR_DRAW_ENABLED = _env_bool("AIRMOUSE_AIR_DRAW", False)
AIR_DRAW_MIN_DISTANCE = float(os.environ.get("AIRMOUSE_AIR_DRAW_MIN_DISTANCE", "0.008"))

# ---------- حسگر گوشی ----------
# http: IP Webcam؛ mqtt: اپلیکیشن وب گوشی؛ none: غیرفعال
SENSOR_SOURCE = os.environ.get("AIRMOUSE_SENSOR_SOURCE", "http").lower()
SENSOR_INTERVAL = 0.2        # هر چند ثانیه یک‌بار حسگر خوانده شود
SENSOR_LOG_INTERVAL = 0.5    # هر چند ثانیه یک‌بار در دیتابیس ثبت شود

# ---------- فیلتر لرزش (Sensor Fusion) ----------
KALMAN_PROCESS_NOISE = float(os.environ.get("AIRMOUSE_KALMAN_Q", "0.08"))
KALMAN_MEASUREMENT_NOISE = float(os.environ.get("AIRMOUSE_KALMAN_R", "0.35"))
FUSION_IMU_WEIGHT = float(os.environ.get("AIRMOUSE_FUSION_IMU", "0.15"))
CAMERA_FUSION_WEIGHT = float(os.environ.get("AIRMOUSE_FUSION_CAMERA", "0.35"))
CAMERA_MOTION_WINDOW = float(os.environ.get("AIRMOUSE_CAMERA_WINDOW", "0.5"))
CAMERA_SHAKE_REFERENCE = float(os.environ.get("AIRMOUSE_CAMERA_SHAKE_REFERENCE", "1.5"))

# ---------- پنجره و کلیدهای میانبر ----------
WINDOW_NAME = "Air Mouse"
EXIT_KEY = 27                # ESC
KEY_CALIBRATION = ord("c")   # شروع/لغو کالیبراسیون
KEY_CALIBRATION_CAPTURE = 32 # Space: ثبت نقطه‌ی مرجع
KEY_NEON = ord("n")          # روشن/خاموش کردن نشانگر نئونی
KEY_AIR_DRAW = ord("d")      # روشن/خاموش کردن نقاشی در هوا
KEY_CLEAR_DRAW = ord("r")    # پاک کردن مسیرهای نقاشی
# میانبرهای سراسری روی ویندوز پیش‌فرض فعال‌اند؛ با 0 خاموش می‌شوند.
GLOBAL_SHORTCUTS_ENABLED = _env_bool(
    "AIRMOUSE_GLOBAL_SHORTCUTS", os.name == "nt"
)
GLOBAL_SHORTCUT_POLL_INTERVAL = 0.02

# ---------- MQTT (ارتباط گوشی ⇄ کامپیوتر) ----------
MQTT_BROKER = os.environ.get("AIRMOUSE_MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.environ.get("AIRMOUSE_MQTT_PORT", "1883"))
MQTT_TOPIC = "airmouse/gesture"
MQTT_SENSOR_TOPIC = "airmouse/sensor"
MQTT_CAMERA_TOPIC = os.environ.get("AIRMOUSE_MQTT_CAMERA_TOPIC", "airmouse/camera")
MQTT_CAMERA_TIMEOUT = float(os.environ.get("AIRMOUSE_MQTT_CAMERA_TIMEOUT", "2.0"))
MQTT_CMD_TOPIC = "airmouse/command"
MQTT_USERNAME = os.environ.get("AIRMOUSE_MQTT_USER", "")
MQTT_PASSWORD = os.environ.get("AIRMOUSE_MQTT_PASS", "")
MQTT_USE_TLS = _env_bool("AIRMOUSE_MQTT_TLS", False)
MQTT_QOS = int(os.environ.get("AIRMOUSE_MQTT_QOS", "0"))
MQTT_WS_PORT = int(os.environ.get("AIRMOUSE_MQTT_WS_PORT", "9001"))

# ---------- دیتابیس و داشبورد ----------
DB_PATH = Path(os.environ.get("AIRMOUSE_DB_PATH", str(DATA_DIR / "airmouse.db")))
CUSTOM_GESTURES_DIR = DATA_DIR / "custom_gestures"
DRAWINGS_DIR = DATA_DIR / "drawings"
DASHBOARD_HOST = os.environ.get("AIRMOUSE_DASHBOARD_HOST", "0.0.0.0")
DASHBOARD_PORT = int(os.environ.get("AIRMOUSE_DASHBOARD_PORT", "5000"))
DASHBOARD_REFRESH = float(os.environ.get("AIRMOUSE_DASHBOARD_REFRESH", "1.0"))
# دکمه‌های داشبورد از طریق صف SQLite به برنامه‌ی اصلی دستور می‌دهند.
# این روش به ژست دست و فوکوس پنجره‌ی OpenCV وابسته نیست.
DASHBOARD_COMMANDS_ENABLED = _env_bool("AIRMOUSE_DASHBOARD_COMMANDS", True)
# به‌صورت پیش‌فرض فقط از همین کامپیوتر اجازه‌ی ارسال فرمان داده می‌شود.
DASHBOARD_COMMANDS_ALLOW_REMOTE = _env_bool(
    "AIRMOUSE_DASHBOARD_COMMANDS_REMOTE", False
)
COMMAND_ACTIONS = (
    "copy", "paste", "cut", "undo", "redo", "save",
    "left_click", "right_click", "double_click",
    "calibration", "neon", "air_draw", "clear_draw",
)

for _directory in (DATA_DIR, CUSTOM_GESTURES_DIR, DRAWINGS_DIR):
    _directory.mkdir(parents=True, exist_ok=True)
