"""کالیبراسیون و پروفایل مختصات دست به صفحه.

نقاط ورودی و خروجی نرمال‌شده در بازه [0, 1] هستند. تبدیل هر محور با
رگرسیون خطی محاسبه می‌شود و در پروفایل کاربر ذخیره می‌شود.
"""
import json
from pathlib import Path


class Calibrator:
    def __init__(self):
        self.samples = []
        self.transform = None

    def add_sample(self, hand_point, screen_point):
        """یک جفت مرجع (x، y) از دست و صفحه اضافه می‌کند."""
        hand = self._point(hand_point)
        screen = self._point(screen_point)
        self.samples.append((hand, screen))
        self.transform = None
        return self

    @staticmethod
    def _point(point):
        if len(point) != 2:
            raise ValueError("نقطه باید دو مختصه داشته باشد")
        x, y = float(point[0]), float(point[1])
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError("مختصات نرمال‌شده باید بین 0 و 1 باشند")
        return x, y

    @staticmethod
    def _fit(source, target):
        """رگرسیون خطی target = scale * source + offset."""
        n = len(source)
        mean_x = sum(source) / n
        mean_y = sum(target) / n
        denominator = sum((x - mean_x) ** 2 for x in source)
        if denominator < 1e-12:
            return 1.0, mean_y - mean_x
        scale = sum(
            (x - mean_x) * (y - mean_y) for x, y in zip(source, target)
        ) / denominator
        return scale, mean_y - scale * mean_x

    def finish(self):
        if len(self.samples) < 2:
            raise ValueError("برای کالیبراسیون حداقل دو نقطه مرجع نیاز است")
        hand_x = [sample[0][0] for sample in self.samples]
        hand_y = [sample[0][1] for sample in self.samples]
        screen_x = [sample[1][0] for sample in self.samples]
        screen_y = [sample[1][1] for sample in self.samples]
        scale_x, offset_x = self._fit(hand_x, screen_x)
        scale_y, offset_y = self._fit(hand_y, screen_y)
        self.transform = {
            "scale_x": scale_x, "offset_x": offset_x,
            "scale_y": scale_y, "offset_y": offset_y,
        }
        return self.transform

    def apply(self, point, clamp=True):
        if self.transform is None:
            self.finish()
        x, y = self._point(point)
        t = self.transform
        transformed = (
            t["scale_x"] * x + t["offset_x"],
            t["scale_y"] * y + t["offset_y"],
        )
        if clamp:
            transformed = tuple(min(1.0, max(0.0, value)) for value in transformed)
        return transformed

    def to_dict(self):
        """داده‌ی قابل ذخیره در پروفایل SQLite."""
        if self.transform is None:
            self.finish()
        return {
            "transform": dict(self.transform),
            "samples": [[list(hand), list(screen)] for hand, screen in self.samples],
        }

    @classmethod
    def from_dict(cls, data):
        calibrator = cls()
        if not isinstance(data, dict):
            raise ValueError("داده‌ی کالیبراسیون باید یک شیء باشد")
        calibrator.samples = [
            (tuple(float(v) for v in sample[0]), tuple(float(v) for v in sample[1]))
            for sample in data.get("samples", [])
        ]
        transform = data.get("transform")
        if transform is not None:
            required = ("scale_x", "offset_x", "scale_y", "offset_y")
            if not all(key in transform for key in required):
                raise ValueError("تبدیل کالیبراسیون ناقص است")
            calibrator.transform = {key: float(transform[key]) for key in required}
        elif calibrator.samples:
            calibrator.finish()
        return calibrator

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)


class CalibrationSession:
    """جلسه‌ی چندنقطه‌ای کالیبراسیون برای استفاده در حلقه‌ی دوربین.

    کاربر با کلید C جلسه را شروع می‌کند و با Space در هر هدف مرجع، نقطه‌ی
    دست فعلی را ثبت می‌کند. پس از آخرین هدف، تبدیل محاسبه و آماده‌ی ذخیره
    در پروفایل می‌شود.
    """

    DEFAULT_REFERENCE_POINTS = ((0.2, 0.2), (0.5, 0.5), (0.8, 0.8))

    def __init__(self, calibrator=None, reference_points=None):
        self.calibrator = calibrator if calibrator is not None else Calibrator()
        self.reference_points = tuple(
            self.calibrator._point(point)
            for point in (reference_points or self.DEFAULT_REFERENCE_POINTS)
        )
        if len(self.reference_points) < 2:
            raise ValueError("جلسه‌ی کالیبراسیون حداقل دو هدف نیاز دارد")
        self.active = False
        self.index = 0
        self._previous = None

    @property
    def current_target(self):
        if not self.active or self.index >= len(self.reference_points):
            return None
        return self.reference_points[self.index]

    @property
    def progress(self):
        return self.index, len(self.reference_points)

    def start(self):
        self._previous = (
            list(self.calibrator.samples),
            dict(self.calibrator.transform) if self.calibrator.transform else None,
        )
        self.calibrator.samples = []
        self.calibrator.transform = None
        self.index = 0
        self.active = True
        return self.current_target

    def capture(self, hand_point):
        target = self.current_target
        if target is None:
            raise RuntimeError("جلسه‌ی کالیبراسیون فعال نیست")
        self.calibrator.add_sample(hand_point, target)
        self.index += 1
        complete = self.index >= len(self.reference_points)
        if complete:
            self.calibrator.finish()
            self.active = False
        return {
            "target": target,
            "index": self.index,
            "total": len(self.reference_points),
            "complete": complete,
        }

    def cancel(self):
        if self._previous is not None:
            samples, transform = self._previous
            self.calibrator.samples = samples
            self.calibrator.transform = transform
        self._previous = None
        self.active = False
        self.index = 0
