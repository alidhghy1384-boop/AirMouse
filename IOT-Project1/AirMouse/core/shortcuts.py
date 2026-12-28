"""اجرای میانبرهای کیبورد برای ژست‌های سفارشی."""
import logging

try:
    import pyautogui
except Exception:  # تست‌های غیرگرافیکی و سیستم بدون DISPLAY
    pyautogui = None

logger = logging.getLogger("airmouse.shortcuts")


class ShortcutController:
    ACTIONS = {
        "copy": ("ctrl", "c"),
        "paste": ("ctrl", "v"),
        "cut": ("ctrl", "x"),
        "undo": ("ctrl", "z"),
        "redo": ("ctrl", "y"),
        "save": ("ctrl", "s"),
    }

    def __init__(self, backend=None):
        self.backend = backend if backend is not None else pyautogui

    def execute(self, action):
        action = str(action).lower()
        if action not in self.ACTIONS:
            raise ValueError(f"میانبر ناشناخته: {action}")
        if self.backend is None or not hasattr(self.backend, "hotkey"):
            logger.warning("بک‌اند کیبورد برای میانبر %s در دسترس نیست", action)
            return False
        self.backend.hotkey(*self.ACTIONS[action])
        return True
