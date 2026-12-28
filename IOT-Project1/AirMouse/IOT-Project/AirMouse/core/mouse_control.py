import numpy as np
import pyautogui
import config

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0


class MouseController:
    def __init__(self):
        self.sw, self.sh = pyautogui.size()
        self.px, self.py = pyautogui.position()

    def move(self, nx, ny):
        m = config.MARGIN_RATIO
        tx = np.interp(nx, (m, 1 - m), (0, self.sw))
        ty = np.interp(ny, (m, 1 - m), (0, self.sh))
        self.px += (tx - self.px) / config.SMOOTHING
        self.py += (ty - self.py) / config.SMOOTHING
        pyautogui.moveTo(self.px, self.py)

    def scroll(self, amount):
        pyautogui.scroll(amount)

    def do(self, event):
        if event == "left_click":
            pyautogui.click()
        elif event == "right_click":
            pyautogui.rightClick()
        elif event == "drag_start":
            pyautogui.mouseDown()
        elif event == "drag_end":
            pyautogui.mouseUp()