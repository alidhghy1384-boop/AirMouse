import config
from core.global_shortcuts import GlobalShortcutController


class FakeKeyboard:
    def __init__(self):
        self.pressed = set()

    def is_pressed(self, key):
        return key in self.pressed


class FakeShortcuts:
    def __init__(self):
        self.actions = []

    def execute(self, action):
        self.actions.append(action)
        return True


def test_global_shortcut_waits_for_all_modifiers_to_be_released():
    keyboard = FakeKeyboard()
    shortcuts = FakeShortcuts()
    controller = GlobalShortcutController(
        shortcuts, keyboard_module=keyboard, poll_interval=0
    )

    keyboard.pressed = {"ctrl", "alt", "c"}
    controller._poll_once()
    assert shortcuts.actions == []

    # رها شدن فقط C کافی نیست؛ Ctrl و Alt هم باید رها شوند.
    keyboard.pressed = {"ctrl", "alt"}
    controller._poll_once()
    assert shortcuts.actions == []

    keyboard.pressed = set()
    controller._poll_once()
    assert shortcuts.actions == ["copy"]
    controller._poll_once()
    assert shortcuts.actions == ["copy"]  # تکرار در همان حالت رها شده


def test_global_shortcuts_can_be_disabled(monkeypatch):
    monkeypatch.setattr(config, "GLOBAL_SHORTCUTS_ENABLED", False)
    controller = GlobalShortcutController(
        FakeShortcuts(), keyboard_module=FakeKeyboard(), poll_interval=0
    )
    assert controller.start() is False
    assert controller._thread is None
    controller.stop()
