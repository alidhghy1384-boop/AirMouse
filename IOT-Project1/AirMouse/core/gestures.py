"""تشخیص ژست از لندمارک‌های دست MediaPipe.

حالت‌ها: MOVE (حرکت/کلیک)، DRAG (مشت)، SCROLL (دو انگشت).
ویژگی‌های افزوده: پایدارسازی حالت، دابل‌کلیک، اسکرول افقی و اطلاعات نیشگون.
"""
import math
import time

import config


def _dist(points, a, b):
    return math.hypot(points[a].x - points[b].x, points[a].y - points[b].y)


def _up(points, tip, pip):
    return _dist(points, tip, 0) > _dist(points, pip, 0)


class GestureDetector:
    def __init__(self):
        self.left_down = False
        self.right_down = False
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

    def flush(self):
        """کلیک معلق را هنگام خروج یا قطعی دست فوری انجام می‌دهد."""
        events = []
        self._flush_pending(events)
        return events

    def lost(self):
        """وقتی دست از تصویر خارج شد؛ درگ را ایمن رها می‌کند."""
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

    def detect(self, hand):
        points = hand.landmark
        size = _dist(points, 0, 9) or 1e-6
        idx = _up(points, 8, 6)
        mid = _up(points, 12, 10)
        ring = _up(points, 16, 14)
        pinky = _up(points, 20, 18)

        if not (idx or mid or ring or pinky):
            raw = "DRAG"
        elif idx and mid and not ring and not pinky:
            raw = "SCROLL"
        else:
            raw = "MOVE"
        mode = self._stable(raw)

        events, scroll, scroll_x = [], 0, 0
        self._expire_pending(events)
        if (mode != "MOVE" or raw != "MOVE") and self._pending_left_click is not None:
            # تغییر حالت قبل از timeout، کلیک معلق را به تأخیر نمی‌اندازد.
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

        if mode == "MOVE" and raw == "MOVE":
            left = _dist(points, 4, 8) / size < config.CLICK_THRESHOLD
            if left and not self.left_down:
                now = time.monotonic()
                if (
                    self._pending_left_click is not None
                    and (now - self._pending_left_click) * 1000 < config.DOUBLE_CLICK_MS
                ):
                    # کلیک اول هنوز اجرا نشده؛ حالا فقط دابل‌کلیک اجرا می‌شود.
                    events.append("double_click")
                    self._pending_left_click = None
                else:
                    self._expire_pending(events)
                    self._pending_left_click = now
            self.left_down = left

            right = _dist(points, 4, 12) / size < config.CLICK_THRESHOLD
            if right and not self.right_down:
                events.append("right_click")
            self.right_down = right
        else:
            self.left_down = self.right_down = False

        pointer_index = config.POINTER_LANDMARK
        if not 0 <= pointer_index < len(points):
            pointer_index = 8
        pinch_dist = _dist(points, 4, 8) / size
        return {
            "mode": mode,
            "raw_mode": raw,
            "pointer": (points[pointer_index].x, points[pointer_index].y),
            "events": events,
            "scroll": scroll,
            "scroll_x": scroll_x,
            "pinch": raw == "MOVE" and pinch_dist < config.PINCH_THRESHOLD,
            "pinch_dist": pinch_dist,
            "hand_size": size,
            "fingers": {
                "index": idx, "middle": mid, "ring": ring, "pinky": pinky,
            },
        }
