import time

from gi.repository import Gtk
from gi.repository import Gtk4LayerShell as LayerShell

from .. import hyprland
from ..system import log
from ..ui.widgets import move_to_focused_monitor, overlay_window, set_class, styled
from .actions import CLEAR_FIELD, ENTER, HIDE, MODIFIER, SWITCH_PAGE
from .grid import KeyGrid, KeySizer
from .header import KeyboardHeader
from .highlight import Highlight
from .layout import OTHER_PAGE, place_keys
from .typist import Typist


class OnScreenKeyboard:
    """The keyboard window at the bottom of the focused monitor. GTK main thread only.

    Opened by hand (touchpad) it is pinned: only an explicit close hides it. Opened by a text field
    taking focus it also hides when the focus leaves, and after Enter."""

    def __init__(self, app, device, modes, on_visibility_change):
        self.visible = False
        self.pinned = False
        self.typing_mode = True          # ✕ types the highlighted key; False once the left stick moved the mouse
        self._modes = modes
        self._on_visibility_change = on_visibility_change
        self._page = "abc"
        self._typist = Typist(device)
        self._highlight = Highlight()
        self._enter_pending = False      # ✕ went down on Enter: act on it when ✕ comes up
        self._placed = []

        self._window = overlay_window(app, "ds5-osk", "ds5-osk", edges=[LayerShell.Edge.BOTTOM],
                                      margins={LayerShell.Edge.BOTTOM: 24})
        self._card = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "card", "osk")
        self._header = KeyboardHeader(on_mode_clicked=modes.toggle_auto_open)
        self._sizer = KeySizer()
        self._grid = KeyGrid(on_click=self._click)
        self._card.append(self._header.widget)
        self._card.append(self._grid.widget)
        self._window.set_child(self._card)
        self._build_keys()

    # ---- showing
    def show(self, pinned):
        self.pinned = self.pinned or pinned
        if self.visible:
            self.refresh()
            return
        monitor = move_to_focused_monitor(self._window)
        if monitor and self._sizer.fit(monitor.get_geometry().width):
            self._build_keys()
        self.visible = True
        self.typing_mode = True
        self._show_layout()
        self.refresh()
        self._window.set_visible(True)
        self._on_visibility_change()
        log("osk show", "explicit" if self.pinned else "auto")

    def hide(self, reason=""):
        if not self.visible:
            return
        self._typist.release()
        self._typist.sticky.clear()
        self.visible = self.pinned = False
        self._window.set_visible(False)
        self._on_visibility_change()
        log("osk hide", reason)

    def toggle_pinned(self):
        if self.visible:
            self.hide("explicit")
        else:
            self.show(pinned=True)

    def after_enter(self):
        """Enter usually submits the field: an auto-opened keyboard has done its job."""
        if not self.pinned:
            self.hide("enter")

    def auto_open_changed(self):
        if not self._modes.auto_open and not self.pinned:
            self.hide("manual mode")
        self.refresh()

    def layout_changed(self):
        if self.visible:
            self._show_layout()

    def show_app_list_mode(self, on):
        set_class(self._card, "app", on)
        self._header.show_app_list_note(on)

    # ---- controller
    def move(self, rows, columns):
        self.typing_mode = True
        self._highlight.move(rows, columns)
        self.refresh()

    def use_mouse_mode(self):
        if self.typing_mode:
            self.typing_mode = False
            self.refresh()

    def cross_down(self):
        self._grid.set_pressed(self._highlight.index)
        self._enter_pending = self._activate(self._highlight.index)

    def cross_up(self):
        self._grid.clear_pressed()
        self._typist.release()
        if self._enter_pending:
            self.after_enter()
        self._enter_pending = False

    def tap_shift(self):
        self._typist.tap_shift(time.monotonic())
        self.refresh()

    def toggle_page(self):
        self._page = OTHER_PAGE[self._page]
        self._build_keys()

    def clear_field(self):
        self._typist.clear_field()
        self.refresh()

    # ---- drawing
    def refresh(self):
        self._grid.paint(self._highlight.index, dimmed=not self.typing_mode, typist=self._typist)
        self._header.show_state(self.pinned, self._modes.auto_open)

    def _build_keys(self):
        self._placed = place_keys(self._page)
        self._grid.build(self._placed, self._sizer.unit)
        self._highlight.attach(self._placed)
        self.refresh()

    def _show_layout(self):
        self._header.show_layout(*hyprland.keyboard_layout())

    # ---- keys
    def _click(self, index):
        self._highlight.point_at(index)
        is_enter = self._activate(index)
        self._typist.release()
        if is_enter:
            self.after_enter()
        if self.visible:
            self.refresh()

    def _activate(self, index):
        """Press the key at index (typed keys stay down until released). True if it was Enter."""
        action = self._placed[index].key.action
        if action.kind == SWITCH_PAGE:
            self.toggle_page()
        elif action.kind == HIDE:
            self.hide("hide key")
        elif action.kind == CLEAR_FIELD:
            self.clear_field()
        elif action.kind == MODIFIER:
            self._typist.toggle(action.value)
            self.refresh()
        else:
            self._typist.press(action)
            self.refresh()
        return action == ENTER
