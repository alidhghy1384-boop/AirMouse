import cv2
import config
from core.camera import Camera
from core.hand_tracker import HandTracker
from core.gestures import GestureDetector
from core.mouse_control import MouseController
from iot.mqtt_client import MqttPublisher
from database.db import GestureLog


def main():
    cam = Camera()
    tracker = HandTracker()
    gestures = GestureDetector()
    mouse = MouseController()
    link = MqttPublisher()
    log = GestureLog()
    mode = "IDLE"

    def note(kind, value):
        link.publish(kind, value)
        log.add(kind, value)

    while True:
        frame = cam.read()
        if frame is None:
            cv2.waitKey(10)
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
                note("scroll", info["scroll"])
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

    for e in gestures.lost():
        mouse.do(e)
        note("event", e)
    link.close()
    log.close()
    cam.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()