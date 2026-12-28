"""تشخیص پایدار ژست‌های دست از لندمارک‌های MediaPipe.

برخلاف روش قدیم که فقط فاصله از مچ را می‌سنجید، اینجا زاویه‌ی مفصل میانی
هر انگشت هم بررسی می‌شود. بنابراین چرخیدن دست یا قرار گرفتن کف دست در جهت‌های
مختلف، باز/بسته بودن انگشت را به‌درستی تغییر نمی‌دهد.

حالت‌ها: MOVE، DRAG (مشت)، SCROLL (دو انگشت)، PINCH_LEFT و PINCH_RIGHT.
کلیک نیشگون هنگام **رها شدن** نیشگون ارسال می‌شود تا نیشگون‌های گذرا کلیک نسازند.
"""
import math
import time

import config


def _points(hand):
    points = hand.landmark if hasattr(hand, "landmark") else hand
    if len(points) < 21:
        raise ValueError("برای تشخیص ژست حداقل ۲۱ لندمارک لازم است")
    return points


def _dist(points, a, b):
    return math.hypot(points[a].x - points[b].x, points[a].y - points[b].y)


def _angle(a, b, c):
    """زاویه‌ی abc به درجه؛ از z در صورت موجود بودن استفاده می‌کند."""
    first = (
        a.x - b.x, a.y - b.y, getattr(a, "z", 0.0) - getattr(b, "z", 0.0)
    )
    second = (
        c.x - b.x, c.y - b.y, getattr(c, "z", 0.0) - getattr(b, "z", 0.0)
    )
    denominator = math.hypot(*first) * math.hypot(*second)
    if denominator < 1e-12:
        return None
    cosine = sum(x * y for x, y in zip(first, second)) / denominator
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def _up(points, tip, pip):
    """سازگاری با API قدیمی؛ برای ژست اصلی از زاویه استفاده می‌شود."""
    return _dist(points, tip, 0) > _dist(points, pip, 0)


def _finger_extended(points, mcp, pip, tip):
    angle = _angle(points[mcp], points[pip], points[tip])
    if angle is not None:
        return angle >= config.FINGER_STRAIGHT_ANGLE
    # در داده‌های بسیار فشرده/مصنوع که زاویه تعریف نمی‌شود، fallback قدیم.
    return _dist(points, tip, 0) > _dist(points, pip, 0) * 1.08


def _thumb_extended(points):
    angle = _angle(points[1], points[2], points[4])
    if angle is not None:
        return angle >= 120
    return _dist(points, 4, 0) > _dist(points, 2, 0) * 1.08


class GestureDetector:
    def __init__(self):
        self.left_down = False       # نیشگون چپ در حال نگه‌داشته‌شدن
        self.right_down = False      # نیشگون راست در حال نگه‌داشته‌شدن
        self.dragging = False
        self.prev_y = None
        self.prev_x = None
        self.mode = "MOVE"
        self._cand = "MOVE"
        self._cand_n = 0
        self._pending_left_click = None

    def _flush_pending(self, events):
        if self._pending_left_click is not None:
            events.append("left_click")
            self._pending_left_click = None

    def _expire_pending(self, events):
        if self._pending_left_click is None:
            return
        elapsed = time.monotonic() - self._pending_left_click
        if elapsed * 1000 >= config.DOUBLE_CLICK_MS:
            self._flush_pending(events)

    def _register_left_click(self, events):
        """کلیک تک/دابل را پس از رها شدن نیشگون ثبت می‌کند."""
        now = time.monotonic()
        if self._pending_left_click is not None:
            elapsed_ms = (now - self._pending_left_click) * 1000
            if elapsed_ms < config.DOUBLE_CLICK_MS:
                events.append("double_click")
                self._pending_left_click = None
                return
            self._flush_pending(events)
        self._pending_left_click = now

    def flush(self):
        """کلیک معلق را هنگام خروج فوری انجام می‌دهد."""
        events = []
        self._flush_pending(events)
        return events

    def lost(self):
        """قطع دست؛ درگ را ایمن رها می‌کند و کلیک ناقص نمی‌سازد."""
        events = []
        self._flush_pending(events)
        if self.dragging:
            events.append("drag_end")
        self.dragging = False
        self.left_down = self.right_down = False
        self.prev_y = self.prev_x = None
        self.mode = self._cand = "MOVE"
        self._cand_n = 0
        return events

    def cancel_pending_click(self):
        self._pending_left_click = None

    def cancel_for_shortcut(self):
        """قبل از hotkey، درگ باز را آزاد و حالت ژست را ریست می‌کند."""
        events = ["drag_end"] if self.dragging else []
        self.reset()
        return events

    def reset(self):
        """بازنشانی حالت بدون تولید رویداد؛ برای تغییر حالت‌های مدیریتی."""
        self.left_down = self.right_down = False
        self.dragging = False
        self.prev_y = self.prev_x = None
        self.mode = self._cand = "MOVE"
        self._cand_n = 0
        self._pending_left_click = None

    def _stable(self, raw):
        if raw == self.mode:
            self._cand_n = 0
        else:
            if raw == self._cand:
                self._cand_n += 1
            else:
                self._cand, self._cand_n = raw, 1
            if self._cand_n >= config.MODE_STABLE_FRAMES:
                self.mode, self._cand_n = raw, 0
        return self.mode

    def _classify(self, points):
        size = max(_dist(points, 0, 9), _dist(points, 0, 5), 1e-6)
        left_pinch_distance = _dist(points, 4, 8) / size
        right_pinch_distance = _dist(points, 4, 12) / size
        # در مشت، نوک شست ممکن است به نوک اشاره نزدیک شود؛ reach از مچ
        # کمک می‌کند آن حالت به‌عنوان نیشگون کلیک نشود.
        index_reach = _dist(points, 8, 0) / size
        middle_reach = _dist(points, 12, 0) / size
        left_pinch = (
            left_pinch_distance < config.CLICK_THRESHOLD
            and index_reach >= config.PINCH_MIN_REACH
        )
        right_pinch = (
            not left_pinch and right_pinch_distance < config.CLICK_THRESHOLD
            and middle_reach >= config.PINCH_MIN_REACH
        )

        fingers = {
            "thumb": _thumb_extended(points),
            "index": _finger_extended(points, 5, 6, 8),
            "middle": _finger_extended(points, 9, 10, 12),
            "ring": _finger_extended(points, 13, 14, 16),
            "pinky": _finger_extended(points, 17, 18, 20),
        }
        if left_pinch:
            raw = "PINCH_LEFT"
        elif right_pinch:
            raw = "PINCH_RIGHT"
        elif not any(fingers[name] for name in ("index", "middle", "ring", "pinky")):
            raw = "DRAG"
        elif (
            fingers["index"] and fingers["middle"]
            and not fingers["ring"] and not fingers["pinky"]
        ):
            raw = "SCROLL"
        else:
            raw = "MOVE"
        return raw, fingers, size, left_pinch_distance, left_pinch or right_pinch

    def detect(self, hand):
        points = _points(hand)
        raw, fingers, size, pinch_dist, pinch = self._classify(points)
        mode = self._stable(raw)

        events, scroll, scroll_x = [], 0, 0
        self._expire_pending(events)
        # رها شدن نیشگون، نه ورود به آن، رویداد کلیک را تولید می‌کند.
        if self.left_down and mode != "PINCH_LEFT":
            self.left_down = False
            self._register_left_click(events)
        if self.right_down and mode != "PINCH_RIGHT":
            self.right_down = False
            self._flush_pending(events)
            events.append("right_click")
        if mode == "PINCH_LEFT":
            self.left_down = True
        elif mode != "PINCH_LEFT":
            self.left_down = False
        if mode == "PINCH_RIGHT":
            self.right_down = True
        elif mode != "PINCH_RIGHT":
            self.right_down = False

        # اگر کلیک معلق همزمان با ورود به درگ/اسکرول آزاد شود، ابتدا کلیک
        # ثبت می‌شود؛ بین دو نیشگون در حالت MOVE برای دابل‌کلیک نگه می‌ماند.
        if mode in ("DRAG", "SCROLL"):
            self._flush_pending(events)

        if mode == "DRAG" and not self.dragging:
            events.append("drag_start")
        elif mode != "DRAG" and self.dragging:
            events.append("drag_end")
        self.dragging = mode == "DRAG"

        if mode == "SCROLL" and raw == "SCROLL":
            y = (points[8].y + points[12].y) / 2
            x = (points[8].x + points[12].x) / 2
            if self.prev_y is not None:
                dy = (self.prev_y - y) / size
                if abs(dy) > config.SCROLL_DEADZONE:
                    scroll = int(dy * config.SCROLL_SPEED)
            if self.prev_x is not None:
                dx = (x - self.prev_x) / size
                if abs(dx) > config.SCROLL_DEADZONE:
                    scroll_x = int(dx * config.SCROLL_SPEED)
            self.prev_y, self.prev_x = y, x
        else:
            self.prev_y = self.prev_x = None

        pointer_index = config.POINTER_LANDMARK
        if not 0 <= pointer_index < len(points):
            pointer_index = 8
        return {
            "mode": mode,
            "raw_mode": raw,
            "pointer": (points[pointer_index].x, points[pointer_index].y),
            "events": events,
            "scroll": scroll,
            "scroll_x": scroll_x,
            "pinch": pinch,
            "pinch_dist": pinch_dist,
            "hand_size": size,
            "handedness": getattr(hand, "handedness", "Unknown"),
            "fingers": fingers,
        }
