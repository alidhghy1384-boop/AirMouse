import cv2
import mediapipe as mp


class HandTracker:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            max_num_hands=1,
            model_complexity=0,
            min_detection_confidence=0.7,
            min_tracking_confidence=0.6,
        )
        self.drawer = mp.solutions.drawing_utils
        self._closed = False

    def find(self, frame):
        res = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        return res.multi_hand_landmarks[0] if res.multi_hand_landmarks else None

    def draw(self, frame, hand):
        self.drawer.draw_landmarks(frame, hand, self.mp_hands.HAND_CONNECTIONS)

    def close(self):
        """آزادسازی منابع MediaPipe؛ فراخوانی چندباره ایمن است."""
        if self._closed:
            return
        self._closed = True
        self.hands.close()
