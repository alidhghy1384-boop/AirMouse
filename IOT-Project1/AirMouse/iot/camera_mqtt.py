"""دریافت فریم دوربین از MQTT (JPEG خام یا base64 در JSON)."""
import base64
import binascii
import json
import logging
import threading
import time

import cv2
import numpy as np

import config
from iot.mqtt_client import MqttClient

logger = logging.getLogger("airmouse.camera_mqtt")


class MqttCamera:
    """منبع فریم سازگار با Camera، با subscription باینری MQTT.

    payload می‌تواند JPEG/PNG خام، رشته‌ی base64، یا JSON با کلید data/image/frame
    باشد. اگر client مشترک داده شود، owner آن باقی می‌ماند و release آن را نمی‌بندد.
    """

    def __init__(self, client=None, topic=None, timeout=None):
        self._owns_client = client is None
        self.client = client if client is not None else MqttClient(client_id="airmouse-camera")
        self.topic = topic or config.MQTT_CAMERA_TOPIC
        self.timeout = float(timeout or getattr(config, "MQTT_CAMERA_TIMEOUT", 2.0))
        self.frame = None
        self.stamp = 0.0
        self.lock = threading.Lock()
        self._closed = False
        self.client.subscribe_binary(self.topic, self._on_message)

    @staticmethod
    def _decode(payload):
        data = payload
        if not isinstance(data, dict):
            raw = bytes(payload)
            if raw.startswith(b"\xff\xd8") or raw.startswith(b"\x89PNG\r\n\x1a\n"):
                data = raw
            else:
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    try:
                        data = base64.b64decode(raw, validate=True)
                    except (ValueError, TypeError, binascii.Error):
                        data = raw

        if isinstance(data, dict):
            data = data.get("data", data.get("image", data.get("frame")))
        if isinstance(data, str):
            if data.startswith("data:"):
                data = data.split(",", 1)[-1]
            data = base64.b64decode(data, validate=True)
        if isinstance(data, (list, tuple)):
            data = bytes(data)
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("payload تصویر MQTT معتبر نیست")
        frame = cv2.imdecode(np.frombuffer(bytes(data), dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("داده‌ی MQTT یک تصویر قابل decode نیست")
        return frame

    def _on_message(self, payload, topic):
        try:
            frame = self._decode(payload)
        except Exception as exc:
            logger.warning("فریم نامعتبر از MQTT (%s): %s", topic, exc)
            return
        with self.lock:
            if not self._closed:
                self.frame = frame
                self.stamp = time.time()

    def read(self):
        with self.lock:
            if self._closed or self.frame is None or time.time() - self.stamp > self.timeout:
                return None
            frame = self.frame.copy()
        return cv2.flip(frame, 1)

    def release(self):
        with self.lock:
            if self._closed:
                return
            self._closed = True
            self.frame = None
        if self._owns_client:
            self.client.close()

    close = release

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
