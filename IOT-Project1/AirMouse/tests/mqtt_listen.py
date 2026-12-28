"""پیام‌های ژست را زنده نشان می‌دهد. از پوشه AirMouse اجرا شود."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import paho.mqtt.client as mqtt
import config


def on_message(client, userdata, msg):
    data = json.loads(msg.payload.decode("utf-8"))
    print(f"{data['type']:8}  {data['value']}")


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="airmouse-listen")
    client.on_message = on_message
    client.connect(config.MQTT_BROKER, config.MQTT_PORT, keepalive=30)
    client.subscribe(config.MQTT_TOPIC)
    print("گوش دادن شروع شد. این پنجره را باز نگه دار. قطع: Ctrl+C")
    client.loop_forever()


if __name__ == "__main__":
    main()
