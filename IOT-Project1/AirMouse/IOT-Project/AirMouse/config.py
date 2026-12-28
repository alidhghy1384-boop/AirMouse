# ---------- دوربین ----------
# آدرس IP Webcam گوشی (با http، نه https). فقط همین یک خط را با آدرس گوشی خودت عوض کن.
# برای وب‌کم لپ‌تاپ: PHONE_BASE = "" و CAMERA_SOURCE = 0 (حسگر گوشی خاموش میشه)
PHONE_BASE = "http://192.168.1.100:8080"
CAMERA_SOURCE = PHONE_BASE + "/video" if PHONE_BASE else 0
FRAME_W, FRAME_H = 640, 480
MARGIN_RATIO = 0.15          # حاشیه کادر صورتی
FRAME_TIMEOUT = 1.0          # اگر فریم تازه‌تر از این (ثانیه) نرسید، دوربین قطع حساب میشه

# ---------- ماوس ----------
SMOOTHING = 5                # بیشتر = نرم‌تر ولی کندتر
CLICK_THRESHOLD = 0.25       # آستانه کلیک
MODE_STABLE_FRAMES = 3       # یک حالت باید چند فریم پشت‌سرهم دیده بشه تا فعال بشه
SCROLL_SPEED = 1500          # بیشتر = اسکرول سریع‌تر
SCROLL_DEADZONE = 0.01       # لرزش‌های کوچک را نادیده بگیر
SCROLL_LOG_INTERVAL = 0.3    # هر چند ثانیه یک‌بار اسکرول در دیتابیس ثبت بشه

# ---------- حسگر گوشی ----------
SENSOR_INTERVAL = 0.2        # هر چند ثانیه یک‌بار حسگر خوانده بشه
SENSOR_LOG_INTERVAL = 0.5    # هر چند ثانیه یک‌بار در دیتابیس ثبت بشه

# ---------- پنجره ----------
WINDOW_NAME = "Air Mouse"
EXIT_KEY = 27                # ESC

# ---------- MQTT ----------
MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 1883
MQTT_TOPIC = "airmouse/gesture"
