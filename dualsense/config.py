"""Tuning knobs and file locations: everything worth tweaking lives here."""
import os

# Left stick: cursor
CURSOR_SPEED = 700              # px/s at full tilt
CURSOR_CURVE = 2.0              # >1: precise near the centre, fast at full tilt

# Right stick: scroll (while the on-screen keyboard is hidden)
SCROLL_SPEED = 1800             # hi-res wheel units/s at full tilt (120 = one notch)
SCROLL_CURVE = 1.6
INVERT_SCROLL = False           # False: push down (or slide two fingers down) = scroll down

BOOST = 3.0                     # cursor / scroll speed multiplier while R2 is held
STICK_DEADZONE = 10             # of 127
TICK = 1 / 125                  # seconds between stick updates

# Touchpad (1920 x 1080 units)
TOUCHPAD_GAIN = 0.55            # px per touchpad unit at slow finger speed
TOUCHPAD_ACCEL = 0.035          # extra gain per unit/report of finger speed ...
TOUCHPAD_MAX_GAIN = 1.8         # ... up to this
TOUCHPAD_SCROLL = 2.2           # two-finger scroll: hi-res wheel units per touchpad unit

# On-screen keyboard highlight
DPAD_REPEAT_DELAY = 0.28        # hold the D-pad: repeat after this ...
DPAD_REPEAT_INTERVAL = 0.065    # ... every this many seconds
STICK_NAV_THRESHOLD = 0.45      # right stick tilt that starts moving the highlight
STICK_NAV_SLOW = 0.22           # seconds per step just past the threshold ...
STICK_NAV_FAST = 0.06           # ... and at full tilt
SHIFT_DOUBLE_TAP = 0.4          # L3 twice within this = caps lock

# Opening the keyboard by itself on text fields
FOCUS_POLL_MS = 150
HIDE_DEBOUNCE = 0.35            # text focus must be gone this long before an auto-opened keyboard hides
NO_AUTO_OPEN = frozenset()      # window classes that never auto-open it, e.g. {"com.mitchellh.ghostty"}

# Names and paths
PAD_NAME = os.environ.get("DS5_PAD_NAME", "DualSense Wireless Controller")   # tests drive a fake pad
DEVICE_NAME = os.environ.get("DS5_DEVICE_NAME", "ds5-desktop")   # virtual keyboard + mouse (Hyprland: flat accel, us layout)
RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
CONTROL_SOCKET = os.environ.get("DS5_SOCKET", os.path.join(RUNTIME_DIR, "ds5.sock"))
MODE_FILE = os.environ.get("DS5_MODE_FILE", os.path.join(RUNTIME_DIR, "ds5-mode"))
SETTINGS_FILE = os.path.expanduser("~/.config/ds5/settings.json")
