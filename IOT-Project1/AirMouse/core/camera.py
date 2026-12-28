import cv2
import threading
import config


class Camera:
    def __init__(self):
        self.cap = cv2.VideoCapture(config.CAMERA_SOURCE)
        self.frame = None
        self.running = True
        self.lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while self.running:
            ok, f = self.cap.read()
            if ok:
                with self.lock:
                    self.frame = f

    def read(self):
        with self.lock:
            f = None if self.frame is None else self.frame.copy()
        return cv2.flip(f, 1) if f is not None else None

    def release(self):
        self.running = False
        self.cap.release()