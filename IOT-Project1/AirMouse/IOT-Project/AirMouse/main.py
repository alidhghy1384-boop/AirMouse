import time

import cv2
import numpy as np

import config
from core.camera import Camera
from core.hand_tracker import HandTracker
from core.gestures import GestureDetector
from core.mouse_control import MouseController
from iot.mqtt_client import MqttPublisher
from iot.sensor_phone import PhoneSensor
from database.db import GestureLog


def waiting_frame():
    """تصویر انتظار، تا پنجره باز بماند و ESC کار کند."""
    img = np.zeros((config.FRAME_H, config.FRAME_W, 3), np.uint8)
    cv2.putText(img, "Waiting for camera...", (120, config.FRAME_H // 2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (200, 200, 200), 2)
    return img


def main():
    cam = Camera()
    tracker = HandTracker()
    gestures = GestureDetector()
    mouse = MouseController()
    link = MqttPublisher()
    log = GestureLog()
    phone = PhoneSensor(link)
    phone.start()
    mode = "IDLE"
    scroll_acc, last_scroll_log = 0, 0.0

    def note(kind, value):
        link.publish(kind, value)
        log.add(kind, value)

    try:
        while True:
            frame = cam.read()
            if frame is None:
                cv2.imshow(config.WINDOW_NAME, waiting_frame())
                if cv2.waitKey(30) & 0xFF == config.EXIT_KEY:
                    break
                continue

            h, w, _ = frame.shape
            m = config.MARGIN_RATIO
            cv2.rectangle(frame, (int(w * m), int(h * m)),
                          (int(w * (1 - m)), int(h * (1 - m))), (255, 0, 255), 2)

            hand = tracker.find(frame)
            if hand:
                tracker.draw(frame, hand)
                info = gestures.detect(hand)
                if info["mode"] != mode:
                    mode = info["mode"]
                    note("mode", mode)
                if info["mode"] != "SCROLL":
                    mouse.move(*info["pointer"])
                for e in info["events"]:
                    mouse.do(e)
                    note("event", e)
                if info["scroll"]:
                    mouse.scroll(info["scroll"])
                    scroll_acc += info["scroll"]
                    # ثبت اسکرول در دیتابیس/MQTT هر چند لحظه یک‌بار (نه هر فریم)
                    if time.time() - last_scroll_log > config.SCROLL_LOG_INTERVAL:
                        note("scroll", scroll_acc)
                        scroll_acc, last_scroll_log = 0, time.time()
                cv2.putText(frame, info["mode"], (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            else:
                for e in gestures.lost():
                    mouse.do(e)
                    note("event", e)
                if mode != "IDLE":
                    mode = "IDLE"
                    note("mode", mode)

            cv2.imshow(config.WINDOW_NAME, frame)
            if cv2.waitKey(1) & 0xFF == config.EXIT_KEY:
                break
    finally:
        # حتی اگر برنامه خطا بدهد، دکمه ماوس گیر نکند
        for e in gestures.lost():
            mouse.do(e)
        phone.stop()
        link.close()
        log.close()
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
