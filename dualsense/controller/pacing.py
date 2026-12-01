"""How often the keyboard highlight steps while the D-pad or the right stick is held."""
from ..config import (DPAD_REPEAT_DELAY, DPAD_REPEAT_INTERVAL, STICK_NAV_FAST, STICK_NAV_SLOW,
                      STICK_NAV_THRESHOLD)
from .sticks import sign


class DpadRepeat:
    """The first step happens on the press; holding repeats after a delay, then steadily."""

    def __init__(self):
        self._step = None
        self._next = 0.0

    def start(self, step, now):
        self._step, self._next = step, now + DPAD_REPEAT_DELAY

    def stop(self):
        self._step = None

    def due(self, now):
        if self._step is None or now < self._next:
            return None
        self._next = now + DPAD_REPEAT_INTERVAL
        return self._step


class StickSteps:
    """Past the threshold the stick steps along its stronger axis, faster the further it is tilted."""

    def __init__(self):
        self._next = 0.0

    def step(self, x, y, now):
        tilt = max(abs(x), abs(y))
        if tilt <= STICK_NAV_THRESHOLD:
            self._next = 0.0
            return None
        if now < self._next:
            return None
        self._next = now + _interval(tilt)
        return (0, sign(x)) if abs(x) >= abs(y) else (sign(y), 0)


def _interval(tilt):
    past_threshold = min(1.0, (tilt - STICK_NAV_THRESHOLD) / 0.5)
    return STICK_NAV_SLOW - (STICK_NAV_SLOW - STICK_NAV_FAST) * past_threshold
