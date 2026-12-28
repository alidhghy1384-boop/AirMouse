import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flask import Flask, jsonify, render_template

from database.db import GestureLog

app = Flask(__name__)


def load_rows(limit=40):
    log = GestureLog()
    try:
        rows = log.recent(limit)
    finally:
        log.close()
    mode = next((row["value"] for row in rows if row["kind"] == "mode"), "IDLE")
    return rows, mode


@app.route("/")
def index():
    rows, mode = load_rows()
    return render_template("index.html", rows=rows, mode=mode)


@app.route("/api/gestures")
def gestures():
    rows, mode = load_rows()
    return jsonify(mode=mode, rows=rows)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
