"""What the cheat sheet says. A row is (controls, meaning); controls are space-separated keycaps."""
from dataclasses import dataclass

from ..modes import Mode


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    badge: str | None           # pill next to the title, e.g. "hold L2"
    rows: list


LEFT_COLUMN = [
    Section("move", "Move", None, [
        ("LS", "Cursor"), ("RS", "Scroll"), ("R2", "Hold: 3× faster"),
        ("Touchpad", "Slide: cursor · two fingers: scroll")]),
    Section("click", "Click", None, [
        ("✕", "Click · Enter after D-pad"), ("□", "Right click"), ("L3", "Middle click")]),
    Section("nav", "Navigate", None, [
        ("D-pad", "Arrow keys"), ("○", "Back / Esc"), ("△", "Space · play / pause"),
        ("L1 / R1", "Mouse back / forward")]),
    Section("apps", "Apps & windows", None, [
        ("Options", "App launcher"), ("Create", "Enter"), ("PS", "Fullscreen"), ("R3", "Close window"),
        ("Touchpad", "Press: keyboard on / off")]),
]
RIGHT_COLUMN = [
    Section("l2", "Functions", "hold L2", [
        ("L1 / R1", "Previous / next workspace"), ("↑ / ↓", "Volume up / down"), ("←", "Mute"),
        ("→", "Show / hide this sheet"), ("△", "f · fullscreen video"), ("□", "Ctrl+K · search box"),
        ("○", "t · theater mode"), ("Options", "Keyboard: auto ↔ manual"), ("Create", "Controller lights on / off"),
        ("Touchpad", "Press · talk: app's mic button, or dictate"),
        ("PS", "Next mode: desktop, PS5 game, Xbox game")]),
    Section("osk", "Keyboard", "while open", [
        ("Touchpad", "Press: open / close the keyboard"), ("D-pad RS", "Move between keys"),
        ("✕", "Type key (hold repeats)"), ("□ / △", "Backspace / space"), ("R2", "Tap: Enter"),
        ("L2 + ↑ / ↓", "Move in the app's list (suggestions) · ✕ picks"), ("L2 + →", "Show / hide this sheet"),
        ("L3", "Shift (twice: caps lock)"), ("L1 / R1", "Text cursor ← / →"), ("R3", "Symbols"),
        ("Options", "Delete word"), ("L2 + Options", "Clear the whole field"),
        ("L2 + △ / □", "f (fullscreen) / Ctrl+K (search)"), ("R2", "Hold: mouse 3× faster (left stick)"),
        ("Create", "Tab"), ("○", "Close keyboard"), ("LS", "Mouse · ✕ clicks until D-pad")]),
    Section("game", "Game modes", None, [
        ("L2 + PS", "Next: Desktop → PS5 game → Xbox game")]),
]

DESKTOP_SECTIONS = {"move", "click", "nav", "apps"}


def current_layer(mode, keyboard_open, l2_held):
    """(sections to highlight, mode pill label, mode pill css class)."""
    if mode is not Mode.DESKTOP:
        return {"game"}, mode.label.upper(), "game"
    if keyboard_open:
        return {"osk"}, "KEYBOARD", "kb"
    if l2_held:
        return {"l2"}, "DESKTOP · L2", None
    return DESKTOP_SECTIONS, "DESKTOP", None
