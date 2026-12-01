from gi.repository import Adw, Gtk      # Adw only for WrapBox; without Adw.init, so no Adwaita styling

from ..ui.widgets import controls, set_class, styled, text
from .layout import LEGEND

APP_LIST_NOTE = "L2 held:  ↑ ↓ move in the app's list  ·  ✕ picks  ·  → cheat sheet  ·  let go to type"


class KeyboardHeader:
    """Above the keys: the legend (or, while L2 is held, the app-list note) and the PIN / AUTO / EN chips."""

    def __init__(self, on_mode_clicked):
        self.widget = styled(Gtk.Box(spacing=8), "oskhead")
        self._legend = _legend()
        self._app_note = text(APP_LIST_NOTE, "appnote", xalign=0, hexpand=True, wrap=True)
        # A stack is as tall as its tallest page, so swapping legend <-> note never moves the keys below.
        self._hints = Gtk.Stack(hexpand=True, vhomogeneous=True, hhomogeneous=True,
                                transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self._hints.add_child(self._legend)
        self._hints.add_child(self._app_note)

        self._pin = text("PIN", "chip", "pinned",
                         tooltip_text="Pinned: opened by hand, stays open until you close it (○)")
        self._mode = styled(Gtk.Button(focusable=False), "modebtn")
        self._mode.connect("clicked", lambda _button: on_mode_clicked())
        self._layout = text("", "chip", "layout")
        chips = Gtk.Box(spacing=6, valign=Gtk.Align.START)
        for chip in (self._pin, self._mode, self._layout):
            chips.append(chip)

        self.widget.append(self._hints)
        self.widget.append(chips)

    def show_state(self, pinned, auto_open):
        self._pin.set_visible(pinned)
        set_class(self._mode, "auto", auto_open)
        set_class(self._mode, "manual", not auto_open)
        self._mode.set_label("AUTO" if auto_open else "MAN")
        self._mode.set_tooltip_text(
            ("AUTO: opens by itself on any text field, and by hand (touchpad)." if auto_open
             else "MANUAL: opens only by hand (touchpad).") + "  Click, or L2 + Options, to switch.")

    def show_app_list_note(self, on):
        self._hints.set_visible_child(self._app_note if on else self._legend)

    def show_layout(self, short, full):
        self._layout.set_label(short)
        self._layout.set_tooltip_text(f"OS layout: your keyboard layout is {full or 'unknown'} (Alt+Space switches). "
                                      "This keyboard types the same letters on either.")


def _legend():
    """Bubbles that wrap like flex-wrap: one row on a big screen, more on a small or rotated one."""
    wrap = Adw.WrapBox(child_spacing=6, line_spacing=5, hexpand=True, valign=Gtk.Align.CENTER, can_target=False)
    for spec, meaning in LEGEND:
        bubble = styled(Gtk.Box(spacing=3), "lg")
        bubble.append(controls(spec))
        bubble.append(text(meaning, "lgt"))
        wrap.append(bubble)
    # Asks only for the bubbles' minimum width, so the legend wraps to the keys instead of widening the card.
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                  propagate_natural_width=False, propagate_natural_height=True, hexpand=True)
    scroller.set_child(wrap)
    return scroller
