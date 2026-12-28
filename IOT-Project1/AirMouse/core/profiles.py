"""مدیریت پروفایل‌های کاربر و کالیبراسیون هر پروفایل."""

from core.calibration import Calibrator
from database.db import GestureLog


class ProfileManager:
    """پروفایل‌ها در جدول profiles SQLite ذخیره می‌شوند.

    نام پروفایل فعال با AIRMOUSE_PROFILE انتخاب می‌شود. تنظیمات دلخواه هر
    پروفایل در ستون settings به صورت JSON نگهداری می‌شود.
    """

    def __init__(self, db=None, db_path=None):
        self._owns_db = db is None
        self.db = db if db is not None else GestureLog(db_path)

    def list(self):
        return self.db.list_profiles()

    def get(self, name):
        return self.db.get_profile(name)

    def save(self, name, settings):
        if not isinstance(settings, dict):
            raise ValueError("تنظیمات پروفایل باید یک دیکشنری باشد")
        return self.db.save_profile(name, settings)

    def update(self, name, **settings):
        profile = self.get(name)
        current = dict(profile["settings"]) if profile else {}
        current.update(settings)
        return self.save(name, current)

    def delete(self, name):
        return self.db.delete_profile(name)

    def load_calibrator(self, name):
        profile = self.get(name)
        data = profile["settings"].get("calibration") if profile else None
        return Calibrator.from_dict(data) if data else Calibrator()

    def save_calibrator(self, name, calibrator, extra_settings=None):
        profile = self.get(name)
        settings = dict(profile["settings"]) if profile else {}
        if extra_settings:
            settings.update(extra_settings)
        settings["calibration"] = calibrator.to_dict()
        return self.save(name, settings)

    def close(self):
        if self._owns_db:
            self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
