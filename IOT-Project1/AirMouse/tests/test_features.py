from types import SimpleNamespace

import numpy as np
import pytest

import config
from core.calibration import Calibrator, CalibrationSession
from core.gesture_learning import CustomGestureRecognizer
from core.profiles import ProfileManager
from core.shortcuts import ShortcutController
from database.db import GestureLog
from features.air_draw import AirDrawer
from features.neon_cursor import NeonCursor
from iot.sensor_fusion import SensorFusion


def make_hand(kind="open", scale=1.0, dx=0.0, dy=0.0):
    points = [SimpleNamespace(x=.5, y=.85) for _ in range(21)]
    for index in range(1, 21):
        points[index] = SimpleNamespace(
            x=.5 + (index % 4) * .03 * scale + dx,
            y=.8 - (index % 5) * .1 * scale + dy,
        )
    points[0] = SimpleNamespace(x=.5 + dx, y=.9 + dy)
    if kind == "fist":
        for index in range(1, 21):
            points[index] = SimpleNamespace(x=.5 + dx, y=.86 + dy)
    return SimpleNamespace(landmark=points)


@pytest.fixture
def db(tmp_path):
    log = GestureLog(tmp_path / "test.db")
    yield log
    log.close()


def test_profile_calibration_round_trip(db, tmp_path):
    manager = ProfileManager(db=db)
    calibrator = Calibrator()
    session = CalibrationSession(calibrator)
    session.start()
    for point in ((.2, .2), (.5, .5), (.8, .8)):
        result = session.capture(point)
    assert result["complete"]
    manager.save_calibrator("alice", calibrator)
    loaded = manager.load_calibrator("alice")
    assert loaded.apply((.5, .5)) == pytest.approx((.5, .5))
    assert manager.get("alice")["settings"]["calibration"]["transform"]


def test_custom_gesture_learning_and_single_trigger(db):
    recognizer = CustomGestureRecognizer(db=db, stable_frames=2, cooldown=0)
    recognizer.train("my_copy", "copy", make_hand("open"))
    recognizer.train("my_copy", "copy", make_hand("open", scale=1.2, dx=.1))
    assert recognizer.recognize(make_hand("open"))["action"] == "copy"
    assert recognizer.recognize(make_hand("fist")) is None
    assert recognizer.update(make_hand("open")) is None
    assert recognizer.update(make_hand("open"))["name"] == "my_copy"
    assert recognizer.update(make_hand("open")) is None

    class Keys:
        def __init__(self):
            self.calls = []

        def hotkey(self, *keys):
            self.calls.append(keys)

    keys = Keys()
    assert ShortcutController(keys).execute("copy")
    assert keys.calls == [("ctrl", "c")]


def test_neon_cursor_and_air_drawing(db):
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    NeonCursor(enabled=True).draw(frame, (.5, .5))
    assert frame.any()

    drawer = AirDrawer(db=db, profile="alice", enabled=True)
    for point in ((.1, .1), (.2, .2), (.3, .3)):
        drawer.add_point(point)
    drawer.stop()
    assert len(db.recent_drawings()) == 1
    drawer.draw(frame)
    drawer.close()


def test_camera_and_imu_fusion():
    fusion = SensorFusion()
    for index in range(5):
        fusion.push_camera(.5, .5, timestamp=index * .1)
    assert fusion.camera.shake() == 0
    fusion.reset()
    for index, x in enumerate((.5, .6, .4, .7, .3)):
        fusion.push_camera(x, .5, timestamp=index * .1)
    assert fusion.camera.shake() > 0
    fusion.push_imu(0, 0, 9.81, 10, 10, 10)
    fusion.push_imu(1, 1, 8, 12, 12, 12)
    fusion.update(100, 100)
    assert fusion.last_shake["camera"] > 0
    assert fusion.last_shake["imu"] > 0
    fusion.reset()
    assert fusion.camera.last is None and fusion.imu.last is None


def test_dashboard_history_and_management_routes(db, tmp_path, monkeypatch):
    from dashboard.app import app

    monkeypatch.setattr(config, "DB_PATH", db.path)
    db.add("mode", "MOVE")
    db.add("event", "left_click")
    db.add_sensor({"ax": 0, "ay": 0, "az": 9.81})
    db.add_sensor({"ax": 1, "ay": 2, "az": 9.81})
    db.save_profile("alice", {"smoothing": True})
    db.save_custom_gesture("copyGesture", {"action": "copy", "samples": [[0.0] * 42]})
    db.add_drawing([[.1, .1], [.2, .2]], profile="alice")
    client = app.test_client()

    assert client.get("/").status_code == 200
    assert b"sensorChart" in client.get("/").data
    payload = client.get("/api/gestures").get_json()
    assert len(payload["sensor_history"]) == 2
    assert payload["counts"]["left_click"] == 1
    assert client.get("/api/profiles").get_json()["items"][0]["name"] == "alice"
    assert client.get("/api/custom-gestures").status_code == 200
    assert len(client.get("/api/drawings").get_json()["items"]) == 1
    assert client.get("/api/health").get_json() == {"status": "ok"}
