"""DualSense events -> Xbox 360 events. Plain data, no devices."""
from evdev import ecodes as e

from ..controller.sticks import CENTRE

STICKS = (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY)
TRIGGERS = (e.ABS_Z, e.ABS_RZ)
HATS = (e.ABS_HAT0X, e.ABS_HAT0Y)
STICK_MIN, STICK_MAX = -32768, 32767
STICK_STEP = 258                # raw 0..255 -> the Xbox range; the few units beyond it are cut off

# Linux names square and triangle the other way round on an Xbox pad: by place, square is X and triangle is Y.
BUTTONS = {e.BTN_SOUTH: e.BTN_A, e.BTN_EAST: e.BTN_B, e.BTN_WEST: e.BTN_X, e.BTN_NORTH: e.BTN_Y,
           **{code: code for code in (e.BTN_TL, e.BTN_TR, e.BTN_SELECT, e.BTN_START, e.BTN_MODE,
                                      e.BTN_THUMBL, e.BTN_THUMBR)}}
NEUTRAL = [*((e.EV_KEY, code, 0) for code in sorted(BUTTONS.values())),
           *((e.EV_ABS, code, 0) for code in STICKS + TRIGGERS + HATS)]


def translate(kind, code, value):
    """The Xbox event for a DualSense event; None if an Xbox controller has nothing like it."""
    if kind == e.EV_KEY and code in BUTTONS:
        return kind, BUTTONS[code], value
    if kind == e.EV_ABS and code in STICKS:
        return kind, code, _stick(value)
    if kind == e.EV_ABS and code in TRIGGERS + HATS:
        return kind, code, value
    return None


def _stick(raw):
    offset = raw - CENTRE
    one_side_shorter = 1 if offset > 0 else 0       # 127 steps up, 128 down
    return max(STICK_MIN, min(STICK_MAX, offset * STICK_STEP + one_side_shorter))
