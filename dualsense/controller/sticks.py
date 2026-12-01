from evdev import ecodes

from ..config import STICK_DEADZONE

CENTRE = 128


def stick_axis(raw):
    """Raw 0..255 -> -1..1, with a dead zone around the centre."""
    offset = raw - CENTRE
    if abs(offset) <= STICK_DEADZONE:
        return 0.0
    magnitude = min(1.0, (abs(offset) - STICK_DEADZONE) / (127 - STICK_DEADZONE))
    return magnitude if offset > 0 else -magnitude


def curve(value, exponent):
    """Keeps the sign, bends the magnitude: >1 is precise near the centre and fast at full tilt."""
    return abs(value) ** exponent * (1 if value > 0 else -1) if value else 0.0


def sign(value):
    return 1 if value > 0 else -1


class Sticks:
    AXES = (ecodes.ABS_X, ecodes.ABS_Y, ecodes.ABS_RX, ecodes.ABS_RY)

    def __init__(self):
        self._raw = dict.fromkeys(self.AXES, CENTRE)

    def handles(self, code):
        return code in self._raw

    def set(self, code, raw):
        self._raw[code] = raw

    @property
    def left(self):
        return stick_axis(self._raw[ecodes.ABS_X]), stick_axis(self._raw[ecodes.ABS_Y])

    @property
    def right(self):
        return stick_axis(self._raw[ecodes.ABS_RX]), stick_axis(self._raw[ecodes.ABS_RY])
