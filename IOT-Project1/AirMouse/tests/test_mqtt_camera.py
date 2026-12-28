import base64
import json
from types import SimpleNamespace

import cv2
import numpy as np

from iot.camera_mqtt import MqttCamera
from iot.mqtt_client import MqttClient


class FakeClient:
    def __init__(self):
        self.callback = None
        self.closed = False

    def subscribe_binary(self, topic, callback):
        self.topic = topic
        self.callback = callback

    def close(self):
        self.closed = True


def jpeg_bytes():
    image = np.zeros((24, 32, 3), dtype=np.uint8)
    image[:, :, 1] = 120
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


def test_mqtt_camera_raw_and_base64_frames():
    raw = jpeg_bytes()
    shared = FakeClient()
    camera = MqttCamera(client=shared)
    shared.callback(raw, shared.topic)
    assert camera.read().shape == (24, 32, 3)

    encoded = base64.b64encode(raw).decode("ascii")
    camera._on_message(json.dumps({"data": encoded}).encode("utf-8"), shared.topic)
    assert camera.read().shape == (24, 32, 3)
    camera._on_message(encoded.encode("ascii"), shared.topic)
    assert camera.read().shape == (24, 32, 3)
    camera.release()
    camera.release()
    assert not shared.closed


def test_mqtt_binary_subscription_preserves_bytes():
    client = MqttClient(auto_connect=False)
    received = []
    client.subscribe_binary("camera", lambda payload, topic: received.append((payload, topic)))
    raw = jpeg_bytes()
    client._on_message(None, None, SimpleNamespace(topic="camera", payload=raw))
    assert received == [(raw, "camera")]
    client.close()
