from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ScreenSize:
    width: int
    height: int


class PointerController:
    """Tiny pyautogui wrapper with clamping and explicit button state."""

    def __init__(self) -> None:
        import pyautogui

        self._pyautogui = pyautogui
        self._pyautogui.PAUSE = 0
        self._pyautogui.FAILSAFE = True
        self._down = False

    def screen_size(self) -> ScreenSize:
        size = self._pyautogui.size()
        return ScreenSize(int(size.width), int(size.height))

    def _clamp(self, x: float, y: float) -> tuple[int, int]:
        size = self.screen_size()
        return (
            max(0, min(size.width - 1, int(round(x)))),
            max(0, min(size.height - 1, int(round(y)))),
        )

    def move_to(self, x: float, y: float) -> None:
        cx, cy = self._clamp(x, y)
        self._pyautogui.moveTo(cx, cy, duration=0, _pause=False)

    def mouse_down(self, x: float, y: float) -> None:
        cx, cy = self._clamp(x, y)
        if not self._down:
            self._pyautogui.mouseDown(cx, cy, _pause=False)
            self._down = True

    def mouse_up(self, x: float | None = None, y: float | None = None) -> None:
        if not self._down:
            return
        if x is None or y is None:
            self._pyautogui.mouseUp(_pause=False)
        else:
            cx, cy = self._clamp(x, y)
            self._pyautogui.mouseUp(cx, cy, _pause=False)
        self._down = False

    def release(self) -> None:
        self.mouse_up()
