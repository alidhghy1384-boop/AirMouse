"""برنامه اصلی AirMouse: دوربین، ژست‌ها، حسگر، پروفایل و ویژگی‌های بصری."""
import logging
import time

import cv2
import numpy as np

import config
from core.calibration import CalibrationSession
from core.camera import Camera
from core.gestures import GestureDetector
from core.gesture_learning import CustomGestureRecognizer
from core.hand_tracker import HandTracker
from core.mouse_control import MouseController
from core.profiles import ProfileManager
from core.shortcuts import ShortcutController
from database.db import GestureLog
from features.air_draw import AirDrawer
from features.neon_cursor import NeonCursor
from iot.camera_mqtt import MqttCamera
from iot.mqtt_client import MqttPublisher
from iot.sensor_fusion import SensorFusion
from iot.sensor_phone import PhoneSensor, PhoneSensorMqtt

logger = logging.getLogger("airmouse")


def waiting_frame():
    """تصویر انتظار تا پنجره باز بماند و ESC کار کند."""
    image = np.zeros((config.FRAME_H, config.FRAME_W, 3), np.uint8)
    cv2.putText(
        image, "Waiting for camera...", (90, config.FRAME_H // 2),
        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 2,
    )
    return image


def _make_sensor_source(publisher, fusion):
    source = config.SENSOR_SOURCE
    if source == "none" or (source == "http" and not config.PHONE_BASE):
        return None
    if source == "mqtt":
        # همان اتصال publisher را برای subscription هم استفاده کن.
        return PhoneSensorMqtt(fusion=fusion, client=publisher)
    if source == "http":
        return PhoneSensor(publisher, fusion=fusion)
    raise ValueError(f"AIRMOUSE_SENSOR_SOURCE نامعتبر است: {source}")


def _raw_pointer(hand):
    points = hand.landmark
    index = config.POINTER_LANDMARK
    if not 0 <= index < len(points):
        index = 8
    return points[index].x, points[index].y


def _draw_calibration(frame, session):
    target = session.current_target
    if target is None:
        return
    height, width = frame.shape[:2]
    x, y = int(target[0] * (width - 1)), int(target[1] * (height - 1))
    cv2.circle(frame, (x, y), 24, (0, 255, 255), 2, cv2.LINE_AA)
    cv2.line(frame, (x - 34, y), (x + 34, y), (0, 255, 255), 2)
    cv2.line(frame, (x, y - 34), (x, y + 34), (0, 255, 255), 2)
    current, total = session.progress
    cv2.putText(frame, f"CALIBRATION {current + 1}/{total}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, .7, (0, 255, 255), 2)
    cv2.putText(frame, "Move hand to target; SPACE captures; C cancels", (10, 65),
                cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 255, 255), 1)


def main():
    cam = tracker = mouse = link = log = phone = None
    profile_manager = recognizer = air_drawer = neon = None
    calibrator = calibration = None
    gestures = GestureDetector()
    fusion = SensorFusion()
    mode = "IDLE"
    scroll_acc = scroll_x_acc = 0
    last_scroll_log = time.monotonic()

    def note(kind, value):
        if link is not None:
            link.publish(kind, value)
        if log is not None:
            log.add(kind, value)

    def do_event(event):
        if mouse is not None:
            mouse.do(event)
        note("event", event)

    def flush_scroll(force=False):
        nonlocal scroll_acc, scroll_x_acc, last_scroll_log
        now = time.monotonic()
        if not force and now - last_scroll_log < config.SCROLL_LOG_INTERVAL:
            return
        if scroll_acc:
            note("scroll", scroll_acc)
        if scroll_x_acc:
            note("scroll_x", scroll_x_acc)
        scroll_acc = scroll_x_acc = 0
        last_scroll_log = now

    def release_hand():
        nonlocal mode
        for event in gestures.lost():
            do_event(event)
        flush_scroll(force=True)
        if air_drawer is not None:
            air_drawer.lost()
        if recognizer is not None:
            recognizer.reset()
        if neon is not None:
            neon.reset()
        if mode != "IDLE":
            mode = "IDLE"
            note("mode", mode)

    def save_calibration():
        if profile_manager is None or calibrator is None or calibrator.transform is None:
            return
        profile_manager.save_calibrator(config.PROFILE, calibrator)
        note("calibration", "saved")

    def handle_key(key, info):
        """کلیدهای مدیریتی؛ خطای ورودی نباید حلقه‌ی دوربین را متوقف کند."""
        try:
            if key == config.KEY_CALIBRATION:
                if air_drawer is not None and air_drawer.enabled:
                    air_drawer.toggle()
                if calibration.active:
                    calibration.cancel()
                    note("calibration", "cancelled")
                else:
                    calibration.start()
                    gestures.reset()
                    note("calibration", "started")
            elif key == config.KEY_CALIBRATION_CAPTURE and calibration.active:
                if info is None:
                    note("calibration", "hand_required")
                    return
                result = calibration.capture(info["pointer"])
                if result["complete"]:
                    save_calibration()
                else:
                    note("calibration", f"{result['index']}/{result['total']}")
            elif key == config.KEY_NEON and neon is not None:
                note("setting", f"neon:{str(neon.toggle()).lower()}")
            elif key == config.KEY_AIR_DRAW and air_drawer is not None:
                if calibration is not None and calibration.active:
                    calibration.cancel()
                air_drawer.toggle()
                gestures.reset()
                note("setting", f"air_draw:{str(air_drawer.enabled).lower()}")
            elif key == config.KEY_CLEAR_DRAW and air_drawer is not None:
                air_drawer.clear()
                note("drawing", "cleared")
        except Exception:
            logger.exception("خطا در پردازش کلید میانبر")

    try:
        if config.CAMERA_TRANSPORT == "mqtt":
            link = MqttPublisher()
            cam = MqttCamera(client=link)
        elif config.CAMERA_TRANSPORT == "http":
            cam = Camera()
        else:
            raise ValueError(f"AIRMOUSE_CAMERA_TRANSPORT نامعتبر است: {config.CAMERA_TRANSPORT}")
        tracker = HandTracker()
        # فیوژن مشترک بین ماوس و هر دو منبع حسگر است.
        mouse = MouseController(fusion=fusion)
        if link is None:
            link = MqttPublisher()
        log = GestureLog()
        profile_manager = ProfileManager(db=log)
        calibrator = profile_manager.load_calibrator(config.PROFILE)
        calibration = CalibrationSession(calibrator)
        neon = NeonCursor(enabled=config.NEON_CURSOR_ENABLED)
        air_drawer = AirDrawer(
            db=log, profile=config.PROFILE, enabled=config.AIR_DRAW_ENABLED,
            min_distance=config.AIR_DRAW_MIN_DISTANCE,
        )
        recognizer = CustomGestureRecognizer(db=log)
        shortcuts = ShortcutController(backend=mouse.backend)
        phone = _make_sensor_source(link, fusion)
        if phone is not None and hasattr(phone, "start"):
            phone.start()
        note("profile", config.PROFILE)

        while True:
            frame = cam.read()
            current_info = None
            display_pointer = None
            if frame is None:
                release_hand()
                waiting = waiting_frame()
                if calibration is not None and calibration.active:
                    _draw_calibration(waiting, calibration)
                cv2.imshow(config.WINDOW_NAME, waiting)
                key = cv2.waitKey(30) & 0xFF
                if key == config.EXIT_KEY:
                    break
                handle_key(key, None)
                continue

            height, width, _ = frame.shape
            margin = config.MARGIN_RATIO
            cv2.rectangle(
                frame,
                (int(width * margin), int(height * margin)),
                (int(width * (1 - margin)), int(height * (1 - margin))),
                (255, 0, 255), 2,
            )

            hand = tracker.find(frame)
            if hand:
                tracker.draw(frame, hand)
                raw_pointer = _raw_pointer(hand)
                display_pointer = raw_pointer

                if calibration is not None and calibration.active:
                    # در حالت کالیبراسیون رویدادهای ماوس تولید نمی‌شود.
                    current_info = {"pointer": raw_pointer}
                elif air_drawer is not None and air_drawer.enabled:
                    current_info = {"pointer": raw_pointer}
                    air_drawer.add_point(raw_pointer)
                else:
                    info = gestures.detect(hand)
                    current_info = info
                    if info["mode"] != mode:
                        flush_scroll(force=True)
                        mode = info["mode"]
                        note("mode", mode)

                    # حرکت دوربین و IMU هر دو به فیلتر مشترک می‌روند.
                    fusion.push_camera(*info["pointer"])
                    pointer = info["pointer"]
                    if calibrator is not None and calibrator.transform is not None:
                        pointer = calibrator.apply(pointer)
                        display_pointer = pointer

                    custom_match = None
                    if recognizer is not None and recognizer.has_gestures:
                        custom_match = recognizer.update(hand)
                    if custom_match is not None:
                        gestures.cancel_pending_click()
                        try:
                            shortcuts.execute(custom_match["action"])
                        except Exception:
                            logger.exception("خطا در اجرای میانبر سفارشی")
                        note("shortcut", custom_match["name"])

                    if info["mode"] != "SCROLL":
                        mouse.move(*pointer)
                    if custom_match is None:
                        for event in info["events"]:
                            do_event(event)
                        if info["scroll"]:
                            mouse.scroll(info["scroll"])
                            scroll_acc += info["scroll"]
                        if info["scroll_x"]:
                            mouse.scroll(info["scroll_x"], horizontal=True)
                            scroll_x_acc += info["scroll_x"]
                    flush_scroll()
            else:
                release_hand()

            if calibration is not None and calibration.active:
                _draw_calibration(frame, calibration)
            elif air_drawer is not None and (air_drawer.enabled or air_drawer.strokes):
                air_drawer.draw(frame)
            if neon is not None:
                neon.draw(frame, display_pointer)

            if current_info is not None and not (calibration and calibration.active):
                label = current_info.get("mode", "AIR DRAW" if air_drawer.enabled else "MOVE")
                cv2.putText(frame, label, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                            1, (0, 255, 0), 2)
                if current_info.get("pinch"):
                    cv2.putText(frame, "PINCH", (10, 65), cv2.FONT_HERSHEY_SIMPLEX,
                                0.6, (0, 200, 255), 2)

            cv2.imshow(config.WINDOW_NAME, frame)
            key = cv2.waitKey(1) & 0xFF
            if key == config.EXIT_KEY:
                break
            handle_key(key, current_info)
    except Exception:
        logger.exception("خطای برنامه اصلی")
        raise
    finally:
        # حتی اگر خطا رخ دهد، دکمه ماوس گیر نکند و منابع آزاد شوند.
        try:
            release_hand()
            for event in gestures.flush():
                do_event(event)
            if air_drawer is not None:
                air_drawer.close()
            if recognizer is not None:
                recognizer.close()
            if profile_manager is not None:
                profile_manager.close()
        except Exception:
            logger.exception("خطا در پاک‌سازی ژست")
        if phone is not None:
            try:
                if hasattr(phone, "stop"):
                    phone.stop()
                else:
                    phone.close()
            except Exception:
                logger.exception("خطا در بستن حسگر")
        if link is not None:
            link.close()
        if log is not None:
            log.close()
        if tracker is not None and hasattr(tracker, "close"):
            tracker.close()
        if cam is not None:
            cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    main()
