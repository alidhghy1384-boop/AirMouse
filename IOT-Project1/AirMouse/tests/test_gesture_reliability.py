from types import SimpleNamespace as Point

from core.gestures import GestureDetector


def make_hand(kind="move"):
    """لندمارک‌های ساده اما آناتومیک برای تست منطق ژست، نه تست مدل MediaPipe."""
    points = [Point(x=.5, y=.9, z=0.0) for _ in range(21)]

    def set_point(index, x, y):
        points[index] = Point(x=x, y=y, z=0.0)

    set_point(0, .5, .9)
    for index, x, y in ((1, .4, .82), (2, .32, .75), (3, .25, .68), (4, .18, .6)):
        set_point(index, x, y)

    fingers = (
        (5, 6, 7, 8, .42, (.65, .5, .35, .2)),
        (9, 10, 11, 12, .5, (.62, .45, .3, .15)),
        (13, 14, 15, 16, .58, (.65, .5, .35, .2)),
        (17, 18, 19, 20, .65, (.7, .55, .4, .25)),
    )
    for mcp, pip, dip, tip, x, ys in fingers:
        for index, y in zip((mcp, pip, dip, tip), ys):
            set_point(index, x, y)

    def curl(mcp, pip, dip, tip, x, y):
        set_point(pip, x, y - .03)
        set_point(dip, x, y + .02)
        set_point(tip, x, y + .08)

    if kind in ("fist", "pinch_left", "pinch_right"):
        for mcp, pip, dip, tip, x, y in (
            (5, 6, 7, 8, .42, .65), (9, 10, 11, 12, .5, .62),
            (13, 14, 15, 16, .58, .65), (17, 18, 19, 20, .65, .7),
        ):
            curl(mcp, pip, dip, tip, x, y)

    if kind == "scroll":
        for values in ((13, 14, 15, 16, .58, .65), (17, 18, 19, 20, .65, .7)):
            curl(*values)
    elif kind == "pinch_left":
        # فقط اشاره باز است و نوک شست روی نوک آن قرار می‌گیرد.
        for index, y in zip((5, 6, 7, 8), (.65, .5, .35, .2)):
            set_point(index, .42, y)
        set_point(4, .42, .2)
    elif kind == "pinch_right":
        for index, y in zip((9, 10, 11, 12), (.62, .45, .3, .15)):
            set_point(index, .5, y)
        set_point(4, .5, .15)

    return Point(landmark=points)


def frames(detector, hand, count=3):
    result = None
    for _ in range(count):
        result = detector.detect(hand)
    return result


def test_joint_angles_distinguish_move_scroll_and_fist():
    detector = GestureDetector()
    assert frames(detector, make_hand("move"))["raw_mode"] == "MOVE"

    detector = GestureDetector()
    result = frames(detector, make_hand("scroll"))
    assert result["raw_mode"] == "SCROLL"
    assert result["mode"] == "SCROLL"
    assert not result["fingers"]["ring"]
    assert not result["fingers"]["pinky"]

    detector = GestureDetector()
    result = frames(detector, make_hand("fist"))
    assert result["mode"] == "DRAG"
    assert result["events"] == ["drag_start"]
    release_events = []
    for _ in range(3):
        release_events.extend(detector.detect(make_hand("move"))["events"])
    assert release_events == ["drag_end"]


def test_shortcut_cancellation_releases_drag_without_a_click():
    detector = GestureDetector()
    frames(detector, make_hand("fist"))
    assert detector.dragging
    assert detector.cancel_for_shortcut() == ["drag_end"]
    assert not detector.dragging
    assert detector.flush() == []


def test_fist_with_thumb_near_fingers_is_not_a_click():
    hand = make_hand("fist")
    hand.landmark[4] = hand.landmark[8]
    detector = GestureDetector()
    result = frames(detector, hand)
    assert result["raw_mode"] == "DRAG"
    assert result["mode"] == "DRAG"
    assert detector.flush() == []


def test_pinch_clicks_on_release_only_once():
    detector = GestureDetector()
    for _ in range(3):
        assert detector.detect(make_hand("pinch_left"))["events"] == []
    for _ in range(3):
        detector.detect(make_hand("move"))
    assert detector.flush() == ["left_click"]
    assert detector.flush() == []


def test_transient_pinch_does_not_create_a_click():
    detector = GestureDetector()
    detector.detect(make_hand("pinch_left"))
    detector.detect(make_hand("pinch_left"))
    frames(detector, make_hand("move"))
    assert detector.flush() == []


def test_right_pinch_and_double_click_are_distinct():
    detector = GestureDetector()
    frames(detector, make_hand("pinch_right"))
    result = frames(detector, make_hand("move"))
    assert "right_click" in result["events"]

    detector = GestureDetector()
    events = []
    for _ in range(2):
        frames(detector, make_hand("pinch_left"))
        for _ in range(3):
            events.extend(detector.detect(make_hand("move"))["events"])
    # دومین رها شدن نیشگون، قبل از timeout، دابل‌کلیک می‌سازد.
    assert "double_click" in events
    assert detector.flush() == []
