# AirMouse — ماوس هوشمند با ژست دست (IoT)

AirMouse نشانگر ماوس را با حرکت دست جلوی دوربین کنترل می‌کند. تشخیص دست با **MediaPipe + OpenCV** انجام می‌شود، رویدادها با **MQTT** منتشر و در **SQLite** ذخیره می‌شوند و داشبورد **Flask** وضعیت حسگر، تاریخچه و نمودار زنده را نشان می‌دهد.

## قابلیت‌های فعلی

| بخش | وضعیت |
|---|---|
| حرکت نشانگر، کلیک چپ/راست، دابل‌کلیک، درگ | ✅ پیاده‌سازی و تست شبیه‌سازی |
| اسکرول عمودی و افقی | ✅ پیاده‌سازی و تست شبیه‌سازی |
| دوربین گوشی با IP Webcam، وب‌کم یا MQTT | ✅ پیاده‌سازی؛ تست سخت‌افزار لازم است |
| شتاب‌سنج/ژیروسکوپ گوشی از HTTP یا MQTT | ✅ پیاده‌سازی؛ تست گوشی لازم است |
| انتشار رویداد و وضعیت با MQTT، احراز هویت و TLS | ✅ پیاده‌سازی؛ تست بروکر لازم است |
| SQLite با WAL و دسترسی هم‌زمان داشبورد | ✅ تست موقت دیتابیس |
| داشبورد فارسی، تاریخچه ژست‌ها و نمودار زنده حسگر | ✅ تست مسیرهای API |
| پروفایل کاربر و کالیبراسیون چندنقطه‌ای | ✅ متصل به حلقه‌ی اصلی |
| یادگیری ژست دلخواه با k-NN و میانبر کپی/پیست و ... | ✅ پیاده‌سازی و تست واحد |
| نشانگر نئونی و نقاشی در هوا با ذخیره در SQLite | ✅ پیاده‌سازی و تست واحد |
| فیلتر لرزش با ترکیب حرکت دوربین و IMU | ✅ پیاده‌سازی و تست واحد |

> تست‌های انجام‌شده در محیط توسعه عمدتاً شبیه‌سازی بوده‌اند. برای تأیید نهایی، دوربین، ماوس و بروکر MQTT روی کامپیوتر کاربر باید آزمایش شوند.

## نصب

۱. Python 3.11 (۶۴ بیتی) را نصب کنید و گزینه‌ی Add Python to PATH را فعال کنید.
۲. وارد پوشه‌ی پروژه شوید:

```bash
cd IOT-Project1/AirMouse
python -m pip install -r requirements.txt
```

برای اجرای تست‌های خودکار:

```bash
python -m pip install -r requirements-dev.txt
```

> در لینوکس بدون دسکتاپ می‌توانید به‌جای `opencv-contrib-python` از `opencv-python-headless` استفاده کنید؛ روی ویندوز نسخه‌ی معمولی مناسب است.

## تنظیم دوربین و حسگر

پیش‌فرض، آدرس IP Webcam در `config.py` است. می‌توانید بدون ویرایش کد از متغیر محیطی استفاده کنید:

```bash
# Linux/macOS
export AIRMOUSE_PHONE_BASE="http://192.168.1.100:8080"
export AIRMOUSE_SENSOR_SOURCE="http"

# Windows PowerShell
$env:AIRMOUSE_PHONE_BASE="http://192.168.1.100:8080"
$env:AIRMOUSE_SENSOR_SOURCE="http"
```

برای وب‌کم لپ‌تاپ و خاموش کردن حسگر گوشی:

```bash
export AIRMOUSE_PHONE_BASE=""
export AIRMOUSE_SENSOR_SOURCE="none"
```

منبع حسگر می‌تواند `http` (IP Webcam)، `mqtt` یا `none` باشد. تنظیمات MQTT با `AIRMOUSE_MQTT_BROKER`، `AIRMOUSE_MQTT_PORT`، `AIRMOUSE_MQTT_USER`، `AIRMOUSE_MQTT_PASS` و `AIRMOUSE_MQTT_TLS` انجام می‌شود. رمز عبور را در فایل commit نکنید.

### دریافت تصویر دوربین از MQTT

برای استفاده از گره‌ی تصویر MQTT، ناشر گوشی باید JPEG/PNG خام یا base64 را در topic زیر منتشر کند:

```bash
export AIRMOUSE_CAMERA_TRANSPORT="mqtt"
export AIRMOUSE_MQTT_CAMERA_TOPIC="airmouse/camera"
python main.py
```

JSON نیز با کلید `data`، `image` یا `frame` پذیرفته می‌شود. حالت پیش‌فرض `http` برای IP Webcam بدون تغییر باقی مانده است.

## اجرا

```bash
python main.py              # ماوس هوایی؛ خروج با ESC
python dashboard/app.py     # داشبورد: http://127.0.0.1:5000
```

داشبورد داده را از SQLite می‌خواند و هر ثانیه (قابل تنظیم با `AIRMOUSE_DASHBOARD_REFRESH`) بروز می‌شود. endpointهای `/api/gestures`، `/api/sensors`، `/api/profiles`، `/api/custom-gestures` و `/api/drawings` هم در دسترس‌اند.

## کلیدهای میانبر در پنجره‌ی دوربین

| کلید | کار |
|---|---|
| `ESC` | خروج و آزادسازی منابع |
| `C` | شروع یا لغو جلسه‌ی کالیبراسیون |
| `Space` | ثبت نقطه‌ی مرجع فعلی در کالیبراسیون |
| `N` | روشن/خاموش کردن نشانگر نئونی |
| `D` | روشن/خاموش کردن نقاشی در هوا |
| `R` | پاک کردن canvas نقاشی (حذف از SQLite انجام نمی‌شود) |

### کالیبراسیون و پروفایل

پروفایل فعال با `AIRMOUSE_PROFILE` انتخاب می‌شود (پیش‌فرض `default`). با `C` جلسه را شروع کنید، دست را به هدف‌های روی تصویر ببرید و با `Space` هر نقطه را ثبت کنید. پس از آخرین نقطه، تبدیل خطی محورها محاسبه و در پروفایل ذخیره می‌شود.

```bash
python manage.py profiles list
python manage.py profiles show default
python manage.py profiles set alice smoothing true
AIRMOUSE_PROFILE=alice python main.py
```

## یادگیری ژست دلخواه و میانبر

این بخش از یک یادگیرنده‌ی سبک **k-NN** روی بردارهای نرمال‌شده‌ی لندمارک استفاده می‌کند؛ مختصات نسبت به مچ و اندازه‌ی دست نرمال می‌شوند. چند نمونه از یک ژست ثبت کنید و میانبر مورد نظر را مشخص کنید:

```bash
# دوربین و حسگر طبق config باید در دسترس باشند
python manage.py gestures record my_copy copy --samples 5
python manage.py gestures record my_paste paste --samples 5
python manage.py gestures list
```

در ابزار ثبت، `Space` شروع می‌کند، `Space` دوم ثبت را زودتر تمام می‌کند و `ESC` لغو می‌کند. میانبرهای پشتیبانی‌شده: `copy`، `paste`، `cut`، `undo`، `redo` و `save`. بعد از ثبت، `main.py` را restart کنید تا ژست جدید بارگذاری شود.

## نقاشی و نشانگر

- `N`: نشانگر نئونی با هاله و رد نورانی.
- `D`: فعال/غیرفعال کردن نقاشی در هوا؛ مسیر دست روی تصویر رسم و در پایان حرکت در جدول `drawings` ذخیره می‌شود.
- `R`: پاک کردن canvas؛ برای مشاهده‌ی نقاشی‌های ذخیره‌شده از `python manage.py drawings` استفاده کنید.

## تست‌ها

```bash
python -m pytest -q tests
```

گزارش کامل نتیجه و محدودیت‌ها در `TEST_REPORT.md` آمده است.

تست‌های دستی سخت‌افزاری هم در `tests/` هستند:

```bash
python tests/sensor_probe.py   # IP Webcam روشن باشد
python tests/db_demo.py
python tests/mqtt_listen.py    # بروکر روشن باشد
python tests/mqtt_send.py      # بروکر روشن باشد
```

## ساختار

```text
main.py                 حلقه‌ی یکپارچه‌ی دوربین، ماوس، پروفایل و ویژگی‌ها
config.py               تنظیمات محیطی
core/                   ژست‌ها، کالیبراسیون، پروفایل، یادگیری و کنترل ماوس
features/               نشانگر نئونی و نقاشی در هوا
iot/                    MQTT، حسگر گوشی و Sensor Fusion
database/               SQLite و schema
dashboard/              داشبورد Flask و template
manage.py               مدیریت پروفایل، آموزش ژست و مشاهده‌ی نقاشی
tests/                  تست‌های خودکار و دستی
```

## فناوری‌ها

Python · OpenCV · MediaPipe · PyAutoGUI · MQTT (paho-mqtt) · SQLite · Flask · k-NN
