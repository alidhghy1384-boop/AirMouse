import json
import time
import paho.mqtt.client as mqtt
import config


class MqttPublisher:
    """حالت ژست را روی بروکر محلی منتشر می‌کند. اگر بروکر نباشد، ماوس قطع نمی‌شود."""

    def __init__(self):
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id="airmouse-pc"
        )
        self.client.on_connect = self._on_connect
        self.client.connect_async(config.MQTT_BROKER, config.MQTT_PORT, keepalive=30)
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            print("MQTT وصل شد")
            self.publish("status", "online")
        else:
            print("MQTT وصل نشد، کد:", reason_code)

    def publish(self, kind, value):
        if not self.client.is_connected():
            return
        payload = json.dumps(
            {"type": kind, "value": value, "ts": round(time.time(), 3)},
            ensure_ascii=False,
        )
        self.client.publish(config.MQTT_TOPIC, payload)

    def close(self):
        if self.client.is_connected():
            self.publish("status", "offline")
        self.client.loop_stop()
        self.client.disconnect()
