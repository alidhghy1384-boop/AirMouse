"""کلاینت MQTT با انتشار، اشتراک، احراز هویت و TLS.

اگر بروکر در دسترس نباشد، برنامه اصلی به کار خود ادامه می‌دهد.
"""
import json
import logging
import time

import paho.mqtt.client as mqtt

import config

logger = logging.getLogger("airmouse.mqtt")


class MqttClient:
    """کلاینت عمومی MQTT برای انتشار و اشتراک."""

    def __init__(self, client_id="airmouse-pc", auto_connect=True):
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=client_id
        )
        self.connected = False
        self._subs = {}
        self._binary_subs = {}
        self._loop_started = False

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        if config.MQTT_USERNAME:
            self.client.username_pw_set(config.MQTT_USERNAME, config.MQTT_PASSWORD)
        if config.MQTT_USE_TLS:
            self.client.tls_set()
            if getattr(config, "MQTT_TLS_INSECURE", False):
                self.client.tls_insecure_set(True)
        if auto_connect:
            self.connect()

    @staticmethod
    def _failed(reason_code):
        failure = getattr(reason_code, "is_failure", None)
        if failure is not None:
            return bool(failure)
        return reason_code != 0

    def connect(self):
        if self._loop_started:
            return
        try:
            self.client.connect_async(
                config.MQTT_BROKER, config.MQTT_PORT, keepalive=30
            )
            self.client.loop_start()
            self._loop_started = True
        except Exception as exc:  # شبکه اختیاری است و نباید ماوس را متوقف کند
            logger.warning("اتصال به بروکر MQTT ناموفق: %s", exc)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if not self._failed(reason_code):
            self.connected = True
            logger.info("MQTT متصل شد به %s:%s", config.MQTT_BROKER, config.MQTT_PORT)
            for topic in set(self._subs) | set(self._binary_subs):
                client.subscribe(topic, qos=config.MQTT_QOS)
            # از متد داخلی استفاده می‌کنیم تا overrideهای MqttPublisher تداخل نکنند.
            self._publish_payload(
                config.MQTT_TOPIC, {"type": "status", "value": "online"}
            )
        else:
            self.connected = False
            logger.warning("MQTT اتصال ناموفق، کد: %s", reason_code)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False
        logger.warning("MQTT قطع شد (کد %s)؛ اتصال مجدد خودکار فعال است", reason_code)

    def _on_message(self, client, userdata, msg):
        binary_callback = self._binary_subs.get(msg.topic)
        if binary_callback is not None:
            try:
                binary_callback(msg.payload, msg.topic)
            except Exception as exc:
                logger.error("خطا در پردازش پیام باینری MQTT: %s", exc)
            return
        callback = self._subs.get(msg.topic)
        if callback is None:
            return
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            payload = {"raw": msg.payload.decode("utf-8", "replace")}
        if not isinstance(payload, dict):
            payload = {"value": payload}
        try:
            callback(payload, msg.topic)
        except Exception as exc:  # یک پیام بد نباید حلقه MQTT را بکشد
            logger.error("خطا در پردازش پیام MQTT: %s", exc)

    def _publish_payload(self, topic, payload):
        if not self.connected:
            return False
        if isinstance(payload, dict):
            data = dict(payload)
            data.setdefault("ts", round(time.time(), 3))
            body = json.dumps(data, ensure_ascii=False)
        else:
            body = str(payload)
        try:
            return self.client.publish(topic, body, qos=config.MQTT_QOS)
        except Exception as exc:
            logger.warning("ارسال پیام MQTT ناموفق: %s", exc)
            return False

    def publish(self, topic, payload):
        """پیام را روی topic مشخص منتشر می‌کند."""
        return self._publish_payload(topic, payload)

    def publish_event(self, kind, value):
        """قالب پیام رویدادی سازگار با نسخه قبلی."""
        return self._publish_payload(
            config.MQTT_TOPIC, {"type": kind, "value": value}
        )

    def subscribe(self, topic, callback):
        self._subs[topic] = callback
        if self.connected:
            self.client.subscribe(topic, qos=config.MQTT_QOS)

    def subscribe_binary(self, topic, callback):
        """دریافت payload خام (مثلاً JPEG) بدون تبدیل JSON."""
        self._binary_subs[topic] = callback
        if self.connected:
            self.client.subscribe(topic, qos=config.MQTT_QOS)

    def close(self):
        if self.connected:
            info = self._publish_payload(
                config.MQTT_TOPIC, {"type": "status", "value": "offline"}
            )
            if info and hasattr(info, "wait_for_publish"):
                try:
                    info.wait_for_publish(timeout=1)
                except Exception:
                    pass
        try:
            if self._loop_started:
                self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass
        self._loop_started = False
        self.connected = False


class MqttPublisher(MqttClient):
    """رابط سازگار با main.py قدیمی: publish(kind, value)."""

    def publish(self, kind, value):  # type: ignore[override]
        return self.publish_event(kind, value)
