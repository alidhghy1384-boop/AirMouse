from types import SimpleNamespace

import numpy as np

from core.hand_tracker import HandTracker


class FakeHands:
    def __init__(self, result):
        self.result = result

    def process(self, frame):
        return self.result


def tracker_with_result(result):
    tracker = HandTracker.__new__(HandTracker)
    tracker.hands = FakeHands(result)
    tracker.last_handedness = "Unknown"
    tracker.last_score = 0.0
    return tracker


def result_with_landmarks(points):
    return SimpleNamespace(
        multi_hand_landmarks=[SimpleNamespace(landmark=points)],
        multi_handedness=[SimpleNamespace(categories=[
            SimpleNamespace(category_name="Right", score=.93)
        ])],
    )


def test_hand_detection_preserves_handedness_and_accepts_2d_points():
    points = [SimpleNamespace(x=.5, y=.5) for _ in range(21)]
    tracker = tracker_with_result(result_with_landmarks(points))
    detection = tracker.find(np.zeros((20, 20, 3), dtype=np.uint8))
    assert detection is not None
    assert detection.handedness == "Right"
    assert detection.score == .93
    assert len(detection.landmark) == 21


def test_incomplete_hand_is_rejected():
    tracker = tracker_with_result(result_with_landmarks([]))
    assert tracker.find(np.zeros((20, 20, 3), dtype=np.uint8)) is None
