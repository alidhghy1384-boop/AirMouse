from types import SimpleNamespace

import numpy as np
import pytest

import config
import main as main_module
from database.db import GestureLog


@pytest.fixture(autouse=True)
def disable_global_shortcuts(monkeypatch):
    monkeypatch.setattr(config, "GLOBAL_SHORTCUTS_ENABLED", False)


def _hand():
    points = [SimpleNamespace(x=.5, y=.85) for _ in range(21)]
    points[0] = SimpleNamespace(x=.5, y=.9)
    points[6] = SimpleNamespace(x=.5, y=.6)
    points[8] = SimpleNamespace(x=.5, y=.2)
    for pip, tip in ((10, 12), (14, 16), (18, 20)):
        points[pip] = SimpleNamespace(x=.5, y=.6)
        points[tip] = SimpleNamespace(x=.5, y=.85)
    points[4] = SimpleNamespace(x=.7, y=.75)
    return SimpleNamespace(landmark=points)


class _Camera:
    def read(self):
        return np.zeros((480, 640, 3), dtype=np.uint8)

    def release(self):
        pass


class _Tracker:
    def find(self, frame):
        return _hand()

    def draw(self, frame, hand):
        pass

    def close(self):
        pass


class _Backend:
    FAILSAFE = True
    PAUSE = 1
    calls = []

    def size(self):
        return (1000, 800)

    def position(self):
        return (0, 0)

    def moveTo(self, *args):
        pass

    def click(self):
        pass

    def rightClick(self):
        pass

    def doubleClick(self):
        pass

    def mouseDown(self):
        pass

    def mouseUp(self):
        pass

    def scroll(self, *args):
        pass

    def hscroll(self, *args):
        pass

    def hotkey(self, *args):
        self.calls.append(args)


class _Mouse:
    def __init__(self, *args, **kwargs):
        self.backend = _Backend()

    def move(self, *args):
        pass

    def do(self, event):
        pass

    def scroll(self, *args, **kwargs):
        pass


class _Link:
    def __init__(self, *args, **kwargs):
        pass

    def publish(self, *args):
        pass

    def close(self):
        pass


def test_main_calibration_flow_with_fakes(monkeypatch, tmp_path):
    path = tmp_path / "main.db"
    monkeypatch.setattr(main_module, "Camera", _Camera)
    monkeypatch.setattr(main_module, "HandTracker", _Tracker)
    monkeypatch.setattr(main_module, "MouseController", _Mouse)
    monkeypatch.setattr(main_module, "MqttPublisher", _Link)
    monkeypatch.setattr(main_module, "GestureLog", lambda: GestureLog(path))
    monkeypatch.setattr(main_module.cv2, "imshow", lambda *args: None)
    monkeypatch.setattr(main_module.cv2, "destroyAllWindows", lambda: None)
    keys = iter((config.KEY_CALIBRATION, config.KEY_CALIBRATION_CAPTURE,
                 config.KEY_CALIBRATION_CAPTURE, config.KEY_CALIBRATION_CAPTURE,
                 config.EXIT_KEY))
    monkeypatch.setattr(main_module.cv2, "waitKey", lambda *args: next(keys))
    monkeypatch.setattr(config, "CAMERA_TRANSPORT", "http")
    monkeypatch.setattr(config, "SENSOR_SOURCE", "none")
    monkeypatch.setattr(config, "PROFILE", "calibrated")
    monkeypatch.setattr(config, "NEON_CURSOR_ENABLED", False)
    monkeypatch.setattr(config, "AIR_DRAW_ENABLED", False)

    main_module.main()

    log = GestureLog(path)
    try:
        profile = log.get_profile("calibrated")
        assert profile and profile["settings"]["calibration"]["transform"]
    finally:
        log.close()


def test_main_consumes_dashboard_shortcut_command(monkeypatch, tmp_path):
    path = tmp_path / "command-main.db"
    log = GestureLog(path)
    log.enqueue_command("copy")
    log.close()
    _Backend.calls = []

    monkeypatch.setattr(main_module, "Camera", _Camera)
    monkeypatch.setattr(main_module, "HandTracker", _Tracker)
    monkeypatch.setattr(main_module, "MouseController", _Mouse)
    monkeypatch.setattr(main_module, "MqttPublisher", _Link)
    monkeypatch.setattr(main_module, "GestureLog", lambda: GestureLog(path))
    monkeypatch.setattr(main_module.cv2, "imshow", lambda *args: None)
    monkeypatch.setattr(main_module.cv2, "destroyAllWindows", lambda: None)
    monkeypatch.setattr(main_module.cv2, "waitKey", lambda *args: config.EXIT_KEY)
    monkeypatch.setattr(config, "CAMERA_TRANSPORT", "http")
    monkeypatch.setattr(config, "SENSOR_SOURCE", "none")
    monkeypatch.setattr(config, "PROFILE", "command-test")
    monkeypatch.setattr(config, "NEON_CURSOR_ENABLED", False)
    monkeypatch.setattr(config, "AIR_DRAW_ENABLED", False)

    main_module.main()

    assert ("ctrl", "c") in _Backend.calls
    log = GestureLog(path)
    try:
        command = log.recent_commands()[0]
        assert command["action"] == "copy"
        assert command["status"] == "done"
    finally:
        log.close()
