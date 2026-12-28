import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flask import Flask, jsonify, render_template

from database.db import GestureLog

app = Flask(__name__, root_path=str(Path(__file__).resolve().parent))


@app.route("/")
def index():
    return render_template("index.html")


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
        }
    finally:
        log.close()
    return jsonify(data)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
