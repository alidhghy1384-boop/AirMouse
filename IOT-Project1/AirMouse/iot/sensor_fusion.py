"""فیلتر Kalman و ترکیب حرکت دوربین با لرزش IMU.

این ماژول ناوبری اینرسی کامل نیست؛ شتاب/چرخش گوشی و تغییر سرعت نشانگر
دوربین را برای افزایش محافظه‌کاری فیلتر نشانگر به کار می‌برد.
"""
import math
import threading
import time

import config


class Kalman1D:
    """فیلتر Kalman یک‌بعدی برای صاف‌سازی یک سیگنال."""

    def __init__(self, q=None, r=None, initial=0.0):
        self.q = max(0.0, float(q if q is not None else config.KALMAN_PROCESS_NOISE))
        self.r = max(1e-9, float(r if r is not None else config.KALMAN_MEASUREMENT_NOISE))
        self.x = float(initial)
        self.p = 1.0
        self.k = 0.0
        self.initialized = False

    def update(self, measurement):
        measurement = float(measurement)
        if not math.isfinite(measurement):
            raise ValueError("مقدار Kalman باید finite باشد")
        if not self.initialized:
            self.x = measurement
            self.initialized = True
            return self.x
        self.p += self.q
        self.k = self.p / (self.p + self.r)
        self.x += self.k * (measurement - self.x)
        self.p *= 1.0 - self.k
        return self.x

    def reset(self, value=0.0):
        self.x = float(value)
        self.p = 1.0
        self.k = 0.0
        self.initialized = False


class PointerSmoother:
    """صاف‌سازی مختصات x و y نشانگر با دو فیلتر Kalman."""

    def __init__(self):
        self.kx = Kalman1D()
        self.ky = Kalman1D()

    def update(self, x, y):
        return self.kx.update(x), self.ky.update(y)

    def set_noise(self, r):
        noise = max(1e-9, float(r))
        self.kx.r = noise
        self.ky.r = noise

    def reset(self):
        self.kx.reset()
        self.ky.reset()


class ImuBuffer:
    """نگهداری نمونه‌های اخیر IMU و تخمین پراکندگی لرزش."""

    def __init__(self, window=0.5):
        self.window = float(window)
        self.samples = []
        self.last = None
        self._lock = threading.Lock()

    def push(self, ax, ay, az, gx=0.0, gy=0.0, gz=0.0):
        values = tuple(float(v) for v in (ax, ay, az, gx, gy, gz))
        if not all(math.isfinite(v) for v in values):
            return
        ts = time.monotonic()
        with self._lock:
            self.samples.append((ts, *values))
            self.last = values
            cutoff = ts - self.window
            self.samples = [s for s in self.samples if s[0] >= cutoff]

    def shake(self):
        """لرزش نرمال‌شده در بازه [0, 1] بر اساس پراکندگی شتاب و چرخش."""
        with self._lock:
            samples = list(self.samples)
        if len(samples) < 2:
            return 0.0
        accel_vars = [_var([s[i] for s in samples]) for i in (1, 2, 3)]
        gyro_vars = [_var([s[i] for s in samples]) for i in (4, 5, 6)]
        acceleration = math.sqrt(sum(accel_vars) / 3.0)
        rotation = math.sqrt(sum(gyro_vars) / 3.0)
        return min(1.0, acceleration * 0.15 + rotation * 0.05)

    def has_data(self):
        with self._lock:
            return self.last is not None

    def reset(self):
        with self._lock:
            self.samples = []
            self.last = None


class CameraMotionEstimator:
    """تخمین لرزش از تغییرات سرعت نشانگر در مختصات نرمال‌شده."""

    def __init__(self, window=None, reference_speed=None):
        self.window = float(window or getattr(config, "CAMERA_MOTION_WINDOW", 0.5))
        self.reference_speed = max(
            1e-6, float(reference_speed or getattr(config, "CAMERA_SHAKE_REFERENCE", 1.5))
        )
        self.samples = []
        self.last = None
        self._lock = threading.Lock()

    def push(self, x, y, timestamp=None):
        x, y = float(x), float(y)
        if not (math.isfinite(x) and math.isfinite(y)):
            return
        ts = time.monotonic() if timestamp is None else float(timestamp)
        with self._lock:
            self.samples.append((ts, x, y))
            self.last = (x, y)
            cutoff = ts - self.window
            self.samples = [sample for sample in self.samples if sample[0] >= cutoff]

    def shake(self):
        with self._lock:
            samples = list(self.samples)
        if len(samples) < 3:
            return 0.0
        velocities = []
        for previous, current in zip(samples, samples[1:]):
            dt = current[0] - previous[0]
            if dt <= 1e-6:
                continue
            velocities.append(((current[1] - previous[1]) / dt,
                               (current[2] - previous[2]) / dt))
        if len(velocities) < 2:
            return 0.0
        mean_x = sum(v[0] for v in velocities) / len(velocities)
        mean_y = sum(v[1] for v in velocities) / len(velocities)
        variance_x = sum((v[0] - mean_x) ** 2 for v in velocities) / len(velocities)
        variance_y = sum((v[1] - mean_y) ** 2 for v in velocities) / len(velocities)
        jitter = math.sqrt(variance_x + variance_y)
        return min(1.0, jitter / self.reference_speed)

    def has_data(self):
        with self._lock:
            return self.last is not None

    def reset(self):
        with self._lock:
            self.samples = []
            self.last = None


def _var(values):
    if not values:
        return 0.0
    mean = sum(values) / len(values)
    return sum((value - mean) ** 2 for value in values) / len(values)


class SensorFusion:
    """فیلتر نشانگر که نویز آن با لرزش دوربین و IMU تنظیم می‌شود."""

    def __init__(self, imu_weight=None, camera_weight=None):
        self.smoother = PointerSmoother()
        self.imu = ImuBuffer()
        self.camera = CameraMotionEstimator()
        self.imu_weight = max(
            0.0, float(imu_weight if imu_weight is not None else config.FUSION_IMU_WEIGHT)
        )
        self.camera_weight = max(
            0.0, float(camera_weight if camera_weight is not None
                       else getattr(config, "CAMERA_FUSION_WEIGHT", 0.35))
        )
        self.last_shake = {"camera": 0.0, "imu": 0.0, "combined": 0.0}
        self._lock = threading.Lock()

    def push_imu(self, ax, ay, az, gx=0.0, gy=0.0, gz=0.0):
        self.imu.push(ax, ay, az, gx, gy, gz)

    def push_camera(self, x, y, timestamp=None):
        """نقطه‌ی نرمال‌شده‌ی دست را برای تخمین لرزش دوربین می‌دهد."""
        self.camera.push(x, y, timestamp=timestamp)

    def update(self, x, y):
        """x و y مختصات absolute هدف روی صفحه هستند."""
        with self._lock:
            camera_shake = self.camera.shake() if self.camera.has_data() else 0.0
            imu_shake = self.imu.shake() if self.imu.has_data() else 0.0
            camera_component = camera_shake * self.camera_weight
            imu_component = imu_shake * self.imu_weight
            combined = min(1.0, max(camera_component, imu_component))
            noise = config.KALMAN_MEASUREMENT_NOISE + combined * 2.0
            self.last_shake = {
                "camera": round(camera_shake, 6),
                "imu": round(imu_shake, 6),
                "combined": round(combined, 6),
            }
            self.smoother.set_noise(noise)
            return self.smoother.update(x, y)

    def reset(self):
        with self._lock:
            self.smoother.reset()
            self.camera.reset()
            self.imu.reset()
            self.last_shake = {"camera": 0.0, "imu": 0.0, "combined": 0.0}
