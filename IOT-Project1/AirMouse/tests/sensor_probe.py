"""بررسی حسگر گوشی. IP Webcam باید روشن باشد. از پوشه AirMouse اجرا کن."""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from iot.sensor_phone import parse

if not config.PHONE_BASE:
    sys.exit("PHONE_BASE در config.py خالی است")

for query in ("?sense=accel,gyro", ""):
    url = config.PHONE_BASE + "/sensors.json" + query
    print("درخواست:", url)
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print("  خطا:", e)
        continue
    print("  حسگرهای موجود:", list(data.keys()))
    print("  نتیجه:", parse(data))
