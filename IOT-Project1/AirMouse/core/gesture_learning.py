"""یادگیری ژست‌های دلخواه با نمونه‌های لندمارک و طبقه‌بندی k-NN.

این ماژول قصد ندارد شبکه‌ی عصبی سنگین بسازد؛ یک یادگیرنده‌ی instance-based
سبک است که برای چند ژست شخصی روی یک کامپیوتر مناسب است. مختصات هر لندمارک
نسبت به مچ و اندازه‌ی دست نرمال می‌شود تا با جابه‌جایی و بزرگ/کوچک شدن دست
کمتر تغییر کند.
"""
import math
import threading
import time

import config
from database.db import GestureLog


def _xy(point):
    if isinstance(point, dict):
        return float(point["x"]), float(point["y"])
    return float(point.x), float(point.y)


def _points(hand):
    points = hand.landmark if hasattr(hand, "landmark") else hand
    if len(points) < 21:
        raise ValueError("برای ژست سفارشی حداقل ۲۱ لندمارک لازم است")
    return points


def landmark_features(hand):
    """بردار ۴۲عددی، مستقل از جابه‌جایی و مقیاس تقریبی دست."""
    points = _points(hand)
    wrist = _xy(points[0])
    scale = math.hypot(_xy(points[9])[0] - wrist[0], _xy(points[9])[1] - wrist[1])
    if scale < 1e-6:
        scale = max(
            math.hypot(_xy(point)[0] - wrist[0], _xy(point)[1] - wrist[1])
            for point in points
        )
    scale = max(scale, 1e-6)
    features = []
    for point in points[:21]:
        x, y = _xy(point)
        features.extend((round((x - wrist[0]) / scale, 6),
                         round((y - wrist[1]) / scale, 6)))
    return features


def _distance(first, second):
    if len(first) != len(second) or not first:
        return float("inf")
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(first, second)) / len(first))


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _normalise_payload(payload, default_action="copy"):
    """فرمت جدید و فرمت قدیمی custom_gestures را یکسان می‌کند."""
    default_threshold = float(getattr(config, "CUSTOM_GESTURE_THRESHOLD", 0.25))
    if isinstance(payload, dict) and isinstance(payload.get("samples"), list):
        samples = []
        for sample in payload["samples"]:
            if isinstance(sample, list) and sample and all(_is_number(v) for v in sample):
                samples.append([float(v) for v in sample])
        try:
            threshold = float(payload.get("threshold", default_threshold))
        except (TypeError, ValueError):
            threshold = default_threshold
        return {
            "action": str(payload.get("action") or default_action),
            "samples": samples,
            "threshold": threshold,
        }

    # نسخه‌های قدیمی فقط یک لیست لندمارک ذخیره می‌کردند.
    if isinstance(payload, list) and payload:
        if all(_is_number(value) for value in payload):
            return {
                "action": default_action, "samples": [[float(v) for v in payload]],
                "threshold": default_threshold,
            }
        if all(isinstance(sample, (list, tuple)) and sample and all(_is_number(v) for v in sample)
               for sample in payload):
            # یا یک نمونه‌ی عددی تو در تو، یا فهرست نقاط [x, y].
            if all(len(sample) == 2 for sample in payload) and len(payload) == 21:
                try:
                    vector = landmark_features(payload)
                except (TypeError, ValueError, KeyError):
                    vector = None
                if vector is not None:
                    return {
                        "action": default_action, "samples": [vector],
                        "threshold": default_threshold,
                    }
            samples = [[float(v) for v in sample] for sample in payload]
            return {
                "action": default_action, "samples": samples,
                "threshold": default_threshold,
            }
        if len(payload) == 21 and all(isinstance(point, dict) for point in payload):
            try:
                vector = landmark_features(payload)
            except (TypeError, ValueError, KeyError):
                vector = None
            if vector is not None:
                return {
                    "action": default_action, "samples": [vector],
                    "threshold": default_threshold,
                }
    return {"action": default_action, "samples": [], "threshold": default_threshold}


class CustomGestureRecognizer:
    """یادگیری و تشخیص ژست‌های ثبت‌شده در دیتابیس."""

    def __init__(self, db=None, db_path=None, threshold=None, stable_frames=None,
                 cooldown=None):
        self._owns_db = db is None
        self.db = db if db is not None else GestureLog(db_path)
        self.threshold = float(
            threshold if threshold is not None
            else getattr(config, "CUSTOM_GESTURE_THRESHOLD", 0.25)
        )
        self.stable_frames = max(
            1, int(stable_frames if stable_frames is not None
                   else getattr(config, "CUSTOM_GESTURE_STABLE_FRAMES", 3))
        )
        self.cooldown = max(
            0.0, float(cooldown if cooldown is not None
                       else getattr(config, "CUSTOM_GESTURE_COOLDOWN", 1.0))
        )
        self.k = max(1, int(getattr(config, "CUSTOM_GESTURE_K", 3)))
        self._lock = threading.RLock()
        self.payloads = {}
        self._candidate = None
        self._candidate_n = 0
        self._active = None
        self._cooldown_until = 0.0
        self.reload()

    @property
    def has_gestures(self):
        return any(payload["samples"] for payload in self.payloads.values())

    @property
    def active(self):
        """آیا همان ژست همچنان نگه داشته شده است (برای جلوگیری از کلیک‌های اضافی)."""
        return self._active is not None

    def reload(self):
        with self._lock:
            self.payloads = {}
            for name in self.db.list_custom_gestures():
                record = self.db.get_custom_gesture(name)
                payload = _normalise_payload(record["landmarks"])
                if payload["samples"]:
                    self.payloads[name] = payload
            self.reset()

    def train(self, name, action, hand, threshold=None):
        """یک نمونه از ژست فعلی را به نام و میانبر مشخص اضافه می‌کند."""
        name = str(name).strip()
        action = str(action).strip()
        if not name or not action:
            raise ValueError("نام ژست و میانبر نمی‌تواند خالی باشد")
        vector = landmark_features(hand)
        with self._lock:
            payload = self.payloads.get(name) or {
                "action": action, "samples": [],
                "threshold": self.threshold if threshold is None else float(threshold),
            }
            payload["action"] = action
            if threshold is not None:
                payload["threshold"] = float(threshold)
            payload.setdefault("samples", []).append(vector)
            max_samples = max(1, int(getattr(config, "CUSTOM_GESTURE_MAX_SAMPLES", 20)))
            payload["samples"] = payload["samples"][-max_samples:]
            self.db.save_custom_gesture(name, payload)
            self.payloads[name] = payload
            self.reset()
            return self.db.get_custom_gesture(name)

    add_sample = train

    def remove(self, name):
        with self._lock:
            result = self.db.delete_custom_gesture(name)
            self.payloads.pop(name, None)
            self.reset()
            return result

    def _match(self, hand):
        vector = landmark_features(hand)
        scores = []
        for name, payload in self.payloads.items():
            samples = payload["samples"]
            if not samples:
                continue
            distances = sorted(_distance(vector, sample) for sample in samples)
            nearest = distances[:min(self.k, len(distances))]
            score = sum(nearest) / len(nearest)
            scores.append((score, name, payload))
        if not scores:
            return None
        score, name, payload = min(scores, key=lambda item: item[0])
        threshold = float(payload.get("threshold", self.threshold))
        if score > threshold:
            return None
        return {
            "name": name, "action": payload["action"],
            "score": round(score, 6), "threshold": threshold,
        }

    def recognize(self, hand):
        """تشخیص بدون stateful؛ برای تست و ابزارهای مدیریت."""
        with self._lock:
            return self._match(hand)

    def update(self, hand):
        """تشخیص پایدار و تک‌بار برای جلوگیری از اجرای مکرر میانبر."""
        with self._lock:
            match = self._match(hand)
            if match is None:
                self._candidate = None
                self._candidate_n = 0
                self._active = None
                return None
            name = match["name"]
            if self._active == name:
                return None
            if self._candidate != name:
                self._candidate = name
                self._candidate_n = 0
            self._candidate_n += 1
            now = time.monotonic()
            if self._candidate_n >= self.stable_frames and now >= self._cooldown_until:
                self._active = name
                self._cooldown_until = now + self.cooldown
                self._candidate_n = 0
                return match
            return None

    def reset(self):
        self._candidate = None
        self._candidate_n = 0
        self._active = None
        self._cooldown_until = 0.0

    def close(self):
        if self._owns_db:
            self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
