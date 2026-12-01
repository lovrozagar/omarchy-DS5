from gi.repository import Gdk, Gtk

from ..ui.style import STYLE_PRIORITY
from ..ui.widgets import button_classes, set_class, styled, text
from .layout import BADGES, TOTAL_WIDTH

CSS_UNIT = 56                   # key size (px per unit) the stylesheet is written for
MIN_UNIT, MAX_UNIT = 30, 72
SCREEN_SHARE, CARD_PADDING = 0.97, 50
COLUMNS_PER_UNIT = 4            # grid resolution: quarter units


class KeySizer:
    """Scales the keys to the monitor's width, so small, portrait and rotated screens fit too."""

    def __init__(self):
        self.unit = CSS_UNIT
        self._css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self._css, STYLE_PRIORITY + 1)
        self._load(self.unit)

    def fit(self, monitor_width):
        """True if the unit changed (the keys need building again)."""
        unit = max(MIN_UNIT, min(MAX_UNIT, (monitor_width * SCREEN_SHARE - CARD_PADDING) / TOTAL_WIDTH))
        if abs(unit - self.unit) < 0.5:
            return False
        self.unit = unit
        self._load(unit)
        return True

    def _load(self, unit):
        scale = unit / CSS_UNIT
        self._css.load_from_data((
            f".k {{ min-height: {int(62 * scale)}px; margin: {max(2, int(3 * scale))}px; font-size: {15 * scale:.1f}pt; }}"
            f".k.mod {{ font-size: {12 * scale:.1f}pt; }}"
            f".badge {{ font-size: {max(6.5, 8 * scale):.1f}pt; }}").encode())


class KeyGrid:
    """The key buttons; paints highlight, pressed, active-modifier and letter-case state onto them."""

    def __init__(self, on_click):
        self.widget = Gtk.Box()
        self._on_click = on_click
        self._buttons, self._labels, self._placed = [], [], []

    def build(self, placed_keys, unit):
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True)
        grid.set_size_request(int(TOTAL_WIDTH * unit), -1)
        self._placed, self._buttons, self._labels = placed_keys, [], []
        for index, placed in enumerate(placed_keys):
            button, label = self._key_button(index, placed.key)
            grid.attach(button, round(placed.x * COLUMNS_PER_UNIT), placed.row,
                        round(placed.key.width * COLUMNS_PER_UNIT), 1)
            self._buttons.append(button)
            self._labels.append(label)
        if child := self.widget.get_first_child():
            self.widget.remove(child)
        self.widget.append(grid)

    def paint(self, highlighted, dimmed, typist):
        for index, (placed, button, label) in enumerate(zip(self._placed, self._buttons, self._labels, strict=True)):
            action = placed.key.action
            if action.is_letter:
                label.set_label(action.value.upper() if typist.uppercase else action.value.lower())
            set_class(button, "on", action.kind == "modifier" and typist.is_on(action.value))
            set_class(button, "hl", index == highlighted)
            set_class(button, "dim", index == highlighted and dimmed)

    def set_pressed(self, index):
        self._buttons[index].add_css_class("pressed")

    def clear_pressed(self):
        for button in self._buttons:
            button.remove_css_class("pressed")

    def _key_button(self, index, key):
        """Label centred; the matching controller button as a small keycap in the bottom-right corner."""
        button = styled(Gtk.Button(focusable=False), "k")
        if key.action.is_function_key:
            button.add_css_class("mod")
        label = Gtk.Label(label=key.label)
        face = Gtk.Overlay(child=label)
        if key.action in BADGES:
            glyph = BADGES[key.action]
            face.add_overlay(text(glyph, "badge", *button_classes(glyph),
                                  halign=Gtk.Align.END, valign=Gtk.Align.END, can_target=False))
        button.set_child(face)
        button.connect("clicked", lambda _button: self._on_click(index))
        return button, label
