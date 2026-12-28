"""دریافت داده‌های حرکتی گوشی از IP Webcam یا MQTT.

منابع پشتیبانی‌شده:
- http: خواندن /sensors.json از IP Webcam
- mqtt: دریافت نمونه‌های IMU از اپلیکیشن گوشی

هر دو منبع می‌توانند SensorFusion و دیتابیس را تغذیه کنند.
"""
import json
import logging
import math
import threading
import time
import urllib.request

import config
from database.db import GestureLog
from iot.mqtt_client import MqttClient

logger = logging.getLogger("airmouse.phone")

ACC_NAMES = ("accel", "accelerometer", "lin_accel")
GYRO_NAMES = ("gyro", "gyroscope")
GRAVITY = 9.81


def _latest(data, names):
    """آخرین بردار [x, y, z] از اولین حسگری که در پاسخ وجود دارد."""
    for name in names:
        sensor = data.get(name)
        if not isinstance(sensor, dict):
            continue
        samples = sensor.get("data")
        if not samples:
            continue
        sample = samples[-1]
        # IP Webcam معمولا [timestamp, [x, y, z]] برمی‌گرداند.
        if isinstance(sample, dict):
            sample = sample.get("value", sample.get("data"))
        if isinstance(sample, (list, tuple)) and len(sample) >= 2:
            if isinstance(sample[1], (list, tuple)):
                sample = sample[1]
        if isinstance(sample, (list, tuple)) and len(sample) >= 3:
            try:
                return [float(value) for value in sample[:3]]
            except (TypeError, ValueError):
                continue
    return None


def _sample(ax, ay, az, gx=0.0, gy=0.0, gz=0.0, shake=None):
    values = [float(value) for value in (ax, ay, az, gx, gy, gz)]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("مقادیر حسگر باید finite باشند")
    if shake is None:
        shake = abs(math.sqrt(sum(value * value for value in values[:3])) - GRAVITY)
    return {
        "ax": round(values[0], 3), "ay": round(values[1], 3),
        "az": round(values[2], 3), "gx": round(values[3], 3),
        "gy": round(values[4], 3), "gz": round(values[5], 3),
        "shake": round(float(shake), 3),
    }


def parse(data):
    """پاسخ sensors.json را به یک نمونه ساده تبدیل می‌کند (یا None)."""
    if not isinstance(data, dict):
        return None
    try:
        acc = _latest(data, ACC_NAMES)
        if acc is None:
            return None
        gyro = _latest(data, GYRO_NAMES) or [0.0, 0.0, 0.0]
        return _sample(*acc, *gyro)
    except (TypeError, ValueError):
        return None


def parse_mqtt(payload):
    """پیام MQTT را از قالب مستقیم یا {type: sensor, value: {...}} می‌خواند."""
    if not isinstance(payload, dict):
        return None
    data = payload
    if isinstance(payload.get("value"), dict):
        data = payload["value"]
    elif isinstance(payload.get("sensor"), dict):
        data = payload["sensor"]
    try:
        if not all(key in data for key in ("ax", "ay", "az")):
            return None
        return _sample(
            data["ax"], data["ay"], data["az"],
            data.get("gx", 0.0), data.get("gy", 0.0), data.get("gz", 0.0),
            data.get("shake"),
        )
    except (TypeError, ValueError):
        return None


class PhoneSensor:
    """خواندن حسگر گوشی از IP Webcam در یک ریسه داemon."""

    def __init__(self, publisher=None, fusion=None, db_path=None):
        self.pub = publisher
        self.fusion = fusion
        self.db_path = db_path
        self.latest = None
        self.running = False
        self.thread = None

    def start(self):
        if not config.PHONE_BASE or self.running:
            return False
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return True

    def stop(self):
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)
        self.thread = None

    def _fetch(self):
        url = config.PHONE_BASE + "/sensors.json?sense=accel,gyro"
        with urllib.request.urlopen(url, timeout=1.5) as response:
            return json.loads(response.read().decode("utf-8"))

    def _publish(self, sample):
        if self.pub is None:
            return
        if hasattr(self.pub, "publish_event"):
            self.pub.publish_event("sensor", sample)
        else:
            self.pub.publish("sensor", sample)

    def _loop(self):
        db = None
        last_log = 0.0
        warned = False
        try:
            db = GestureLog(self.db_path)
            while self.running:
                try:
                    sample = parse(self._fetch())
                    if sample is None:
                        raise ValueError("پاسخ حسگر خالی یا نامعتبر است")
                except Exception as exc:
                    self.latest = None
                    if not warned:
                        logger.warning("حسگر گوشی در دسترس نیست: %s", exc)
                        warned = True
                    time.sleep(1)
                    continue

                warned = False
                self.latest = sample
                if self.fusion is not None:
                    self.fusion.push_imu(
                        sample["ax"], sample["ay"], sample["az"],
                        sample["gx"], sample["gy"], sample["gz"],
                    )
                try:
                    self._publish(sample)
                except Exception as exc:
                    logger.debug("ارسال حسگر MQTT ناموفق: %s", exc)
                now = time.monotonic()
                if now - last_log >= config.SENSOR_LOG_INTERVAL:
                    try:
                        db.add_sensor(sample)
                    except Exception as exc:
                        logger.warning("ثبت حسگر در دیتابیس ناموفق: %s", exc)
                    last_log = now
                time.sleep(config.SENSOR_INTERVAL)
        except Exception as exc:
            logger.error("ریسه حسگر گوشی متوقف شد: %s", exc)
        finally:
            self.running = False
            if db is not None:
                db.close()


class PhoneSensorMqtt:
    """دریافت IMU از MQTT با یک اتصال دیتابیس پایدار."""

    def __init__(self, fusion=None, client=None, db_path=None):
        self.fusion = fusion
        self.last = None
        self.db = GestureLog(db_path)
        self._owns_client = client is None
        self.client = client or MqttClient(client_id="airmouse-pc-imu")
        self.client.subscribe(config.MQTT_SENSOR_TOPIC, self._on_message)
        # برخی اپلیکیشن‌ها sensor را روی topic رویدادهای عمومی منتشر می‌کنند.
        if config.MQTT_TOPIC != config.MQTT_SENSOR_TOPIC:
            self.client.subscribe(config.MQTT_TOPIC, self._on_message)

    def _on_message(self, payload, topic):
        sample = parse_mqtt(payload)
        if sample is None:
            return
        self.last = sample
        try:
            self.db.add_sensor(sample)
        except Exception as exc:
            logger.warning("ثبت حسگر MQTT ناموفق: %s", exc)
        if self.fusion is not None:
            self.fusion.push_imu(
                sample["ax"], sample["ay"], sample["az"],
                sample["gx"], sample["gy"], sample["gz"],
            )

    def has_data(self):
        return self.last is not None

    def close(self):
        try:
            if self._owns_client:
                self.client.close()
        finally:
            self.db.close()

    # سازگاری با کدی که stop() را برای هر دو منبع فراخوانی می‌کند.
    stop = close
