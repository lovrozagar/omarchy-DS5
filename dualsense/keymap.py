"""Linux key codes by name, and which keys type a character on the US layout."""
from evdev import ecodes


def key(name):
    return getattr(ecodes, "KEY_" + name)


def keys(*names):
    return [key(name) for name in names]


SUPER, ALT, SHIFT, CTRL = keys("LEFTMETA", "LEFTALT", "LEFTSHIFT", "LEFTCTRL")
MODIFIERS = frozenset(keys("LEFTSHIFT", "RIGHTSHIFT", "LEFTCTRL", "LEFTALT", "LEFTMETA"))

_UNSHIFTED = {"`": "GRAVE", "-": "MINUS", "=": "EQUAL", "[": "LEFTBRACE", "]": "RIGHTBRACE",
              "\\": "BACKSLASH", ";": "SEMICOLON", "'": "APOSTROPHE", ",": "COMMA", ".": "DOT",
              "/": "SLASH", " ": "SPACE",
              **{c: c.upper() for c in "abcdefghijklmnopqrstuvwxyz1234567890"}}
_SHIFTED = {"~": "`", "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8",
            "(": "9", ")": "0", "_": "-", "+": "=", "{": "[", "}": "]", "|": "\\", ":": ";", '"': "'",
            "<": ",", ">": ".", "?": "/"}


def char_codes(ch):
    """Keys that type ch on the US layout, or None (then it has to be typed as unicode)."""
    if ch in _UNSHIFTED:
        return [key(_UNSHIFTED[ch])]
    if ch.isalpha() and ch.lower() in _UNSHIFTED:
        return [SHIFT, key(_UNSHIFTED[ch.lower()])]
    if ch in _SHIFTED:
        return [SHIFT, key(_UNSHIFTED[_SHIFTED[ch]])]
    return None
