"""Where the keys are. The main block is 15 units wide; the navigation block sits right of it."""
from dataclasses import dataclass

from .actions import CLEAR, ENTER, HIDE_KEYBOARD, PAGE, SPACE, Action, char, chord, key, modifier


@dataclass(frozen=True)
class Key:
    label: str
    action: Action
    width: float = 1.0


@dataclass(frozen=True)
class PlacedKey:
    row: int
    x: float                            # left edge, in units
    key: Key

    @property
    def centre(self):
        return self.x + self.key.width / 2


def _row(*items):
    """Single characters become plain one-unit keys."""
    return [item if isinstance(item, Key) else Key(item, char(item)) for item in items]


def _bottom_row(page_label):
    return [Key("Ctrl", modifier("ctrl"), 1.25), Key("Alt", modifier("alt"), 1.25), Key(page_label, PAGE, 1.5),
            Key("Space", SPACE, 7.5), Key("Copy", chord("LEFTCTRL", "C"), 1.75),
            Key("Paste", chord("LEFTCTRL", "V"), 1.75)]


ESC, BACKSPACE = Key("Esc", key("ESC")), Key("⌫", key("BACKSPACE"), 2)
TAB, CAPS = Key("Tab", key("TAB"), 1.5), Key("Caps", modifier("caps"), 1.75)
RETURN = Key("Enter", ENTER, 2.25)
LEFT_SHIFT, RIGHT_SHIFT = Key("Shift", modifier("shift"), 2.25), Key("Shift", modifier("shift"), 1.75)

PAGES = {
    "abc": [
        _row(ESC, *"1234567890", "-", "=", BACKSPACE),
        _row(TAB, *"qwertyuiop", "š", "đ", Key("ž", char("ž"), 1.5)),
        _row(CAPS, *"asdfghjkl", "č", "ć", RETURN),
        _row(LEFT_SHIFT, *"zxcvbnm", ",", ".", "/", "'", RIGHT_SHIFT),
        _bottom_row("?123"),
    ],
    "sym": [
        _row(ESC, *"!@#$%^&*()", "_", "+", BACKSPACE),
        _row(TAB, *"`~[]{}<>\\|", "€", "°", Key("§", char("§"), 1.5)),
        _row(CAPS, *";:'\"-=+/?…–", RETURN),
        _row(LEFT_SHIFT, *(Key(f"F{n}", key(f"F{n}")) for n in range(2, 13)), RIGHT_SHIFT),
        _bottom_row("abc"),
    ],
}
OTHER_PAGE = {"abc": "sym", "sym": "abc"}

SIDE_X, SIDE_KEY = 15.5, 1.25
SIDE_BLOCK = [
    [Key("Home", key("HOME"), SIDE_KEY), Key("End", key("END"), SIDE_KEY), Key("Del", key("DELETE"), SIDE_KEY)],
    [Key("PgUp", key("PAGEUP"), SIDE_KEY), Key("PgDn", key("PAGEDOWN"), SIDE_KEY),
     Key("Undo", chord("LEFTCTRL", "Z"), SIDE_KEY)],
    [Key("Hide", HIDE_KEYBOARD, 3 * SIDE_KEY)],
    [Key("Clear", CLEAR, SIDE_KEY), Key("↑", key("UP"), SIDE_KEY), Key("Sel all", chord("LEFTCTRL", "A"), SIDE_KEY)],
    [Key("←", key("LEFT"), SIDE_KEY), Key("↓", key("DOWN"), SIDE_KEY), Key("→", key("RIGHT"), SIDE_KEY)],
]
TOTAL_WIDTH = SIDE_X + 3 * SIDE_KEY

# The controller button that does the same as an on-screen key, shown in the key's corner.
BADGES = {key("BACKSPACE"): "□", SPACE: "△", ENTER: "tap R2", modifier("shift"): "L3", modifier("caps"): "L3 ×2",
          PAGE: "R3", key("TAB"): "Create", HIDE_KEYBOARD: "○", key("LEFT"): "L1", key("RIGHT"): "R1"}

# The legend above the keys: (controls, what they do), as terse as possible.
LEGEND = [("✕", "type"), ("□", "⌫"), ("△", "space"), ("R2", "tap enter · hold fast"), ("L2", "hold app list"),
          ("L3", "shift"), ("L1 R1", "← →"), ("Opt", "del word"), ("L2 + Opt", "clear"), ("○", "close")]


def place_keys(page):
    """Every key of a page with its row and left edge; rows run left to right."""
    placed = []
    for row, (main, side) in enumerate(zip(PAGES[page], SIDE_BLOCK, strict=True)):
        placed += _place(row, 0.0, main) + _place(row, SIDE_X, side)
    return placed


def _place(row, x, keys):
    placed = []
    for key_ in keys:
        placed.append(PlacedKey(row, x, key_))
        x += key_.width
    return placed
