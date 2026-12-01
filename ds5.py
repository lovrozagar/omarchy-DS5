#!/usr/bin/python3
"""ds5: all-in-one DualSense desktop control for Omarchy / Hyprland. Runs as lovro (no root).

Replaces makima + ds5-sticks + ds5-help + gamepad-osk. One process:
  * reads the DualSense and its touchpad (both grabbed, so no raw gamepad buttons or touchpad
    clicks leak into apps; the touchpad's finger movement is turned back into cursor / scroll here)
  * sends keys / mouse through one uinput device "ds5-desktop" (Hyprland: flat accel, layout us)
  * draws the on-screen keyboard and the cheat sheet (GTK4 layer-shell)
  * shows the keyboard by itself when any text field gets focus. Source: fcitx5 sees every Wayland
    text-input (GTK, Qt, Chrome/Electron HTML inputs, address bars, file dialogs ...).

Layers
  desktop   : sticks = cursor / scroll, buttons = mouse + shortcuts, hold L2 = functions
  keyboard  : while the on-screen keyboard is visible the controller drives it
  game mode : L2 + PS releases the controller for games, L2 + PS again takes it back

Control: ~/.local/bin/ds5 {start|stop|restart|status|log|osk|help|game}
"""
import os, sys, time, json, math, re, socket, threading, select, subprocess, traceback
import evdev
from evdev import ecodes as e, UInput
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Gtk4LayerShell", "1.0"); gi.require_version("Adw", "1")
from gi.repository import Gtk, Gdk, GLib, Gio, Gtk4LayerShell as LS
from gi.repository import Adw     # only Adw.WrapBox (flex-wrap row); no Adw.init, so no Adwaita styling

# ---------------------------------------------------------------- tuning
CURSOR_MAX = 700        # px/s at full tilt
CURSOR_CURVE = 2.0      # >1: precise near centre, fast at full tilt
SCROLL_MAX = 1800       # hi-res units/s at full tilt (120 = one wheel notch)
SCROLL_CURVE = 1.6
BOOST = 3.0             # hold R2 (desktop)
DEADZONE = 10           # of 127
INVERT_SCROLL = False   # False: push stick down = scroll down
HZ = 125
TP_GAIN = 0.55          # touchpad: px per touchpad unit at slow finger speed (pad is 1920 x 1080 units)
TP_ACCEL = 0.035        # touchpad: extra gain per unit/report of finger speed (capped at TP_MAX_GAIN)
TP_MAX_GAIN = 1.8
TP_SCROLL = 2.2         # touchpad two-finger scroll: hi-res wheel units per touchpad unit
NAV_DELAY, NAV_RATE = 0.28, 0.065     # keyboard highlight: hold D-pad = repeat after DELAY, every RATE s
STICK_NAV_SLOW, STICK_NAV_FAST = 0.22, 0.06   # right stick on keyboard: repeat interval at half / full tilt
FOCUS_POLL_MS = 150
HIDE_DEBOUNCE = 0.35    # text focus must be gone this long before an auto-shown keyboard hides
NO_AUTO_SHOW = set()    # window classes that never auto-show the keyboard, e.g. {"com.mitchellh.ghostty"}
SETTINGS = os.path.expanduser("~/.config/ds5/settings.json")   # {"auto": true}: AUTO = text fields + touchpad, MANUAL = touchpad only

RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SOCK = os.path.join(RUN, "ds5.sock")
PAD_NAME = "DualSense Wireless Controller"

def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

# ---------------------------------------------------------------- output (one uinput device)
K = e
class Out:
    def __init__(self):
        keys = [c for c in range(1, 249)] + [K.BTN_LEFT, K.BTN_RIGHT, K.BTN_MIDDLE, K.BTN_SIDE, K.BTN_EXTRA]
        self.ui = UInput({K.EV_KEY: keys,
                          K.EV_REL: [K.REL_X, K.REL_Y, K.REL_WHEEL, K.REL_HWHEEL, K.REL_WHEEL_HI_RES, K.REL_HWHEEL_HI_RES]},
                         name="ds5-desktop")
        self.lock = threading.Lock()
        self.down_keys = set()
    def key(self, code, val):
        with self.lock:
            self.ui.write(K.EV_KEY, code, val); self.ui.syn()
            (self.down_keys.add if val else self.down_keys.discard)(code)
    def down(self, codes):
        for c in codes: self.key(c, 1)
    def up(self, codes):
        for c in reversed(codes): self.key(c, 0)
    def tap(self, codes): self.down(codes); self.up(codes)
    def rel(self, pairs):
        with self.lock:
            for code, v in pairs: self.ui.write(K.EV_REL, code, v)
            self.ui.syn()
    def release_all(self):
        for c in list(self.down_keys): self.key(c, 0)

OUT = Out()

class Wheel:
    """fractional cursor / hi-res wheel accumulator -> integer REL events"""
    def __init__(self): self.acc = [0.0] * 4; self.notch = [0, 0]
    def add(self, dx=0.0, dy=0.0, sv=0.0, sh=0.0):
        self.acc[0] += dx; self.acc[1] += dy; self.acc[2] += sv; self.acc[3] += sh
    def flush(self):
        out = []
        for i, code in ((0, K.REL_X), (1, K.REL_Y)):
            n = int(self.acc[i])
            if n: out.append((code, n)); self.acc[i] -= n
        for i, hi, lo in ((2, K.REL_WHEEL_HI_RES, K.REL_WHEEL), (3, K.REL_HWHEEL_HI_RES, K.REL_HWHEEL)):
            n = int(self.acc[i])
            if n:
                out.append((hi, n)); self.acc[i] -= n; self.notch[i - 2] += n
                k = int(self.notch[i - 2] / 120)
                if k: out.append((lo, k)); self.notch[i - 2] -= k * 120
        if out: OUT.rel(out)

# ---------------------------------------------------------------- US layout char table
SHIFTED = {'~': '`', '!': '1', '@': '2', '#': '3', '$': '4', '%': '5', '^': '6', '&': '7', '*': '8', '(': '9', ')': '0',
           '_': '-', '+': '=', '{': '[', '}': ']', '|': '\\', ':': ';', '"': "'", '<': ',', '>': '.', '?': '/'}
BASE = {'`': K.KEY_GRAVE, '-': K.KEY_MINUS, '=': K.KEY_EQUAL, '[': K.KEY_LEFTBRACE, ']': K.KEY_RIGHTBRACE,
        '\\': K.KEY_BACKSLASH, ';': K.KEY_SEMICOLON, "'": K.KEY_APOSTROPHE, ',': K.KEY_COMMA, '.': K.KEY_DOT,
        '/': K.KEY_SLASH, ' ': K.KEY_SPACE}
for ch in "abcdefghijklmnopqrstuvwxyz": BASE[ch] = getattr(K, "KEY_" + ch.upper())
for ch in "1234567890": BASE[ch] = getattr(K, "KEY_" + ch)

def char_codes(ch):
    """keycodes for ch on the us layout, or None (then it is typed as unicode with wtype)"""
    if ch in BASE: return [BASE[ch]]
    if ch.lower() in BASE and ch.isalpha(): return [K.KEY_LEFTSHIFT, BASE[ch.lower()]]
    if ch in SHIFTED: return [K.KEY_LEFTSHIFT, BASE[SHIFTED[ch]]]
    return None

# ---------------------------------------------------------------- desktop bindings
SUPER, ALT, SHIFT, CTRL = K.KEY_LEFTMETA, K.KEY_LEFTALT, K.KEY_LEFTSHIFT, K.KEY_LEFTCTRL
DESKTOP = {
    "WEST": [K.BTN_RIGHT], "EAST": [K.KEY_ESC], "NORTH": [K.KEY_SPACE],
    "L3": [K.BTN_MIDDLE], "R3": [SUPER, K.KEY_W],
    "UP": [K.KEY_UP], "DOWN": [K.KEY_DOWN], "LEFT": [K.KEY_LEFT], "RIGHT": [K.KEY_RIGHT],
    "L1": [K.BTN_SIDE], "R1": [K.BTN_EXTRA],
    "OPTIONS": [SUPER, ALT, K.KEY_SPACE], "PS": [SUPER, K.KEY_F], "CREATE": [K.KEY_ENTER],
}
FUNCTIONS = {   # hold L2
    "L1": [SUPER, SHIFT, K.KEY_TAB], "R1": [SUPER, K.KEY_TAB],
    "UP": [K.KEY_VOLUMEUP], "DOWN": [K.KEY_VOLUMEDOWN], "LEFT": [K.KEY_MUTE],
    "RIGHT": "help", "PS": "game", "OPTIONS": "auto",
    "NORTH": [K.KEY_F],                 # f: fullscreen the video (YouTube, mpv, most players)
    "EAST": [K.KEY_T],                  # t: theater mode (YouTube)
    "WEST": [CTRL, K.KEY_K],            # Ctrl+K: focus the search box (browsers, YouTube, Slack, VS Code ...)
}
PER_APP = {     # window class -> overrides of DESKTOP
    "mpv": {"NORTH": [K.KEY_SPACE], "L1": [K.KEY_PAGEDOWN], "R1": [K.KEY_PAGEUP],
            "WEST": [K.KEY_J], "EAST": [K.KEY_Q]},
}
BTN = {K.BTN_SOUTH: "CROSS", K.BTN_EAST: "EAST", K.BTN_NORTH: "NORTH", K.BTN_WEST: "WEST",
       K.BTN_TL: "L1", K.BTN_TR: "R1", K.BTN_TL2: "L2", K.BTN_TR2: "R2",
       K.BTN_SELECT: "CREATE", K.BTN_START: "OPTIONS", K.BTN_MODE: "PS",
       K.BTN_THUMBL: "L3", K.BTN_THUMBR: "R3"}

# ---------------------------------------------------------------- on-screen keyboard layout
# A key is (label, action, width in units). Actions:
#   "c:x" type character x      "k:NAME" press KEY_NAME      "x:A+B" chord of KEY_A + KEY_B
#   "m:shift|ctrl|alt|caps" sticky modifier / caps lock      "page" letters <-> symbols      "hide"
# The main block is 15 units wide; the side block (navigation + arrows) starts at SIDE_X.
def row(*keys): return [k if isinstance(k, tuple) else (k, "c:" + k, 1) for k in keys]
MAIN_W, SIDE_X, SIDE_K = 15, 15.5, 1.25
BOTTOM = lambda page_label: [("Ctrl", "m:ctrl", 1.25), ("Alt", "m:alt", 1.25), (page_label, "page", 1.5),
                             ("Space", "c: ", 7.5), ("Copy", "x:LEFTCTRL+C", 1.75), ("Paste", "x:LEFTCTRL+V", 1.75)]
PAGES = {
    "abc": [
        row(("Esc", "k:ESC", 1), *"1234567890", "-", "=", ("⌫", "k:BACKSPACE", 2)),
        row(("Tab", "k:TAB", 1.5), *"qwertyuiop", "š", "đ", ("ž", "c:ž", 1.5)),
        row(("Caps", "m:caps", 1.75), *"asdfghjkl", "č", "ć", ("Enter", "k:ENTER", 2.25)),
        row(("Shift", "m:shift", 2.25), *"zxcvbnm", ",", ".", "/", "'", ("Shift", "m:shift", 1.75)),
        BOTTOM("?123")],
    "sym": [
        row(("Esc", "k:ESC", 1), *"!@#$%^&*()", "_", "+", ("⌫", "k:BACKSPACE", 2)),
        row(("Tab", "k:TAB", 1.5), *"`~[]{}<>\\|", "€", "°", ("§", "c:§", 1.5)),
        row(("Caps", "m:caps", 1.75), *";:'\"-=+/?…", ("Enter", "k:ENTER", 2.25)),
        row(("Shift", "m:shift", 2.25), *[(f"F{i}", f"k:F{i}", 1) for i in range(2, 13)], ("Shift", "m:shift", 1.75)),
        BOTTOM("abc")],
}
SIDE = [   # per row: keys of the side block, None = gap
    [("Home", "k:HOME", SIDE_K), ("End", "k:END", SIDE_K), ("Del", "k:DELETE", SIDE_K)],
    [("PgUp", "k:PAGEUP", SIDE_K), ("PgDn", "k:PAGEDOWN", SIDE_K), ("Undo", "x:LEFTCTRL+Z", SIDE_K)],
    [("Hide", "hide", 3 * SIDE_K)],
    [("Clear", "clear", SIDE_K), ("↑", "k:UP", SIDE_K), ("Sel all", "x:LEFTCTRL+A", SIDE_K)],
    [("←", "k:LEFT", SIDE_K), ("↓", "k:DOWN", SIDE_K), ("→", "k:RIGHT", SIDE_K)],
]
# controller button that does the same as an on-screen key: (glyph, colour class)
BADGE = {"k:BACKSPACE": ("□", "g-sq"), "c: ": ("△", "g-tri"), "k:ENTER": ("tap R2", "g-sh"), "m:shift": ("L3", "g-sh"),
         "m:caps": ("L3 ×2", "g-sh"), "page": ("R3", "g-sh"), "k:TAB": ("Create", "g-sh"), "hide": ("○", "g-ci"),
         "k:LEFT": ("L1", "g-sh"), "k:RIGHT": ("R1", "g-sh")}
UNIT = 56                           # key size the CSS is written for
UNIT_MAX = 72                       # keys grow up to this on big screens (shrink below UNIT on small ones)
COLS_PER_UNIT = 4                   # grid resolution: quarter units

def layout_keys(page):
    """[(row, x_units, width, label, action)] for a page, rows sorted by x"""
    out = []
    for r, keys in enumerate(PAGES[page]):
        x = 0.0
        for label, act, w in keys:
            out.append((r, x, w, label, act)); x += w
        x = SIDE_X
        for k in SIDE[r]:
            if k: out.append((r, x, k[2], k[0], k[1]))
            x += k[2] if k else SIDE_K
    return out

# ---------------------------------------------------------------- styles
CSS = b"""
window { background: transparent; }
.card { background: rgb(22,22,25); border: 1px solid rgba(255,255,255,0.10); border-radius: 16px; }
.osk { padding: 16px 20px 20px 20px; }
.k { min-height: 54px; margin: 3px; border-radius: 9px; padding: 0; font-size: 15pt; font-weight: 600;
     color: #eaeaea; background: rgba(255,255,255,0.075); border: none; box-shadow: none; }
.k:hover { background: rgba(255,255,255,0.16); }
.k.mod { color: #b8c4d6; font-size: 12pt; }
.k.on { background: rgba(255,204,102,0.85); color: #1b1b1b; }
.k.hl { background: #4f7cff; color: white; box-shadow: 0 0 0 2px #9db6ff; }
.k.hl.dim { background: rgba(79,124,255,0.35); box-shadow: none; }
.k.pressed { background: #2c4fcc; }
.badge { font-size: 8pt; font-weight: 700; padding: 0 5px; margin: 0 4px 4px 0; border-radius: 6px;
         background: linear-gradient(to bottom, rgba(255,255,255,0.20), rgba(255,255,255,0.09));
         box-shadow: inset 0 1px rgba(255,255,255,0.18), 0 1px 2px rgba(0,0,0,0.55); }
.g-sh { color: #cfd6e4; background: rgba(255,255,255,0.12); }
.g-x  { color: #8fb4ff; } .g-ci { color: #ff7b7b; } .g-tri { color: #4fe0a8; } .g-sq { color: #ff9ad5; }
.badge.g-x, .badge.g-ci, .badge.g-tri, .badge.g-sq { font-size: 9.5pt; padding: 0 5px; border-radius: 999px;
         background: linear-gradient(to bottom, #3a3d45, #24262c); }
.k.on .badge { color: #1b1b1b; }
.oskhead { margin: 0 3px 10px 3px; }
.hint { color: #8a8f98; font-size: 10.5pt; }
.osk.app .k.hl { background: rgba(79,124,255,0.35); box-shadow: none; }
.osk.app { border: 1px solid #4fe0a8; }
.appnote { color: #4fe0a8; font-weight: 700; font-size: 10.5pt; }
.lg { border-radius: 7px; padding: 2px 7px 2px 3px; background: rgba(255,255,255,0.05); }
.lg .gl { padding: 0 5px; }
.lg .gl.g-x, .lg .gl.g-ci, .lg .gl.g-tri, .lg .gl.g-sq { font-size: 11pt; min-width: 18px; padding: 0 4px; }
.lgt { color: #d6dae2; font-size: 10pt; font-weight: 600; }
.chip { font-size: 9.5pt; font-weight: 700; border-radius: 6px; padding: 1px 8px; }
.chip.layout { color: #1b1b1b; background: #9db6ff; }
.chip.pinned { color: #1b1b1b; background: #ffcc66; }
.modebtn { min-height: 0; padding: 1px 10px; border-radius: 6px; border: none; box-shadow: none;
           font-size: 9.5pt; font-weight: 700; }
.modebtn.auto { color: #1b1b1b; background: #4fe0a8; }
.modebtn.manual { color: #e4e4e4; background: rgba(255,255,255,0.14); }
.modebtn:hover { filter: brightness(1.15); }

.helpcard { padding: 18px 22px 20px 22px; }
.title { font-weight: 800; font-size: 17pt; color: #f2f2f2; }
.close { min-width: 30px; min-height: 30px; padding: 0; border-radius: 8px;
         background: rgba(255,255,255,0.08); color: #ddd; border: none; box-shadow: none; }
.close:hover { background: #c0392b; color: white; }
.mode { font-size: 10pt; font-weight: 700; border-radius: 7px; padding: 2px 10px; color: #1b1b1b; background: #9db6ff; }
.mode.kb { background: #ffcc66; } .mode.game { background: #ff7b7b; }
.sub { color: #8a8f98; font-size: 10pt; }
.sect { border-radius: 12px; padding: 12px 14px; background: rgba(255,255,255,0.035);
        border: 1px solid rgba(255,255,255,0.05); }
.sect.active { background: rgba(255,204,102,0.10); border: 1px solid rgba(255,204,102,0.55); }
.sec { font-weight: 800; font-size: 10.5pt; letter-spacing: 1px; color: #aeb4be; }
.sect.active .sec { color: #ffcc66; }
.hold { font-size: 9pt; font-weight: 700; color: #1b1b1b; background: #ffcc66; border-radius: 6px; padding: 1px 7px; }
.gl { font-family: monospace; font-size: 10.5pt; font-weight: 700; border-radius: 6px; padding: 1px 7px; min-width: 18px; }
.gl { background: linear-gradient(to bottom, rgba(255,255,255,0.20), rgba(255,255,255,0.09));
      box-shadow: inset 0 1px rgba(255,255,255,0.18), 0 1px 2px rgba(0,0,0,0.55); }
.gl.g-x, .gl.g-ci, .gl.g-tri, .gl.g-sq { font-size: 13pt; padding: 0 5px; border-radius: 999px; min-width: 24px;
      background: linear-gradient(to bottom, #3a3d45, #24262c); }
.plus { color: #6d727b; font-size: 10pt; }
.val { font-size: 11.5pt; color: #e4e4e4; }
"""

# cheat sheet: (section id, title, badge, rows); a row is (controls, description)
# controls: space-separated tokens; glyph tokens get their PlayStation colour, "+" and "/" stay plain
HELP_LEFT = [
    ("move", "Move", None, [("LS", "Cursor"), ("RS", "Scroll"), ("R2", "Hold: 3× faster"),
                            ("Touchpad", "Slide: cursor · two fingers: scroll")]),
    ("click", "Click", None, [("✕", "Click · Enter after D-pad"), ("□", "Right click"), ("L3", "Middle click")]),
    ("nav", "Navigate", None, [("D-pad", "Arrow keys"), ("○", "Back / Esc"), ("△", "Space · play / pause"),
                               ("L1 / R1", "Mouse back / forward")]),
    ("apps", "Apps & windows", None, [("Options", "App launcher"), ("Create", "Enter"), ("PS", "Fullscreen"),
                                      ("R3", "Close window"), ("Touchpad", "Press: keyboard on / off")]),
]
HELP_RIGHT = [
    ("l2", "Functions", "hold L2", [("L1 / R1", "Previous / next workspace"), ("↑ / ↓", "Volume up / down"),
                                    ("←", "Mute"), ("→", "Show / hide this sheet"), ("△", "f · fullscreen video"), ("□", "Ctrl+K · search box"), ("○", "t · theater mode"), ("Options", "Keyboard: auto ↔ manual"), ("PS", "Game mode")]),
    ("osk", "Keyboard", "while open", [("Touchpad", "Press: open / close the keyboard"), ("D-pad RS", "Move between keys"), ("✕", "Type key (hold repeats)"),
                                       ("□ / △", "Backspace / space"), ("R2", "Tap: Enter"), ("L2 + ↑ / ↓", "Move in the app's list (suggestions) · ✕ picks"), ("L2 + →", "Show / hide this sheet"),
                                       ("L3", "Shift (twice: caps lock)"),
                                       ("L1 / R1", "Text cursor ← / →"), ("R3", "Symbols"),
                                       ("Options", "Delete word"), ("L2 + Options", "Clear the whole field"), ("L2 + △ / □", "f (fullscreen) / Ctrl+K (search)"), ("R2", "Hold: mouse 3× faster (left stick)"), ("Create", "Tab"), ("○", "Close keyboard"),
                                       ("LS", "Mouse · ✕ clicks until D-pad")]),
    ("game", "Game mode", None, [("L2 + PS", "Give the controller to games / take it back")]),
]
GLYPH = {"✕": "g-x", "○": "g-ci", "△": "g-tri", "□": "g-sq"}
LEGEND = [("✕", "type"), ("□", "⌫"), ("△", "space"), ("R2", "tap enter · hold fast"), ("L2", "hold app list"),
          ("L3", "shift"), ("L1 R1", "← →"), ("Opt", "del word"), ("L2 + Opt", "clear"), ("○", "close")]

def glyphs(spec):
    box = Gtk.Box(spacing=4)
    for t in spec.split():
        l = Gtk.Label(label=t)
        if t in ("+", "/"): l.add_css_class("plus")
        else: l.add_css_class("gl"); l.add_css_class(GLYPH.get(t, "g-sh"))
        box.append(l)
    return box

# ---------------------------------------------------------------- GUI helpers (main thread)
def monitor_for_active():
    """Gdk monitor of the focused output"""
    try:
        name = None
        for m in json.loads(subprocess.run(["hyprctl", "monitors", "-j"], capture_output=True, text=True, timeout=1).stdout):
            if m.get("focused"): name = m["name"]
        ml = Gdk.Display.get_default().get_monitors()
        for i in range(ml.get_n_items()):
            m = ml.get_item(i)
            if m.get_connector() == name: return m
    except Exception: pass
    return None

VIRTUAL_KB = re.compile(r"^(hl-virtual-keyboard|ds5-desktop|power-button|sleep-button|lid-switch|video-bus|makima)|"
                        r"consumer-control|system-control|avrcp|openlogi-|ol-action|gamepad")
LAYOUT_SHORT = {"English (US)": "EN", "Croatian": "HR"}
def os_layout():
    """layout the real keyboards are on (same rule as the bar widget: the furthest-advanced one)"""
    try:
        kbs = [k for k in json.loads(subprocess.run(["hyprctl", "devices", "-j"], capture_output=True, text=True,
                                                    timeout=1).stdout)["keyboards"] if not VIRTUAL_KB.search(k["name"])]
        kb = max(kbs, key=lambda k: k.get("active_layout_index", 0))
        km = kb.get("active_keymap", "")
        return LAYOUT_SHORT.get(km, km.split(" ")[0][:3].upper()), km
    except Exception:
        return "?", ""

# ---------------------------------------------------------------- on-screen keyboard
class Osk:
    def __init__(self, app):
        self.app = app
        self.help = None
        self.visible = False
        self.explicit = False          # opened by the touchpad: only an explicit close hides it
        self.page = "abc"
        self.r, self.x = 2, 6.25       # highlight: row + x position (units) -> starts on "g"
        self.nav = True                # True: ✕ types the highlighted key ; False: ✕ is a mouse click
        self.shift_hold = False        # L2 held
        self.mods = set()              # sticky on-screen modifiers: shift ctrl alt
        self.caps = False
        self.held = None               # codes pressed by ✕ on a key
        self.enter_pending = False
        self.win = Gtk.Window(application=app, title="ds5-osk")
        LS.init_for_window(self.win); LS.set_namespace(self.win, "ds5-osk")
        LS.set_layer(self.win, LS.Layer.OVERLAY); LS.set_keyboard_mode(self.win, LS.KeyboardMode.NONE)
        LS.set_anchor(self.win, LS.Edge.BOTTOM, True); LS.set_margin(self.win, LS.Edge.BOTTOM, 24)
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.card.add_css_class("card"); self.card.add_css_class("osk")
        self.win.set_child(self.card)
        head = Gtk.Box(spacing=8); head.add_css_class("oskhead")
        hint = Gtk.Box(hexpand=True)
        self.legend = Adw.WrapBox(child_spacing=6, line_spacing=5, hexpand=True, valign=Gtk.Align.CENTER)
        self.legend.set_can_target(False)
        for keys, text in LEGEND:
            it = Gtk.Box(spacing=3); it.add_css_class("lg")
            it.append(glyphs(keys))
            t = Gtk.Label(label=text); t.add_css_class("lgt"); it.append(t)
            self.legend.append(it)
        # the legend wraps to the keyboard's width instead of widening it: a scroller that asks only for
        # its child's minimum width, never scrolls, and passes the child's height through
        lw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                propagate_natural_width=False, propagate_natural_height=True, hexpand=True)
        lw.set_child(self.legend); self.legendbox = lw
        self.appnote = Gtk.Label(xalign=0, hexpand=True, wrap=True, visible=False,
                                 label="L2 held:  ↑ ↓ move in the app's list  ·  ✕ picks  ·  → cheat sheet  ·  let go to type")
        self.appnote.add_css_class("appnote")
        hint.append(lw); hint.append(self.appnote)
        side = Gtk.Box(spacing=6, valign=Gtk.Align.START)
        self.pinchip = Gtk.Label(label="PIN"); self.pinchip.add_css_class("chip"); self.pinchip.add_css_class("pinned")
        self.pinchip.set_tooltip_text("Pinned: opened by hand, stays open until you close it (○)")
        self.modechip = Gtk.Button(); self.modechip.add_css_class("modebtn"); self.modechip.set_focusable(False)
        self.modechip.connect("clicked", lambda *_: STATE.toggle_auto())
        self.layoutchip = Gtk.Label(); self.layoutchip.add_css_class("chip"); self.layoutchip.add_css_class("layout")
        side.append(self.pinchip); side.append(self.modechip); side.append(self.layoutchip)
        head.append(hint); head.append(side)
        self.card.append(head)
        self.grid = None
        self.unit = UNIT
        self.size_css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.size_css, 801)
        self.build()

    def fit(self, m):
        """size the keys to the monitor it opens on (small screens, portrait / rotated monitors)"""
        if not m: return
        w = m.get_geometry().width                 # logical px, rotation and scale already applied
        total = SIDE_X + 3 * SIDE_K
        unit = max(30, min(UNIT_MAX, (w * 0.97 - 50) / total))
        if abs(unit - self.unit) < 0.5 and self.grid: return
        self.unit = unit; f = unit / UNIT
        self.size_css.load_from_data((
            f".k {{ min-height: {int(62 * f)}px; margin: {max(2, int(3 * f))}px; font-size: {15 * f:.1f}pt; }}"
            f".k.mod {{ font-size: {12 * f:.1f}pt; }}"
            f".badge {{ font-size: {max(6.5, 8 * f):.1f}pt; }}").encode())
        self.build()

    def build(self):
        if self.grid: self.card.remove(self.grid)
        g = Gtk.Grid(column_homogeneous=True, row_homogeneous=True)
        total = SIDE_X + 3 * SIDE_K
        g.set_size_request(int(total * self.unit), -1)
        self.keys = []                 # (row, x, w, label, act, button, label_widget)
        for r, x, w, label, act in layout_keys(self.page):
            b = Gtk.Button(); b.add_css_class("k"); b.set_focusable(False)
            if not act.startswith("c:") or act == "c: ": b.add_css_class("mod")
            # label with its controller hint underneath (stacked, so they never overlap)
            # label centred; controller hint as a small button in the bottom-right corner (below the label)
            ov = Gtk.Overlay(); lab = Gtk.Label(label=label); ov.set_child(lab)
            if act in BADGE:
                glyph, cls = BADGE[act]
                bl = Gtk.Label(label=glyph); bl.add_css_class("badge"); bl.add_css_class(cls)
                bl.set_halign(Gtk.Align.END); bl.set_valign(Gtk.Align.END); bl.set_can_target(False)
                ov.add_overlay(bl)
            b.set_child(ov)
            i = len(self.keys)
            b.connect("clicked", lambda _b, i=i: self.mouse_click(i))
            g.attach(b, round(x * COLS_PER_UNIT), r, round(w * COLS_PER_UNIT), 1)
            self.keys.append((r, x, w, label, act, b, lab))
        self.grid = g; self.card.append(g)
        self.cur = self.nearest(self.r, self.x)
        self.refresh()

    def nearest(self, r, x):
        cands = [i for i, k in enumerate(self.keys) if k[0] == r]
        return min(cands, key=lambda i: abs(self.keys[i][1] + self.keys[i][2] / 2 - x))

    # ---- drawing
    def shifted(self): return self.shift_hold or "shift" in self.mods
    def refresh(self):
        up = self.shifted() != self.caps
        for i, (r, x, w, label, act, b, lab) in enumerate(self.keys):
            if act.startswith("c:") and len(label) == 1 and label.isalpha():
                lab.set_label(label.upper() if up else label.lower())
            on = act.startswith("m:") and (act[2:] in self.mods or (act == "m:shift" and self.shift_hold)
                                           or (act == "m:caps" and self.caps))
            (b.add_css_class if on else b.remove_css_class)("on")
            hl = i == self.cur
            (b.add_css_class if hl else b.remove_css_class)("hl")
            (b.add_css_class if hl and not self.nav else b.remove_css_class)("dim")
        self.pinchip.set_visible(self.explicit)
        for c in ("auto", "manual"): self.modechip.remove_css_class(c)
        self.modechip.add_css_class("auto" if STATE.auto else "manual")
        self.modechip.set_label("AUTO" if STATE.auto else "MAN")
        self.modechip.set_tooltip_text(("AUTO: opens by itself on any text field, and by hand (touchpad)."
                                        if STATE.auto else "MANUAL: opens only by hand (touchpad).")
                                       + "  Click, or L2 + Options, to switch.")

    def set_app_nav(self, on):
        """L2 held: D-pad goes to the app (its suggestions / lists); the keyboard stays and waits"""
        (self.card.add_css_class if on else self.card.remove_css_class)("app")
        self.legendbox.set_visible(not on); self.appnote.set_visible(on)

    def tap_shift(self):
        """L3: tap = shift the next letter, second tap within 0.4 s = caps lock"""
        now = time.monotonic()
        if now - getattr(self, "_l3", 0) < 0.4:
            self.mods.discard("shift"); self.caps = not self.caps; self._l3 = 0
        else:
            self.mods.symmetric_difference_update({"shift"}); self._l3 = now
        self.refresh()

    def update_layout(self):
        short, full = os_layout()
        self.layoutchip.set_label(short)
        self.layoutchip.set_tooltip_text(f"OS layout: your keyboard layout is {full or 'unknown'} (Alt+Space switches). "
                                         "This keyboard types the same letters on either.")

    # ---- show / hide
    def show(self, explicit):
        if explicit: self.explicit = True
        if self.visible: self.refresh(); return
        m = monitor_for_active()
        if m: LS.set_monitor(self.win, m)
        self.fit(m)
        self.visible = True; self.nav = True; self.update_layout(); self.refresh()
        self.win.set_visible(True)
        if self.help: self.help.update()
        log("osk show", "explicit" if self.explicit else "auto")
    def hide(self, reason=""):
        if not self.visible: return
        self.release_held()
        self.visible = False; self.explicit = False; self.mods.clear(); self.shift_hold = False
        self.win.set_visible(False)
        if self.help: self.help.update()
        log("osk hide", reason)
    def toggle_explicit(self):
        if self.visible: self.hide("explicit")
        else: self.show(True)

    # ---- navigation
    def move(self, dr, dc):
        self.nav = True
        r, x, w = self.keys[self.cur][:3]
        if dc:
            row = sorted((i for i, k in enumerate(self.keys) if k[0] == r), key=lambda i: self.keys[i][1])
            self.cur = row[(row.index(self.cur) + dc) % len(row)]
            self.x = self.keys[self.cur][1] + self.keys[self.cur][2] / 2
        if dr:
            rows = max(k[0] for k in self.keys) + 1
            self.r = (r + dr) % rows
            self.cur = self.nearest(self.r, self.x)     # self.x: where the column started, so up/down keeps it
        self.r = self.keys[self.cur][0]
        self.refresh()

    # ---- typing
    def act_codes(self, act):
        """(codes, unicode_text) for an action, applying shift / caps / sticky modifiers"""
        modcodes = [code for m, code in (("ctrl", CTRL), ("alt", ALT)) if m in self.mods]
        sh = [SHIFT] if self.shifted() else []
        if act.startswith("k:"): return modcodes + sh + [getattr(K, "KEY_" + act[2:])], None
        if act.startswith("x:"): return [getattr(K, "KEY_" + n) for n in act[2:].split("+")], None
        ch = act[2:]
        if ch.isalpha():
            ch = ch.upper() if self.shifted() != self.caps else ch.lower()
        if modcodes:   # ctrl+c etc: use the base key
            base = char_codes(ch.lower())
            return (modcodes + sh + base[-1:], None) if base else (None, None)
        codes = char_codes(ch)
        return (codes, None) if codes else (None, ch)

    def press(self, act):
        """✕ down / mouse click on a key. Returns True if the key was Enter."""
        if act == "page":
            self.page = "sym" if self.page == "abc" else "abc"; self.build(); return False
        if act == "hide": self.hide("hide key"); return False
        if act == "clear": self.clear(); return False
        if act.startswith("m:"):
            m = act[2:]
            if m == "caps": self.caps = not self.caps
            else: self.mods.symmetric_difference_update({m})
            self.refresh(); return False
        codes, text = self.act_codes(act)
        if codes: OUT.down(codes); self.held = codes
        elif text: subprocess.Popen(["wtype", text])
        if self.mods: self.mods.clear(); self.refresh()
        return act == "k:ENTER"

    def clear(self):
        """empty the whole field: select all, delete"""
        self.mods.clear(); self.refresh()
        OUT.tap([CTRL, K.KEY_A]); OUT.tap([K.KEY_BACKSPACE])

    def release_held(self):
        if self.held: OUT.up(self.held); self.held = None

    def cross(self, down):
        """✕ in keyboard layer (only called when self.nav)"""
        if down:
            self.keys[self.cur][5].add_css_class("pressed")
            self.enter_pending = self.press(self.keys[self.cur][4])
        else:
            for k in self.keys: k[5].remove_css_class("pressed")
            self.release_held()
            if self.enter_pending: self.after_enter()
            self.enter_pending = False

    def mouse_click(self, i):
        self.cur = i; self.r = self.keys[i][0]; self.x = self.keys[i][1] + self.keys[i][2] / 2
        enter = self.press(self.keys[i][4])
        self.release_held()
        if enter: self.after_enter()
        if self.visible: self.refresh()

    def after_enter(self):
        if not self.explicit: self.hide("enter")

    def key(self, code, down):
        """a plain key from a controller button (backspace, space, arrows ...) with shift if L2 is held"""
        codes = ([SHIFT] if self.shift_hold and code != K.KEY_BACKSPACE else []) + [code]
        (OUT.down if down else OUT.up)(codes)

    def page_toggle(self):
        self.page = "sym" if self.page == "abc" else "abc"; self.build()

# ---------------------------------------------------------------- cheat sheet
class Help:
    def __init__(self, app, osk):
        self.win = None; self.app = app; self.osk = osk
        self.l2 = False
        self.sections = {}
    def toggle(self):
        if self.win: self.win.destroy(); self.win = None; return
        w = Gtk.Window(application=self.app, title="DualSense controls")
        LS.init_for_window(w); LS.set_namespace(w, "ds5-help")
        LS.set_layer(w, LS.Layer.OVERLAY); LS.set_keyboard_mode(w, LS.KeyboardMode.NONE)
        LS.set_anchor(w, LS.Edge.TOP, True); LS.set_anchor(w, LS.Edge.RIGHT, True)
        LS.set_margin(w, LS.Edge.TOP, 40); LS.set_margin(w, LS.Edge.RIGHT, 20)
        m = monitor_for_active()
        if m: LS.set_monitor(w, m)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        card.add_css_class("card"); card.add_css_class("helpcard")
        head = Gtk.Box(spacing=12)
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        t = Gtk.Label(label="DualSense Controls", xalign=0); t.add_css_class("title")
        s = Gtk.Label(label="The highlighted box is what the controller does right now.", xalign=0); s.add_css_class("sub")
        tb.append(t); tb.append(s)
        self.mode = Gtk.Label(); self.mode.add_css_class("mode"); self.mode.set_valign(Gtk.Align.CENTER)
        x = Gtk.Button(label="✕"); x.add_css_class("close"); x.set_valign(Gtk.Align.CENTER); x.set_focusable(False)
        x.connect("clicked", lambda *_: self.toggle())
        head.append(tb); head.append(self.mode); head.append(x); card.append(head)
        cols = Gtk.Box(spacing=14)
        keycol = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.sections = {}
        for data in (HELP_LEFT, HELP_RIGHT):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            for sid, title, badge, rows in data:
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9); box.add_css_class("sect")
                h = Gtk.Box(spacing=8)
                tl = Gtk.Label(label=title.upper(), xalign=0); tl.add_css_class("sec"); h.append(tl)
                if badge: hb = Gtk.Label(label=badge); hb.add_css_class("hold"); h.append(hb)
                box.append(h)
                g = Gtk.Grid(column_spacing=14, row_spacing=6)
                for i, (k, v) in enumerate(rows):
                    cell = glyphs(k); keycol.add_widget(cell)
                    lv = Gtk.Label(label=v, xalign=0); lv.add_css_class("val")
                    g.attach(cell, 0, i, 1, 1); g.attach(lv, 1, i, 1, 1)
                box.append(g); col.append(box); self.sections[sid] = box
            cols.append(col)
        card.append(cols)
        w.set_child(card); w.present(); self.win = w
        self.update()
    def set_l2(self, held):
        self.l2 = held; self.update()
    def update(self):
        if not self.win: return
        if STATE.game: active, label, cls = {"game"}, "GAME MODE", "game"
        elif self.osk.visible: active, label, cls = {"osk"}, "KEYBOARD", "kb"
        elif self.l2: active, label, cls = {"l2"}, "DESKTOP · L2", ""
        else: active, label, cls = {"move", "click", "nav", "apps"}, "DESKTOP", ""
        for sid, box in self.sections.items():
            (box.add_css_class if sid in active else box.remove_css_class)("active")
        for c in ("kb", "game"): self.mode.remove_css_class(c)
        if cls: self.mode.add_css_class(cls)
        self.mode.set_label(label)

# ---------------------------------------------------------------- text-focus watcher (fcitx5)
class FocusWatch:
    """Polls fcitx5 DebugInfo: an input context with focus:1 means a text field has keyboard focus."""
    def __init__(self, osk, active):
        self.osk, self.active = osk, active
        self.focused = None            # id of the focused input context, or None
        self.lost_at = None
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        GLib.timeout_add(FOCUS_POLL_MS, self.poll)
    def poll(self):
        self.bus.call("org.fcitx.Fcitx5", "/controller", "org.fcitx.Fcitx.Controller1", "DebugInfo",
                      None, GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 1000, None, self.done)
        return True
    def done(self, bus, res):
        try: info = bus.call_finish(res).unpack()[0]
        except Exception: return
        ic = None
        for line in info.splitlines():
            if "focus:1" in line and line.strip().startswith("IC ["):
                ic = line.split("[", 1)[1].split("]", 1)[0]
        now = time.monotonic()
        if ic and ic != self.focused:
            self.focused = ic; self.lost_at = None
            if not self.osk.visible and STATE.auto and self.active.get("class") not in NO_AUTO_SHOW and not STATE.game:
                self.osk.show(False)
        elif ic:
            self.lost_at = None
        elif self.focused is not None:
            if self.lost_at is None: self.lost_at = now
            elif now - self.lost_at >= HIDE_DEBOUNCE:
                self.focused = None; self.lost_at = None
                if self.osk.visible and not self.osk.explicit: self.osk.hide("focus left")

# ---------------------------------------------------------------- Hyprland events (socket2)
def watch_hypr(active, osk):
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    path = os.path.join(RUN, "hypr", sig or "", ".socket2.sock")
    try:
        aw = json.loads(subprocess.run(["hyprctl", "activewindow", "-j"], capture_output=True, text=True).stdout or "{}")
        active["class"] = aw.get("class")
    except Exception: pass
    while True:
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.connect(path)
            buf = b""
            while True:
                d = s.recv(4096)
                if not d: break
                buf += d
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.startswith(b"activewindow>>"):
                        active["class"] = line[14:].decode(errors="ignore").split(",", 1)[0]
                    elif line.startswith(b"activelayout>>") and osk.visible:
                        ui(osk.update_layout)
        except Exception: pass
        time.sleep(2)

# ---------------------------------------------------------------- controller thread
class State:
    game = False
    auto = True
    osk = None
    def load(self):
        try: self.auto = bool(json.load(open(SETTINGS)).get("auto", True))
        except Exception: self.auto = True
    def toggle_auto(self):
        self.auto = not self.auto
        try:
            os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
            json.dump({"auto": self.auto}, open(SETTINGS, "w"))
        except OSError as ex: log("settings:", ex)
        log("keyboard auto", self.auto)
        notify("Keyboard: AUTO (text fields + touchpad)" if self.auto else "Keyboard: MANUAL (touchpad only)")
        if self.osk:
            if not self.auto and self.osk.visible and not self.osk.explicit: self.osk.hide("manual mode")
            self.osk.refresh()
STATE = State(); STATE.load()

def norm(v):
    d = v - 128; a = abs(d)
    if a <= DEADZONE: return 0.0
    return (1 if d > 0 else -1) * min(1.0, (a - DEADZONE) / (127 - DEADZONE))
def shape(x, c): return (1 if x > 0 else -1) * abs(x) ** c if x else 0.0
def ui(fn, *a): GLib.idle_add(lambda: (fn(*a), False)[1])

def notify(msg):
    subprocess.Popen(["notify-send", "-a", "DualSense", "-t", "2500", msg])

class Touchpad:
    """DS5 touchpad, grabbed: press = keyboard toggle (never a click), 1 finger = cursor, 2 fingers = scroll"""
    def __init__(self, wheel, osk):
        self.wheel, self.osk = wheel, osk
        self.x = self.y = None; self.last = None
        self.touch = self.two = self.pressed = False
    def event(self, ev):
        if ev.type == K.EV_KEY:
            if ev.code == K.BTN_LEFT:
                self.pressed = ev.value == 1
                if ev.value == 1 and not STATE.game: ui(self.osk.toggle_explicit)
            elif ev.code == K.BTN_TOUCH: self.touch = ev.value == 1; self.last = None
            elif ev.code == K.BTN_TOOL_DOUBLETAP: self.two = ev.value == 1; self.last = None
        elif ev.type == K.EV_ABS:
            if ev.code == K.ABS_X: self.x = ev.value
            elif ev.code == K.ABS_Y: self.y = ev.value
        elif ev.type == K.EV_SYN and ev.code == K.SYN_REPORT:
            if not self.touch or self.pressed or self.x is None or STATE.game:
                self.last = None; return
            if self.last:
                dx, dy = self.x - self.last[0], self.y - self.last[1]
                if self.two:
                    # fingers down = scroll down (same rule as the stick)
                    self.wheel.add(sv=-dy * TP_SCROLL * (-1 if INVERT_SCROLL else 1), sh=dx * TP_SCROLL)
                else:
                    gain = min(TP_MAX_GAIN, TP_GAIN * (1 + TP_ACCEL * math.hypot(dx, dy)))
                    self.wheel.add(dx * gain, dy * gain)
                self.wheel.flush()
            self.last = (self.x, self.y)

class Pad(threading.Thread):
    def __init__(self, osk, help_, active):
        super().__init__(daemon=True)
        self.osk, self.help, self.active = osk, help_, active
        self.gp = self.tp = None; self.held = {}
    def find(self):
        gp = tp = None
        for p in evdev.list_devices():
            try: d = evdev.InputDevice(p)
            except OSError: continue
            if d.name.endswith(PAD_NAME): gp = d
            elif d.name.endswith(PAD_NAME + " Touchpad"): tp = d
            else: d.close()
        return gp, tp
    def grab(self, on):
        for d in (self.gp, self.tp):
            try:
                if d: d.grab() if on else d.ungrab()
            except OSError: pass
    def run(self):
        while True:
            gp, tp = self.find()
            if not gp: time.sleep(2); continue
            try:
                self.gp, self.tp = gp, tp
                if not STATE.game: self.grab(True)
                log("controller", gp.path, "touchpad", tp.path if tp else None)
                self.loop(gp, tp)
            except OSError as ex:
                log("controller gone:", ex)
            except Exception:
                traceback.print_exc()
            OUT.release_all(); self.held.clear()
            for d in (gp, tp):
                try: d and d.close()
                except Exception: pass
            self.gp = self.tp = None
            time.sleep(1)

    def loop(self, gp, tp):
        ax = {K.ABS_X: 128, K.ABS_Y: 128, K.ABS_RX: 128, K.ABS_RY: 128}
        hat = {K.ABS_HAT0X: 0, K.ABS_HAT0Y: 0}
        self.l2 = self.r2 = False
        self.mode = "mouse"            # desktop ✕: "keys" after D-pad, "mouse" after left stick
        wheel = Wheel()
        pad = Touchpad(wheel, self.osk)
        nav_dir = None; nav_next = 0.0     # keyboard highlight repeat (D-pad)
        rs_next = 0.0                      # keyboard highlight repeat (right stick)
        dt = 1.0 / HZ
        fds = {gp.fd: gp}
        if tp: fds[tp.fd] = tp
        next_tick = time.monotonic()
        while True:
            r, _, _ = select.select(list(fds), [], [], max(0, next_tick - time.monotonic()))
            for fd in r:
                dev = fds[fd]
                for ev in dev.read():
                    if dev is tp: pad.event(ev); continue
                    if ev.type == K.EV_ABS and ev.code in ax: ax[ev.code] = ev.value
                    elif ev.type == K.EV_ABS and ev.code in hat:
                        old = hat[ev.code]; hat[ev.code] = ev.value
                        neg, pos = ("LEFT", "RIGHT") if ev.code == K.ABS_HAT0X else ("UP", "DOWN")
                        if old: self.button({-1: neg, 1: pos}[old], False)
                        if ev.value: self.button({-1: neg, 1: pos}[ev.value], True)
                        nav_dir = None          # any D-pad change ends the highlight repeat (also with L2 held)
                        if self.osk.visible and not STATE.game and not self.l2 and ev.value:
                            d = {"LEFT": (0, -1), "RIGHT": (0, 1), "UP": (-1, 0), "DOWN": (1, 0)}[{-1: neg, 1: pos}[ev.value]]
                            ui(self.osk.move, *d)   # move at once, repeat while held
                            nav_dir = d; nav_next = time.monotonic() + NAV_DELAY
                    elif ev.type == K.EV_KEY and ev.code in BTN and ev.value in (0, 1):
                        if BTN[ev.code] == "L2" and ev.value == 1: nav_dir = None   # L2 takes the D-pad over
                        self.button(BTN[ev.code], ev.value == 1)
            now = time.monotonic()
            if now < next_tick: continue
            next_tick = now + dt
            if STATE.game: continue
            osk = self.osk.visible
            if nav_dir and osk and not self.l2 and now >= nav_next:
                ui(self.osk.move, *nav_dir); nav_next = now + NAV_RATE
            lx, ly, rx, ry = norm(ax[K.ABS_X]), norm(ax[K.ABS_Y]), norm(ax[K.ABS_RX]), norm(ax[K.ABS_RY])
            if lx or ly:
                if self.r2: self.r2moved = True
                self.mode = "mouse"
                if osk and self.osk.nav: self.osk.nav = False; ui(self.osk.refresh)
            m = BOOST if self.r2 else 1.0
            wheel.add(shape(lx, CURSOR_CURVE) * CURSOR_MAX * m * dt, shape(ly, CURSOR_CURVE) * CURSOR_MAX * m * dt)
            if osk:
                mag = max(abs(rx), abs(ry))
                if mag > 0.45 and now >= rs_next:
                    d = (0, 1 if rx > 0 else -1) if abs(rx) >= abs(ry) else (1 if ry > 0 else -1, 0)
                    if self.l2:                     # L2 held: up / down go to the app's list
                        if d[0]: OUT.tap([K.KEY_DOWN if d[0] > 0 else K.KEY_UP])
                    else: ui(self.osk.move, *d)
                    rs_next = now + STICK_NAV_SLOW - (STICK_NAV_SLOW - STICK_NAV_FAST) * min(1, (mag - 0.45) / 0.5)
                elif mag <= 0.45: rs_next = 0.0
            else:
                s = -1 if INVERT_SCROLL else 1
                wheel.add(sv=-shape(ry, SCROLL_CURVE) * SCROLL_MAX * m * dt * s,
                          sh=shape(rx, SCROLL_CURVE) * SCROLL_MAX * m * dt * s)
            wheel.flush()

    # ---- buttons
    def button(self, name, down):
        if name == "L2":
            self.l2 = down
            if not self.osk.visible: ui(self.help.set_l2, down)
        if name == "R2":
            self.r2 = down
            if down: self.r2moved = False
        if not down:
            h = self.held.pop(name, None)
            if callable(h): h()
            elif h: OUT.up(h)
            return
        if self.l2 and name == "PS":     # works in game mode too
            self.toggle_game(); return
        if STATE.game: return
        if self.osk.visible: return self.osk_button(name)
        if name in ("UP", "DOWN", "LEFT", "RIGHT") and not self.l2: self.mode = "keys"
        if name in ("L2", "R2"): return
        if self.l2 and name in FUNCTIONS:
            f = FUNCTIONS[name]
            if f == "help": ui(self.help.toggle)
            elif f == "game": self.toggle_game()
            elif f == "auto": ui(STATE.toggle_auto)
            else: self.clear_stray_mods(); OUT.down(f); self.held[name] = f
            return
        if name == "CROSS":
            codes = [K.KEY_ENTER] if self.mode == "keys" else [K.BTN_LEFT]
            OUT.down(codes); self.held[name] = codes; return
        codes = PER_APP.get(self.active.get("class"), {}).get(name) or DESKTOP.get(name)
        if codes: self.clear_stray_mods(); OUT.down(codes); self.held[name] = codes

    MODS = {K.KEY_LEFTSHIFT, K.KEY_RIGHTSHIFT, K.KEY_LEFTCTRL, K.KEY_LEFTALT, K.KEY_LEFTMETA}
    def clear_stray_mods(self):
        """safety net: a modifier down on ds5-desktop that no held button owns is stuck -> release it"""
        owned = {c for h in self.held.values() if isinstance(h, list) for c in h}
        for c in (OUT.down_keys & self.MODS) - owned:
            log("released stuck modifier", c); OUT.key(c, 0)

    def osk_button(self, name):
        o = self.osk
        if name == "L2":                             # hold: D-pad / ✕ go to the app
            ui(o.set_app_nav, True)
            self.held[name] = lambda: ui(o.set_app_nav, False); return
        if self.l2 and name in ("NORTH", "WEST"):    # same as hold L2 on the desktop: f / Ctrl+K
            codes = FUNCTIONS[name]; OUT.down(codes); self.held[name] = codes; return
        if self.l2 and name == "RIGHT": ui(self.help.toggle); return      # cheat sheet, same as desktop
        if self.l2 and name == "LEFT": OUT.down([K.KEY_MUTE]); self.held[name] = [K.KEY_MUTE]; return
        if self.l2 and name in ("UP", "DOWN", "CROSS"):
            code = {"UP": K.KEY_UP, "DOWN": K.KEY_DOWN, "CROSS": K.KEY_ENTER}[name]
            OUT.down([code])
            def rel(code=code):
                OUT.up([code])
                if code == K.KEY_ENTER: ui(o.after_enter)
            self.held[name] = rel; return
        if name == "CROSS":
            if o.nav:
                ui(o.cross, True); self.held[name] = lambda: ui(o.cross, False)
            else:                                   # cursor mode: plain left click
                OUT.down([K.BTN_LEFT]); self.held[name] = [K.BTN_LEFT]
            return
        simple = {"WEST": K.KEY_BACKSPACE, "NORTH": K.KEY_SPACE, "L1": K.KEY_LEFT, "R1": K.KEY_RIGHT,
                  "CREATE": K.KEY_TAB}
        if name in simple:
            code = simple[name]
            # codes fixed at press time: releasing L2 first must not leave Shift stuck down
            OUT.down([code]); self.held[name] = [code]; return
        if name == "OPTIONS" and self.l2:      # L2 + Options: clear the whole field
            OUT.tap([CTRL, K.KEY_A]); OUT.tap([K.KEY_BACKSPACE]); return
        if name == "OPTIONS":                       # delete previous word
            OUT.down([CTRL, K.KEY_BACKSPACE]); self.held[name] = [CTRL, K.KEY_BACKSPACE]; return
        if name == "R2":                             # tap: Enter ; hold + left stick: fast mouse
            def rel():
                if not self.r2moved: OUT.tap([K.KEY_ENTER]); ui(o.after_enter)
            self.held[name] = rel; return
        if name == "EAST": ui(o.hide, "○"); return
        if name == "L3": ui(o.tap_shift); return
        if name == "R3": ui(o.page_toggle); return
        if name == "PS": OUT.down([SUPER, K.KEY_F]); self.held[name] = [SUPER, K.KEY_F]; return

    def toggle_game(self):
        STATE.game = not STATE.game
        OUT.release_all(); self.held.clear()
        self.grab(not STATE.game)
        log("game mode", STATE.game)
        notify("Game mode: controller released (L2 + PS to take it back)" if STATE.game
               else "Desktop mode: the controller drives the PC")
        if STATE.game: ui(self.osk.hide, "game mode")
        ui(self.help.update)

# ---------------------------------------------------------------- control socket
def control(app, osk, help_):
    try: os.unlink(SOCK)
    except FileNotFoundError: pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); s.bind(SOCK)
    def on(_ch, _cond):
        cmd = s.recv(64).decode().strip()
        log("cmd", cmd)
        if cmd == "osk": osk.toggle_explicit()
        elif cmd == "help": help_.toggle()
        elif cmd == "game": PAD.toggle_game()
        elif cmd == "auto": STATE.toggle_auto()
        return True
    ch = GLib.IOChannel.unix_new(s.fileno())
    GLib.io_add_watch(ch, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, on)
    app._sock = s

PAD = None
def activate(app):
    global PAD
    app.hold()
    prov = Gtk.CssProvider(); prov.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, 800)
    active = {}
    osk = Osk(app); help_ = Help(app, osk); osk.help = help_; STATE.osk = osk
    threading.Thread(target=watch_hypr, args=(active, osk), daemon=True).start()
    FocusWatch(osk, active)
    control(app, osk, help_)
    PAD = Pad(osk, help_, active); PAD.start()
    log("ds5 ready")

if __name__ == "__main__":
    app = Gtk.Application(application_id="local.ds5", flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", activate)
    app.run([])
