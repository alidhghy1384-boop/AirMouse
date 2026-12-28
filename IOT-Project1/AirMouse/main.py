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
from core.global_shortcuts import GlobalShortcutController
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
    calibrator = calibration = shortcuts = global_shortcuts = None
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
                    return False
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
            return True
        except Exception:
            logger.exception("خطا در پردازش کلید میانبر")
            return False

    def handle_command(command):
        """اجرای فرمان دکمه‌های داشبورد بدون وابستگی به کیبورد/ژست."""
        action = command.get("action")
        try:
            if action in ShortcutController.ACTIONS:
                if shortcuts is None or not shortcuts.execute(action):
                    raise RuntimeError(f"keyboard backend unavailable: {action}")
                note("shortcut", action)
            elif action in ("left_click", "right_click", "double_click"):
                do_event(action)
            elif action in ("calibration", "neon", "air_draw", "clear_draw"):
                key = {
                    "calibration": config.KEY_CALIBRATION,
                    "neon": config.KEY_NEON,
                    "air_draw": config.KEY_AIR_DRAW,
                    "clear_draw": config.KEY_CLEAR_DRAW,
                }[action]
                if not handle_key(key, None):
                    raise RuntimeError(f"could not execute: {action}")
            else:
                raise ValueError(f"unknown command action: {action}")
            note("command", action)
            if log is not None:
                log.complete_command(command["id"], {"action": action})
        except Exception as exc:
            logger.exception("خطا در اجرای فرمان داشبورد")
            if log is not None:
                log.complete_command(command["id"], error=str(exc))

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
        log.recover_commands()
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
        global_shortcuts = GlobalShortcutController(shortcuts)
        global_shortcuts.start()
        phone = _make_sensor_source(link, fusion)
        if phone is not None and hasattr(phone, "start"):
            phone.start()
        note("profile", config.PROFILE)

        while True:
            command = log.claim_command() if log is not None else None
            if command is not None:
                handle_command(command)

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
                    custom_active = False
                    if recognizer is not None and recognizer.has_gestures:
                        custom_match = recognizer.update(hand)
                        custom_active = recognizer.active
                    if custom_match is not None:
                        # hotkey نباید با دکمه‌ی ماوس گیر‌کرده یا کلیک معلق تداخل کند.
                        for event in gestures.cancel_for_shortcut():
                            do_event(event)
                        try:
                            if not shortcuts.execute(custom_match["action"]):
                                raise RuntimeError("keyboard backend unavailable")
                        except Exception:
                            logger.exception("خطا در اجرای میانبر سفارشی")
                        note("shortcut", custom_match["name"])
                    elif custom_active:
                        # رویدادهای معمولی در حالی که ژست سفارشی نگه داشته شده
                        # تولید/اجرا نشوند؛ reset از درگ پنهان جلوگیری می‌کند.
                        gestures.reset()

                    if custom_match is not None or custom_active:
                        if mode != "MOVE":
                            flush_scroll(force=True)
                            mode = "MOVE"
                            note("mode", mode)

                    if (
                        not custom_match and not custom_active
                        and info["mode"] not in ("SCROLL", "PINCH_LEFT", "PINCH_RIGHT")
                    ):
                        # در نیشگون/ژست سفارشی نشانگر ثابت می‌ماند.
                        mouse.move(*pointer)
                    if custom_match is None and not custom_active:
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

            if hand is not None:
                handedness = getattr(hand, "handedness", "Unknown")
                score = float(getattr(hand, "score", 0.0) or 0.0)
                cv2.putText(
                    frame, f"HAND {handedness} {score:.2f}", (10, 100),
                    cv2.FONT_HERSHEY_SIMPLEX, .45, (180, 220, 255), 1,
                )
                fingers = (current_info or {}).get("fingers")
                if fingers:
                    state = " ".join(
                        f"{name[0].upper()}={int(fingers[name])}"
                        for name in ("thumb", "index", "middle", "ring", "pinky")
                    )
                    cv2.putText(
                        frame, state, (10, 125), cv2.FONT_HERSHEY_SIMPLEX,
                        .45, (220, 220, 220), 1,
                    )
            else:
                cv2.putText(
                    frame, "NO HAND - move hand into frame", (10, 100),
                    cv2.FONT_HERSHEY_SIMPLEX, .5, (200, 200, 200), 1,
                )

            cv2.imshow(config.WINDOW_NAME, frame)
            # waitKey کوتاه ممکن است رویداد کیبورد را از دست بدهد؛ ۳۰ms
            # فوکوس/کلیدهای مدیریتی را قابل اعتمادتر می‌کند.
            key = cv2.waitKey(30) & 0xFF
            if key == config.EXIT_KEY:
                break
            handle_key(key, current_info)
    except Exception:
        logger.exception("خطای برنامه اصلی")
        raise
    finally:
        if global_shortcuts is not None:
            try:
                global_shortcuts.stop()
            except Exception:
                logger.exception("خطا در توقف میانبرهای سراسری")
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
