import math

from evdev import ecodes

from ..config import INVERT_SCROLL, TOUCHPAD_ACCEL, TOUCHPAD_GAIN, TOUCHPAD_MAX_GAIN, TOUCHPAD_SCROLL


class Touchpad:
    """The grabbed touchpad: press = on_press (never a click), one finger = cursor, two = scroll."""

    def __init__(self, motion, modes, on_press):
        self._motion, self._modes, self._on_press = motion, modes, on_press
        self._x = self._y = None
        self._last = None               # finger position at the previous report
        self._touching = self._two_fingers = self._pressed = False

    def handle(self, event):
        if event.type == ecodes.EV_KEY:
            self._on_key(event.code, event.value == 1)
        elif event.type == ecodes.EV_ABS:
            self._on_position(event.code, event.value)
        elif event.type == ecodes.EV_SYN and event.code == ecodes.SYN_REPORT:
            self._on_report()

    def _on_key(self, code, down):
        if code == ecodes.BTN_LEFT:
            self._pressed = down
            if down and not self._modes.game:
                self._on_press()
        elif code == ecodes.BTN_TOUCH:
            self._touching, self._last = down, None
        elif code == ecodes.BTN_TOOL_DOUBLETAP:
            self._two_fingers, self._last = down, None

    def _on_position(self, code, value):
        if code == ecodes.ABS_X:
            self._x = value
        elif code == ecodes.ABS_Y:
            self._y = value

    def _on_report(self):
        if not self._touching or self._pressed or self._x is None or self._modes.game:
            self._last = None
            return
        if self._last:
            self._slide(self._x - self._last[0], self._y - self._last[1])
        self._last = (self._x, self._y)

    def _slide(self, dx, dy):
        if self._two_fingers:
            direction = -1 if INVERT_SCROLL else 1           # fingers down = scroll down, like the stick
            self._motion.add_scroll(vertical=-dy * TOUCHPAD_SCROLL * direction, horizontal=dx * TOUCHPAD_SCROLL)
        else:
            gain = min(TOUCHPAD_MAX_GAIN, TOUCHPAD_GAIN * (1 + TOUCHPAD_ACCEL * math.hypot(dx, dy)))
            self._motion.add_cursor(dx * gain, dy * gain)
        self._motion.flush()
