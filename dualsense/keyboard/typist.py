"""Turns on-screen key actions into key presses, honouring sticky Shift / Ctrl / Alt and Caps Lock."""
from ..config import SHIFT_DOUBLE_TAP
from ..keymap import ALT, CTRL, SHIFT, char_codes, key, keys
from ..system import spawn
from .actions import CHAR, CHORD, KEY


class Typist:
    def __init__(self, device):
        self._device = device
        self.sticky = set()             # shift / ctrl / alt, for the next key only
        self.caps = False
        self._held = []
        self._last_shift_tap = 0.0

    @property
    def uppercase(self):
        return ("shift" in self.sticky) != self.caps

    def is_on(self, modifier):
        return self.caps if modifier == "caps" else modifier in self.sticky

    def toggle(self, modifier):
        if modifier == "caps":
            self.caps = not self.caps
        else:
            self.sticky ^= {modifier}

    def tap_shift(self, now):
        """Shift for the next letter; tapped twice in a row, caps lock instead."""
        if now - self._last_shift_tap < SHIFT_DOUBLE_TAP:
            self.sticky.discard("shift")
            self.caps = not self.caps
            self._last_shift_tap = 0.0
        else:
            self.toggle("shift")
            self._last_shift_tap = now

    def press(self, action):
        """Holds the keys down until release(); characters the US layout lacks are typed with wtype."""
        codes, text = self._translate(action)
        if codes:
            self._device.press(codes)
            self._held = codes
        elif text:
            spawn("wtype", text)
        self.sticky.clear()

    def release(self):
        self._device.release(self._held)
        self._held = []

    def clear_field(self):
        self.sticky.clear()
        self._device.tap([CTRL, key("A")])
        self._device.tap(keys("BACKSPACE"))

    def _translate(self, action):
        """(key codes, None) or (None, unicode text)."""
        if action.kind == CHORD:
            return keys(*action.value), None
        held = [code for name, code in (("ctrl", CTRL), ("alt", ALT)) if name in self.sticky]
        shift = [SHIFT] if "shift" in self.sticky else []
        if action.kind == KEY:
            return held + shift + [key(action.value)], None
        assert action.kind == CHAR, action
        ch = self._cased(action.value)
        if held:                        # Ctrl+C and the like: the bare key under the character
            base = char_codes(ch.lower())
            return (held + shift + base[-1:], None) if base else (None, None)
        codes = char_codes(ch)
        return (codes, None) if codes else (None, ch)

    def _cased(self, ch):
        if not ch.isalpha():
            return ch
        return ch.upper() if self.uppercase else ch.lower()
