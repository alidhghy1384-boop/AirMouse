import json
import math
import threading
import time
import urllib.request

import config
from database.db import GestureLog

ACC_NAMES = ("accel", "accelerometer", "lin_accel")
GYRO_NAMES = ("gyro", "gyroscope")
GRAVITY = 9.81


def _latest(data, names):
    """آخرین نمونه [x, y, z] از اولین حسگری که در پاسخ هست."""
    for name in names:
        samples = data.get(name, {}).get("data")
        if samples:
            return samples[-1][1]
    return None


def parse(data):
    """پاسخ sensors.json را به یک دیکشنری ساده تبدیل می‌کند (یا None)."""
    acc, gyro = _latest(data, ACC_NAMES), _latest(data, GYRO_NAMES)
    if not acc:
        return None
    gyro = gyro or [0.0, 0.0, 0.0]
    mag = math.sqrt(sum(v * v for v in acc[:3]))
    return {
        "ax": round(acc[0], 3), "ay": round(acc[1], 3), "az": round(acc[2], 3),
        "gx": round(gyro[0], 3), "gy": round(gyro[1], 3), "gz": round(gyro[2], 3),
        "shake": round(abs(mag - GRAVITY), 3),   # هرچه دست بیشتر بلرزد بزرگ‌تر
    }


class PhoneSensor:
    """شتاب‌سنج و ژیروسکوپ گوشی را از IP Webcam می‌خواند، با MQTT می‌فرستد و ذخیره می‌کند."""

    def __init__(self, publisher=None):
        self.pub = publisher
        self.latest = None
        self.running = False
        self.thread = None

    def start(self):
        if not config.PHONE_BASE:
            return
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)

    def _fetch(self):
        url = config.PHONE_BASE + "/sensors.json?sense=accel,gyro"
        with urllib.request.urlopen(url, timeout=1.5) as r:
            return json.loads(r.read().decode("utf-8"))

    def _loop(self):
        db = GestureLog()          # اتصال دیتابیس مخصوص همین ریسه
        last_log, warned = 0.0, False
        try:
            while self.running:
                try:
                    sample = parse(self._fetch())
                    if sample is None:
                        raise ValueError("پاسخ حسگر خالی است")
                    warned = False
                    self.latest = sample
                    if self.pub:
                        self.pub.publish("sensor", sample)
                    if time.time() - last_log >= config.SENSOR_LOG_INTERVAL:
                        db.add_sensor(sample)
                        last_log = time.time()
                except Exception as e:
                    self.latest = None
                    if not warned:
                        print("حسگر گوشی در دسترس نیست:", e)
                        warned = True
                    time.sleep(1)
                time.sleep(config.SENSOR_INTERVAL)
        finally:
            db.close()
