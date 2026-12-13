"""Top-right popover that says what just changed, above everything, fullscreen games included."""
import time

import cairo
from gi.repository import GLib, Gtk
from gi.repository import Gtk4LayerShell as LayerShell

from .widgets import CORNER_GAP, controls, move_to_focused_monitor, overlay_window, set_class, styled, text

KINDS = ("game", "desktop", "keyboard", "lights", "mic", "lost")
SIZE = (360, 165)       # every toast, whatever it says: fits the widest (keyboard) and tallest (a switch) one


class Toast:
    """One window, reused. A new announcement replaces the one on screen and restarts its countdown, so a
    burst of events (L2 + PS mashed) never stacks windows: it shows the last state, for the full time.

    Clicks pass through it (empty input region) and it never takes keyboard focus, so it cannot get in a
    game's way. GTK main thread only."""

    def __init__(self, app):
        self._app = app
        self._window = self._card = self._body = self._countdown = None
        self._timer = None
        self._shown_at, self._seconds = 0.0, 1.0

    def show(self, announcement):
        if not self._window:
            self._build()
        self._fill(announcement)
        move_to_focused_monitor(self._window)       # the game's monitor; remaps the window if it moved
        self._window.set_visible(True)
        self._shown_at, self._seconds = time.monotonic(), announcement.seconds
        self._countdown.set_fraction(1.0)
        self._cancel_timer()
        self._timer = GLib.timeout_add(int(announcement.seconds * 1000), self._expire)

    def hide(self):
        self._cancel_timer()
        if self._window:
            self._window.set_visible(False)

    def _fill(self, announcement):
        for kind in KINDS:
            set_class(self._card, kind, kind == announcement.kind)
        while child := self._body.get_first_child():
            self._body.remove(child)
        self._body.append(text(announcement.label.upper(), "toastlabel", xalign=0))
        if announcement.options:
            self._body.append(_switch(announcement.options, announcement.current))
        else:
            self._body.append(text(announcement.headline, "toasthead", xalign=0))
        hint = Gtk.Box(spacing=6)
        if announcement.keys:
            hint.append(controls(announcement.keys))
        hint.append(text(announcement.hint, "toasthint"))
        self._body.append(hint)

    def _cancel_timer(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None

    def _expire(self):
        self._timer = None                      # this source ends by returning REMOVE; don't remove it twice
        self._window.set_visible(False)
        return GLib.SOURCE_REMOVE

    def _tick(self, _widget, _clock):
        """Runs once per frame while the toast is on screen: the bar shrinks to nothing as it times out."""
        left = 1 - (time.monotonic() - self._shown_at) / self._seconds
        self._countdown.set_fraction(max(0.0, left))
        return GLib.SOURCE_CONTINUE

    def _build(self):
        window = overlay_window(self._app, "DualSense", "ds5-toast",
                                edges=[LayerShell.Edge.TOP, LayerShell.Edge.RIGHT],
                                margins={LayerShell.Edge.TOP: CORNER_GAP, LayerShell.Edge.RIGHT: CORNER_GAP})
        window.connect("map", _let_clicks_through)
        self._body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, vexpand=True)
        self._countdown = styled(Gtk.ProgressBar(fraction=1.0), "countdown")
        self._card = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16), "card", "toast")
        self._card.append(self._body)
        self._card.append(self._countdown)
        self._card.set_size_request(*SIZE)
        self._card.add_tick_callback(self._tick)
        window.set_child(self._card)
        self._window = window


def _switch(options, current):
    """Both states side by side, the current one lit: a segmented control you can't click."""
    switch = styled(Gtk.Box(homogeneous=True), "switch")
    for index, option in enumerate(options):
        switch.append(styled(text(option, "opt"), *(("on",) if index == current else ())))
    return switch


def _let_clicks_through(window):
    surface = window.get_surface()
    if surface:
        surface.set_input_region(cairo.Region())
