"""نشانگر نئونی سبک با OpenCV."""
from collections import deque

import cv2


class NeonCursor:
    def __init__(self, enabled=True, trail_length=12):
        self.enabled = bool(enabled)
        self.trail = deque(maxlen=max(1, int(trail_length)))

    def toggle(self):
        self.enabled = not self.enabled
        if not self.enabled:
            self.trail.clear()
        return self.enabled

    def reset(self):
        self.trail.clear()

    @staticmethod
    def _pixel(point, width, height):
        x = min(1.0, max(0.0, float(point[0])))
        y = min(1.0, max(0.0, float(point[1])))
        return int(x * (width - 1)), int(y * (height - 1))

    def draw(self, frame, pointer):
        """نشانگر و رد آن را روی فریم رسم می‌کند."""
        if not self.enabled or pointer is None:
            return frame
        height, width = frame.shape[:2]
        point = self._pixel(pointer, width, height)
        self.trail.append(point)

        overlay = frame.copy()
        for index in range(1, len(self.trail)):
            alpha = index / max(1, len(self.trail) - 1)
            color = (0, int(80 + 150 * alpha), int(180 + 75 * alpha))
            cv2.line(overlay, self.trail[index - 1], self.trail[index], color, 2, cv2.LINE_AA)
        cv2.circle(overlay, point, 20, (0, 120, 255), -1, cv2.LINE_AA)
        cv2.circle(overlay, point, 12, (0, 220, 255), -1, cv2.LINE_AA)
        cv2.circle(overlay, point, 5, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.58, frame, 0.42, 0, frame)

        # مرکز و صلیب واضح روی هاله.
        cv2.circle(frame, point, 3, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.line(frame, (point[0] - 10, point[1]), (point[0] + 10, point[1]),
                 (0, 255, 255), 1, cv2.LINE_AA)
        cv2.line(frame, (point[0], point[1] - 10), (point[0], point[1] + 10),
                 (0, 255, 255), 1, cv2.LINE_AA)
        return frame
