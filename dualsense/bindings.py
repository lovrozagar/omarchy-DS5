"""Which controller button does what, per layer. Buttons go by their PlayStation names."""
from enum import Enum

from evdev import ecodes

from .keymap import CTRL, SHIFT, SUPER, ALT, key, keys

BUTTONS = {ecodes.BTN_SOUTH: "CROSS", ecodes.BTN_EAST: "EAST", ecodes.BTN_NORTH: "NORTH",
           ecodes.BTN_WEST: "WEST", ecodes.BTN_TL: "L1", ecodes.BTN_TR: "R1", ecodes.BTN_TL2: "L2",
           ecodes.BTN_TR2: "R2", ecodes.BTN_SELECT: "CREATE", ecodes.BTN_START: "OPTIONS",
           ecodes.BTN_MODE: "PS", ecodes.BTN_THUMBL: "L3", ecodes.BTN_THUMBR: "R3"}
DPAD = {(ecodes.ABS_HAT0X, -1): "LEFT", (ecodes.ABS_HAT0X, 1): "RIGHT",
        (ecodes.ABS_HAT0Y, -1): "UP", (ecodes.ABS_HAT0Y, 1): "DOWN"}
DPAD_STEPS = {"UP": (-1, 0), "DOWN": (1, 0), "LEFT": (0, -1), "RIGHT": (0, 1)}   # (rows, columns)
TRIGGERS = ("L2", "R2")


class Command(Enum):
    TOGGLE_CHEAT_SHEET = "cheat sheet"
    TOGGLE_AUTO_OPEN = "keyboard auto-open"
    TOGGLE_LIGHTS = "controller lights"


# Desktop layer. ✕ is not here: it clicks after the left stick moved, presses Enter after the D-pad.
DESKTOP = {
    "WEST": [ecodes.BTN_RIGHT], "EAST": keys("ESC"), "NORTH": keys("SPACE"),
    "L3": [ecodes.BTN_MIDDLE], "R3": [SUPER, key("W")],
    "UP": keys("UP"), "DOWN": keys("DOWN"), "LEFT": keys("LEFT"), "RIGHT": keys("RIGHT"),
    "L1": [ecodes.BTN_SIDE], "R1": [ecodes.BTN_EXTRA],
    "OPTIONS": [SUPER, ALT, key("SPACE")], "PS": [SUPER, key("F")], "CREATE": keys("ENTER"),
}
DESKTOP_PER_APP = {     # window class -> overrides of DESKTOP
    "mpv": {"NORTH": keys("SPACE"), "L1": keys("PAGEDOWN"), "R1": keys("PAGEUP"),
            "WEST": keys("J"), "EAST": keys("Q")},
}
FULLSCREEN_VIDEO = keys("F")    # YouTube, mpv, most players
SEARCH_BOX = [CTRL, key("K")]   # browsers, YouTube, Slack, VS Code ...
FUNCTIONS = {           # desktop, L2 held (L2 + PS = game mode works in every layer)
    "L1": [SUPER, SHIFT, key("TAB")], "R1": [SUPER, key("TAB")],
    "UP": keys("VOLUMEUP"), "DOWN": keys("VOLUMEDOWN"), "LEFT": keys("MUTE"),
    "RIGHT": Command.TOGGLE_CHEAT_SHEET, "OPTIONS": Command.TOGGLE_AUTO_OPEN,
    "NORTH": FULLSCREEN_VIDEO, "WEST": SEARCH_BOX,
    "EAST": keys("T"),          # YouTube theater mode
    "CREATE": Command.TOGGLE_LIGHTS,
}

# Keyboard layer: plain keys. ✕, R2, ○, L3 and R3 act on the keyboard itself (see controller/buttons.py).
KEYBOARD = {
    "WEST": keys("BACKSPACE"), "NORTH": keys("SPACE"), "L1": keys("LEFT"), "R1": keys("RIGHT"),
    "CREATE": keys("TAB"), "OPTIONS": [CTRL, key("BACKSPACE")], "PS": [SUPER, key("F")],
}
KEYBOARD_FUNCTIONS = {  # keyboard layer, L2 held: up / down go to the app's list (suggestions)
    "UP": keys("UP"), "DOWN": keys("DOWN"), "LEFT": keys("MUTE"),
    "NORTH": FULLSCREEN_VIDEO, "WEST": SEARCH_BOX,
}
