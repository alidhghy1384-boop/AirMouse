"""یک پیام آزمایشی می‌فرستد تا بدون دوربین MQTT را ببینی."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from iot.mqtt_client import MqttPublisher

link = MqttPublisher()
time.sleep(1)
link.publish("mode", "MOVE")
link.publish("event", "left_click")
time.sleep(0.3)
link.close()
print("فرستاده شد")
