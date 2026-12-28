"""نقاشی در هوا با مسیر نرمال‌شده‌ی دست و ذخیره در SQLite."""
import math

import cv2
import numpy as np

from database.db import GestureLog


class AirDrawer:
    def __init__(self, db=None, db_path=None, profile="default", enabled=False,
                 min_distance=0.008, max_strokes=8):
        self._owns_db = db is None
        self.db = db if db is not None else GestureLog(db_path)
        self.profile = str(profile)
        self.enabled = bool(enabled)
        self.min_distance = float(min_distance)
        self.max_strokes = max(1, int(max_strokes))
        self.points = []
        self.strokes = []

    def toggle(self):
        self.enabled = not self.enabled
        if self.enabled:
            self.points = []
        else:
            self.stop()
        return self.enabled

    def start(self):
        self.enabled = True
        self.points = []

    @staticmethod
    def _point(point):
        x = min(1.0, max(0.0, float(point[0])))
        y = min(1.0, max(0.0, float(point[1])))
        return x, y

    def add_point(self, point):
        if not self.enabled or point is None:
            return False
        point = self._point(point)
        if self.points:
            distance = math.hypot(point[0] - self.points[-1][0],
                                  point[1] - self.points[-1][1])
            if distance < self.min_distance:
                return False
        self.points.append(point)
        return True

    def stop(self):
        """آخرین مسیر را ذخیره و آماده‌ی مسیر بعدی می‌کند."""
        if len(self.points) < 2:
            self.points = []
            return None
        stroke = list(self.points)
        drawing_id = self.db.add_drawing(stroke, profile=self.profile)
        self.points = []
        self.strokes.append(stroke)
        self.strokes = self.strokes[-self.max_strokes:]
        return drawing_id

    def lost(self):
        # قطع شدن دست نباید مسیر نیمه‌کاره را از بین ببرد.
        return self.stop()

    def clear(self):
        self.points = []
        self.strokes = []

    @staticmethod
    def _pixels(stroke, width, height):
        return np.asarray(
            [(int(x * (width - 1)), int(y * (height - 1))) for x, y in stroke],
            dtype=np.int32,
        ).reshape((-1, 1, 2))

    def draw(self, frame):
        height, width = frame.shape[:2]
        for stroke in self.strokes:
            if len(stroke) > 1:
                cv2.polylines(frame, [self._pixels(stroke, width, height)], False,
                              (255, 180, 0), 2, cv2.LINE_AA)
        if len(self.points) > 1:
            cv2.polylines(frame, [self._pixels(self.points, width, height)], False,
                          (0, 255, 255), 3, cv2.LINE_AA)
        if self.points:
            point = self._pixels(self.points[-1:], width, height)[0, 0]
            cv2.circle(frame, tuple(point), 5, (255, 255, 255), -1, cv2.LINE_AA)
        return frame

    def close(self):
        self.stop()
        self.enabled = False
        if self._owns_db:
            self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
