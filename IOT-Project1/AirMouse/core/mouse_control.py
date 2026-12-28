"""کنترل ماوس با PyAutoGUI و صاف‌سازی Kalman."""
try:
    import pyautogui
except Exception as exc:  # اجازه می‌دهد تست‌های غیرگرافیکی بدون DISPLAY اجرا شوند
    pyautogui = None
    _PYAUTOGUI_ERROR = exc
else:
    _PYAUTOGUI_ERROR = None

import numpy as np

import config
from iot.sensor_fusion import PointerSmoother


class MouseController:
    def __init__(self, smoother=None, fusion=None, backend=None):
        self.backend = backend if backend is not None else pyautogui
        if self.backend is None:
            raise RuntimeError(
                "PyAutoGUI در دسترس نیست؛ requirements.txt را نصب کنید "
                f"و محیط گرافیکی را فراهم کنید. خطای Import: {_PYAUTOGUI_ERROR}"
            )
        self.backend.FAILSAFE = False
        self.backend.PAUSE = 0
        self.sw, self.sh = self.backend.size()
        self.px, self.py = self.backend.position()
        self.smoother = smoother if smoother is not None else PointerSmoother()
        self.fusion = fusion
        self.use_smoothing = True

    def set_smoother(self, smoother):
        self.smoother = smoother
        self.fusion = None

    def set_fusion(self, fusion):
        self.fusion = fusion

    def _smooth(self, x, y):
        if not self.use_smoothing:
            return float(x), float(y)
        if self.fusion is not None:
            return self.fusion.update(x, y)
        return self.smoother.update(x, y)

    def move(self, nx, ny):
        """nx و ny مختصات نرمال‌شده دست در بازه [0, 1] هستند."""
        margin = config.MARGIN_RATIO
        tx = float(np.interp(nx, (margin, 1 - margin), (0, self.sw)))
        ty = float(np.interp(ny, (margin, 1 - margin), (0, self.sh)))
        self.px, self.py = self._smooth(tx, ty)
        self.backend.moveTo(self.px, self.py)

    def move_absolute(self, x, y):
        self.px, self.py = self._smooth(x, y)
        self.backend.moveTo(self.px, self.py)

    def scroll(self, amount, horizontal=False):
        amount = int(amount)
        if not amount:
            return
        if horizontal:
            try:
                self.backend.hscroll(amount)
            except (AttributeError, NotImplementedError):
                # برخی پلتفرم‌ها اسکرول افقی را پشتیبانی نمی‌کنند.
                pass
        else:
            self.backend.scroll(amount)

    def do(self, event):
        if event == "left_click":
            self.backend.click()
        elif event == "right_click":
            self.backend.rightClick()
        elif event == "double_click":
            if hasattr(self.backend, "doubleClick"):
                self.backend.doubleClick()
            else:
                self.backend.click()
                self.backend.click()
        elif event == "drag_start":
            self.backend.mouseDown()
        elif event == "drag_end":
            self.backend.mouseUp()
