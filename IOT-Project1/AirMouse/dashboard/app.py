"""داشبورد وب AirMouse."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
from flask import Flask, jsonify, render_template

from database.db import GestureLog

app = Flask(__name__, root_path=str(Path(__file__).resolve().parent))


@app.route("/")
def index():
    return render_template(
        "index.html", refresh_ms=int(config.DASHBOARD_REFRESH * 1000)
    )


@app.route("/api/gestures")
def gestures():
    log = GestureLog()
    try:
        data = {
            "mode": log.latest_mode(),
            "rows": log.recent(15),
            "counts": log.counts(),
            "age": log.age_seconds(),
            "sensor": log.latest_sensor(),
            "sensor_history": log.sensor_history(100),
        }
    finally:
        log.close()
    return jsonify(data)


@app.route("/api/sensors")
def sensors():
    log = GestureLog()
    try:
        return jsonify({"items": log.sensor_history(100)})
    finally:
        log.close()


@app.route("/api/profiles")
def profiles():
    log = GestureLog()
    try:
        return jsonify({"items": [log.get_profile(name) for name in log.list_profiles()]})
    finally:
        log.close()


@app.route("/api/custom-gestures")
def custom_gestures():
    log = GestureLog()
    try:
        return jsonify({"items": log.custom_gesture_records()})
    finally:
        log.close()


@app.route("/api/drawings")
def drawings():
    log = GestureLog()
    try:
        return jsonify({"items": log.recent_drawings(limit=20)})
    finally:
        log.close()


@app.route("/api/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(
        host=config.DASHBOARD_HOST,
        port=config.DASHBOARD_PORT,
        debug=False,
        use_reloader=False,
    )
