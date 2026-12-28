import math

import config


def _dist(p, a, b):
    return math.hypot(p[a].x - p[b].x, p[a].y - p[b].y)


def _up(p, tip, pip):
    # انگشت باز است اگر نوکش از مفصل میانی دورتر از مچ باشد
    return _dist(p, tip, 0) > _dist(p, pip, 0)


class GestureDetector:
    def __init__(self):
        self.left_down = False
        self.right_down = False
        self.dragging = False
        self.prev_y = None
        self.mode = "MOVE"      # حالت تأییدشده
        self._cand = "MOVE"     # حالت کاندید
        self._cand_n = 0

    def lost(self):
        """وقتی دست از تصویر خارج شد."""
        events = ["drag_end"] if self.dragging else []
        self.dragging = False
        self.left_down = self.right_down = False
        self.prev_y = None
        self.mode = self._cand = "MOVE"
        self._cand_n = 0
        return events

    def _stable(self, raw):
        """حالت جدید باید چند فریم پشت‌سرهم دیده بشه (جلوگیری از پرش و کلیک اتفاقی)."""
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
        p = hand.landmark
        size = _dist(p, 0, 9) or 1e-6
        idx, mid = _up(p, 8, 6), _up(p, 12, 10)
        ring, pnk = _up(p, 16, 14), _up(p, 20, 18)

        if not (idx or mid or ring or pnk):
            raw = "DRAG"                        # مشت
        elif idx and mid and not ring and not pnk:
            raw = "SCROLL"                      # دو انگشت (V)
        else:
            raw = "MOVE"
        mode = self._stable(raw)

        events, scroll = [], 0

        # درگ
        if mode == "DRAG" and not self.dragging:
            events.append("drag_start")
        elif mode != "DRAG" and self.dragging:
            events.append("drag_end")
        self.dragging = (mode == "DRAG")

        # اسکرول
        if mode == "SCROLL":
            y = (p[8].y + p[12].y) / 2
            if self.prev_y is not None:
                dy = (self.prev_y - y) / size
                if abs(dy) > config.SCROLL_DEADZONE:
                    scroll = int(dy * config.SCROLL_SPEED)
            self.prev_y = y
        else:
            self.prev_y = None

        # کلیک‌ها فقط وقتی حالت پایدارِ MOVE است (نه وسط عوض شدن حالت)
        if mode == "MOVE" and raw == "MOVE":
            left = _dist(p, 4, 8) / size < config.CLICK_THRESHOLD
            if left and not self.left_down:
                events.append("left_click")
            self.left_down = left

            right = _dist(p, 4, 12) / size < config.CLICK_THRESHOLD
            if right and not self.right_down:
                events.append("right_click")
            self.right_down = right
        elif mode != "MOVE":
            self.left_down = self.right_down = False

        return {"mode": mode, "pointer": (p[5].x, p[5].y),
                "events": events, "scroll": scroll}
