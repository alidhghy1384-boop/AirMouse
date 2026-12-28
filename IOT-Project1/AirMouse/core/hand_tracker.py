"""تشخیص دست با MediaPipe و نگه‌داشتن اطلاعات اعتماد تشخیص.

``HandDetection`` یک wrapper کوچک است تا handedness و score همراه لندمارک‌ها
به حلقه‌ی اصلی برسند؛ API قدیم یعنی ``hand.landmark`` نیز حفظ شده است.
"""
import math

import cv2
import mediapipe as mp

import config


class HandDetection:
    """لندمارک‌های یک دست به‌همراه اطلاعات کمکی تشخیص."""

    def __init__(self, landmarks, handedness="Unknown", score=0.0):
        # NormalizedLandmarkList و لیست ساده‌ی تست هر دو پذیرفته شوند.
        self.landmark = (
            list(landmarks.landmark) if hasattr(landmarks, "landmark") else list(landmarks)
        )
        self.handedness = str(handedness or "Unknown")
        self.score = float(score or 0.0)

    def __len__(self):
        return len(self.landmark)

    def __iter__(self):
        return iter(self.landmark)

    def __getitem__(self, index):
        return self.landmark[index]


class HandTracker:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            # مدل کامل‌تر برای تشخیص شکل انگشت‌ها مناسب‌تر است.
            model_complexity=config.HAND_MODEL_COMPLEXITY,
            min_detection_confidence=config.HAND_MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=config.HAND_MIN_TRACKING_CONFIDENCE,
        )
        self.drawer = mp.solutions.drawing_utils
        self.last_handedness = "Unknown"
        self.last_score = 0.0
        self._closed = False

    @staticmethod
    def _valid_landmarks(landmarks):
        if landmarks is None or len(landmarks) != 21:
            return False
        for point in landmarks:
            try:
                values = (
                    float(point.x), float(point.y), float(getattr(point, "z", 0.0))
                )
            except (AttributeError, TypeError, ValueError):
                return False
            if not all(math.isfinite(value) for value in values):
                return False
        return True

    @staticmethod
    def _handedness(result, index=0):
        """نام دست و اعتماد آن را از نتیجه‌ی نسخه‌های مختلف MediaPipe می‌خواند."""
        handedness_items = getattr(result, "multi_handedness", None) or []
        if index >= len(handedness_items):
            return "Unknown", 0.0
        categories = getattr(handedness_items[index], "categories", None) or []
        if not categories:
            return "Unknown", 0.0
        category = max(
            categories,
            key=lambda item: float(getattr(item, "score", 0.0) or 0.0),
        )
        return (
            str(getattr(category, "category_name", "Unknown")),
            float(getattr(category, "score", 0.0) or 0.0),
        )

    def find(self, frame):
        """دست معتبر برمی‌گرداند؛ در صورت نبود دست یا داده‌ی ناقص ``None``."""
        if frame is None:
            return None
        result = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        detections = getattr(result, "multi_hand_landmarks", None) or []
        if not detections:
            self.last_handedness = "Unknown"
            self.last_score = 0.0
            return None

        # max_num_hands=1 است؛ در نسخه‌های قدیمی که چند نتیجه برمی‌گردانند،
        # نتیجه با اعتماد handedness بیشتر انتخاب می‌شود.
        indexed = list(enumerate(detections))
        index, detection = max(
            indexed, key=lambda item: self._handedness(result, item[0])[1]
        )
        landmarks = list(getattr(detection, "landmark", detection))
        if not self._valid_landmarks(landmarks):
            self.last_handedness = "Unknown"
            self.last_score = 0.0
            return None
        handedness, score = self._handedness(result, index)
        self.last_handedness = handedness
        self.last_score = score
        return HandDetection(landmarks, handedness=handedness, score=score)

    def draw(self, frame, hand):
        self.drawer.draw_landmarks(
            frame, hand, self.mp_hands.HAND_CONNECTIONS
        )

    def close(self):
        """آزادسازی منابع MediaPipe؛ فراخوانی چندباره ایمن است."""
        if self._closed:
            return
        self._closed = True
        self.hands.close()
