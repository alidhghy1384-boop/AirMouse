import threading
import time

import cv2

import config


class Camera:
    """فریم‌ها را در یک ریسه جدا می‌خواند و فقط آخرین فریم را نگه می‌دارد (بدون دیلی)."""

    def __init__(self):
        self.cap = cv2.VideoCapture(config.CAMERA_SOURCE)
        if not self.cap.isOpened():
            print("دوربین باز نشد:", config.CAMERA_SOURCE)
        self.frame = None
        self.stamp = 0.0
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()

    def _reader(self):
        fails = 0
        while self.running:
            ok, f = self.cap.read()
            if ok:
                fails = 0
                with self.lock:
                    self.frame = f
                    self.stamp = time.time()
            else:
                fails += 1
                time.sleep(0.05)
                if fails >= 40:          # حدود ۲ ثانیه قطعی: دوباره وصل شو
                    self.cap.release()
                    self.cap = cv2.VideoCapture(config.CAMERA_SOURCE)
                    fails = 0

    def read(self):
        """آخرین فریم تازه (آینه‌ای). اگر دوربین قطع باشد None."""
        with self.lock:
            if self.frame is None or time.time() - self.stamp > config.FRAME_TIMEOUT:
                return None
            f = self.frame.copy()
        return cv2.flip(f, 1)

    def release(self):
        self.running = False
        self.thread.join(timeout=1)
        self.cap.release()
