"""ابزار خط فرمان برای پروفایل‌ها و یادگیری ژست‌های سفارشی.

نمونه:
    python manage.py profiles list
    python manage.py gestures record my_copy copy --samples 5
    python manage.py gestures list
"""
import argparse
import json
import time

import cv2

import config
from core.camera import Camera
from core.gesture_learning import CustomGestureRecognizer
from core.hand_tracker import HandTracker
from core.profiles import ProfileManager
from core.shortcuts import ShortcutController
from database.db import GestureLog
from iot.camera_mqtt import MqttCamera


def _json_value(value):
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def profiles_command(args):
    manager = ProfileManager()
    try:
        if args.action == "list":
            for name in manager.list():
                print(name)
        elif args.action == "show":
            profile = manager.get(args.name)
            print(json.dumps(profile, ensure_ascii=False, indent=2) if profile else "نه پیدا شد")
        elif args.action == "set":
            manager.update(args.name, **{args.key: _json_value(args.value)})
            print(f"پروفایل {args.name} به‌روز شد")
        elif args.action == "delete":
            print("حذف شد" if manager.delete(args.name) else "نه پیدا شد")
    finally:
        manager.close()
    return 0


def gestures_command(args):
    db = GestureLog()
    recognizer = CustomGestureRecognizer(db=db)
    try:
        if args.action == "list":
            for name in db.list_custom_gestures():
                record = db.get_custom_gesture(name)
                payload = record["landmarks"]
                if isinstance(payload, dict):
                    action = payload.get("action", "?")
                    count = len(payload.get("samples", []))
                else:
                    action, count = "legacy", 1
                print(f"{name}\t{action}\t{count} sample(s)")
        elif args.action == "delete":
            print("حذف شد" if recognizer.remove(args.name) else "نه پیدا شد")
        elif args.action == "record":
            return _record(args, db, recognizer)
    finally:
        # _record منابع دوربین را خودش می‌بندد؛ بستن دیتابیس idempotent است.
        recognizer.close()
        db.close()
    return 0


def _record(args, db, recognizer):
    cam = tracker = None
    try:
        if config.CAMERA_TRANSPORT == "mqtt":
            cam = MqttCamera()
        elif config.CAMERA_TRANSPORT == "http":
            cam = Camera()
        else:
            raise ValueError(f"AIRMOUSE_CAMERA_TRANSPORT نامعتبر است: {config.CAMERA_TRANSPORT}")
        tracker = HandTracker()
        print("دوربین را باز کنید و ژست را نگه دارید. Space=start، ESC=لغو")
        started = False
        while not started:
            frame = cam.read()
            if frame is not None:
                cv2.imshow(config.WINDOW_NAME, frame)
            key = cv2.waitKey(30) & 0xFF
            if key == config.EXIT_KEY:
                return 1
            if key == config.KEY_CALIBRATION_CAPTURE:
                started = True

        count = 0
        last_sample = 0.0
        while count < args.samples:
            frame = cam.read()
            if frame is not None:
                hand = tracker.find(frame)
                now = time.monotonic()
                if hand is not None and now - last_sample >= args.interval:
                    recognizer.train(args.name, args.action, hand)
                    count += 1
                    last_sample = now
                    print(f"نمونه‌ی {count}/{args.samples} ذخیره شد")
                cv2.imshow(config.WINDOW_NAME, frame)
            key = cv2.waitKey(30) & 0xFF
            if key == config.EXIT_KEY:
                print("ثبت لغو شد")
                return 1
            if key == config.KEY_CALIBRATION_CAPTURE and count:
                break
        return 0 if count >= args.samples else 1
    finally:
        if tracker is not None:
            tracker.close()
        if cam is not None:
            cam.release()
        cv2.destroyAllWindows()


def drawings_command(args):
    db = GestureLog()
    try:
        for drawing in db.recent_drawings(limit=args.limit):
            print(json.dumps(drawing, ensure_ascii=False))
    finally:
        db.close()
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="مدیریت AirMouse")
    subparsers = parser.add_subparsers(dest="section", required=True)

    profiles = subparsers.add_parser("profiles", help="مدیریت پروفایل‌ها")
    profile_actions = profiles.add_subparsers(dest="action", required=True)
    profile_actions.add_parser("list")
    show = profile_actions.add_parser("show")
    show.add_argument("name")
    set_command = profile_actions.add_parser("set")
    set_command.add_argument("name")
    set_command.add_argument("key")
    set_command.add_argument("value")
    delete = profile_actions.add_parser("delete")
    delete.add_argument("name")

    gestures = subparsers.add_parser("gestures", help="یادگیری ژست‌های سفارشی")
    gesture_actions = gestures.add_subparsers(dest="action", required=True)
    gesture_actions.add_parser("list")
    delete_gesture = gesture_actions.add_parser("delete")
    delete_gesture.add_argument("name")
    record = gesture_actions.add_parser("record")
    record.add_argument("name")
    record.add_argument("action", choices=sorted(ShortcutController.ACTIONS))
    record.add_argument("--samples", type=int, default=config.CUSTOM_GESTURE_SAMPLES)
    record.add_argument("--interval", type=float, default=0.25)

    drawings = subparsers.add_parser("drawings", help="نمایش نقاشی‌های ذخیره‌شده")
    drawings.add_argument("--limit", type=int, default=10)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.section == "profiles":
        return profiles_command(args)
    if args.section == "gestures":
        return gestures_command(args)
    if args.section == "drawings":
        return drawings_command(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
