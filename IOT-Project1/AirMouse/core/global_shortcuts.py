"""میانبرهای سراسری بدون وابستگی به فوکوس پنجره‌ی OpenCV.

این کلاس تنها وضعیت کلیدها را با ``keyboard.is_pressed`` می‌خواند و hook
سراسری نصب نمی‌کند. وقتی کاربر یک ترکیب را کامل فشار داد و سپس همه‌ی کلیدهای
آن را رها کرد، hotkey مقصد (مثلا Ctrl+C) ارسال می‌شود. به همین دلیل حروف
اصلاح‌گر ترکیبی هنگام ارسال hotkey جدید نگه داشته نمی‌شوند.
"""
import logging
import threading

import config

logger = logging.getLogger("airmouse.global_shortcuts")


class GlobalShortcutController:
    # action -> کلیدهایی که باید هم‌زمان فشار داده شوند
    BINDINGS = {
        "copy": ("ctrl", "alt", "c"),
        "paste": ("ctrl", "alt", "v"),
        "cut": ("ctrl", "alt", "x"),
        "undo": ("ctrl", "alt", "z"),
        "redo": ("ctrl", "alt", "y"),
        "save": ("ctrl", "alt", "s"),
    }

    def __init__(self, shortcuts, keyboard_module=None, poll_interval=None):
        self.shortcuts = shortcuts
        self._keyboard = keyboard_module
        self.poll_interval = float(
            poll_interval if poll_interval is not None
            else config.GLOBAL_SHORTCUT_POLL_INTERVAL
        )
        self._active = set()
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _load_keyboard(self):
        if self._keyboard is None:
            try:
                import keyboard
            except Exception as exc:
                raise RuntimeError(f"keyboard package is unavailable: {exc}") from exc
            self._keyboard = keyboard
        return self._keyboard

    def start(self):
        """شروع پایش؛ در صورت نبود dependency، برنامه‌ی اصلی متوقف نمی‌شود."""
        if not config.GLOBAL_SHORTCUTS_ENABLED:
            return False
        try:
            self._load_keyboard()
        except Exception as exc:
            logger.warning("میانبرهای سراسری غیرفعال: %s", exc)
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="airmouse-global-shortcuts", daemon=True
        )
        self._thread.start()
        logger.info("میانبرهای سراسری فعال هستند: Ctrl+Alt+C/V/X/Z/Y/S")
        return True

    def _run(self):
        while not self._stop.is_set():
            try:
                self._poll_once()
            except Exception as exc:
                # اگر سیستم عامل دسترسی ورودی ندهد، حلقه‌ی دوربین را متوقف نمی‌کنیم.
                logger.warning("پایش میانبر سراسری متوقف شد: %s", exc)
                return
            self._stop.wait(self.poll_interval)

    def _poll_once(self):
        """یک مرحله‌ی پایش؛ جدا از thread برای تست deterministic."""
        keyboard = self._load_keyboard()
        for action, keys in self.BINDINGS.items():
            states = [bool(keyboard.is_pressed(key)) for key in keys]
            if all(states):
                self._active.add(action)
            elif action in self._active and not any(states):
                # منتظر می‌مانیم همه‌ی اصلاح‌گرها رها شوند تا hotkey تمیز ارسال شود.
                self._active.discard(action)
                try:
                    if not self.shortcuts.execute(action):
                        logger.warning("ارسال میانبر ناموفق بود: %s", action)
                except Exception:
                    logger.exception("خطا در اجرای میانبر سراسری: %s", action)

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
            self._thread = None
        with self._lock:
            self._active.clear()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.stop()
