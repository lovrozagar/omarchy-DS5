"""The one virtual keyboard + mouse everything is sent through."""
import threading

from evdev import UInput, ecodes

from .config import DEVICE_NAME

_BUTTONS = [ecodes.BTN_LEFT, ecodes.BTN_RIGHT, ecodes.BTN_MIDDLE, ecodes.BTN_SIDE, ecodes.BTN_EXTRA]
_MOTION = [ecodes.REL_X, ecodes.REL_Y, ecodes.REL_WHEEL, ecodes.REL_HWHEEL,
           ecodes.REL_WHEEL_HI_RES, ecodes.REL_HWHEEL_HI_RES]
NOTCH = 120                     # hi-res wheel units per classic wheel notch


class VirtualDevice:
    """Keys and mouse buttons go down in order and up in reverse; remembers what is still down."""

    def __init__(self):
        self._uinput = UInput({ecodes.EV_KEY: list(range(1, 249)) + _BUTTONS, ecodes.EV_REL: _MOTION},
                              name=DEVICE_NAME)
        self._lock = threading.Lock()
        self._down = set()

    def set_key(self, code, down):
        with self._lock:
            self._uinput.write(ecodes.EV_KEY, code, int(down))
            self._uinput.syn()
            (self._down.add if down else self._down.discard)(code)

    def press(self, codes):
        for code in codes:
            self.set_key(code, True)

    def release(self, codes):
        for code in reversed(codes):
            self.set_key(code, False)

    def tap(self, codes):
        self.press(codes)
        self.release(codes)

    def release_all(self):
        for code in list(self._down):
            self.set_key(code, False)

    def keys_down(self):
        with self._lock:
            return set(self._down)

    def move(self, events):
        with self._lock:
            for code, amount in events:
                self._uinput.write(ecodes.EV_REL, code, amount)
            self._uinput.syn()


class _Axis:
    """Collects fractional motion and hands out the whole units, keeping the remainder."""

    def __init__(self, code, notch_code=None):
        self.code, self.notch_code = code, notch_code
        self.pending = 0.0
        self.since_notch = 0

    def add(self, amount):
        self.pending += amount

    def drain(self):
        units = int(self.pending)
        if not units:
            return []
        self.pending -= units
        events = [(self.code, units)]
        if self.notch_code is not None:     # apps without hi-res support still see whole notches
            self.since_notch += units
            notches = int(self.since_notch / NOTCH)
            if notches:
                events.append((self.notch_code, notches))
                self.since_notch -= notches * NOTCH
        return events


class MotionAccumulator:
    """Smooth stick / touchpad motion in, whole-pixel and hi-res wheel events out."""

    def __init__(self, device):
        self._device = device
        self._x, self._y = _Axis(ecodes.REL_X), _Axis(ecodes.REL_Y)
        self._vertical = _Axis(ecodes.REL_WHEEL_HI_RES, ecodes.REL_WHEEL)
        self._horizontal = _Axis(ecodes.REL_HWHEEL_HI_RES, ecodes.REL_HWHEEL)

    def add_cursor(self, dx, dy):
        self._x.add(dx)
        self._y.add(dy)

    def add_scroll(self, vertical=0.0, horizontal=0.0):
        """Positive vertical scrolls up (the wheel convention), positive horizontal scrolls right."""
        self._vertical.add(vertical)
        self._horizontal.add(horizontal)

    def flush(self):
        events = [event for axis in (self._x, self._y, self._vertical, self._horizontal)
                  for event in axis.drain()]
        if events:
            self._device.move(events)
