"""Notices when any text field gets keyboard focus, through fcitx5.

fcitx5 sees every Wayland text-input (GTK, Qt, Chrome/Electron HTML inputs, address bars, file dialogs ...),
and its DebugInfo marks the focused input context with focus:1."""
import time

from gi.repository import Gio, GLib

from .config import FOCUS_POLL_MS, HIDE_DEBOUNCE


class TextFocusWatcher:
    def __init__(self, on_focus, on_blur):
        self._on_focus, self._on_blur = on_focus, on_blur
        self._focused = None            # id of the focused input context
        self._lost_at = None
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        GLib.timeout_add(FOCUS_POLL_MS, self._poll)

    def _poll(self):
        self._bus.call("org.fcitx.Fcitx5", "/controller", "org.fcitx.Fcitx.Controller1", "DebugInfo",
                       None, GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 1000, None, self._on_reply)
        return GLib.SOURCE_CONTINUE

    def _on_reply(self, bus, result):
        try:
            debug_info = bus.call_finish(result).unpack()[0]
        except GLib.Error:
            return                      # fcitx5 not running (yet)
        self.update(focused_input_context(debug_info), time.monotonic())

    def update(self, context, now):
        """A new field focused: on_focus at once. Focus gone: on_blur once it stayed gone HIDE_DEBOUNCE s."""
        if context:
            self._lost_at = None
            if context != self._focused:
                self._focused = context
                self._on_focus()
        elif self._focused is not None:
            if self._lost_at is None:
                self._lost_at = now
            elif now - self._lost_at >= HIDE_DEBOUNCE:
                self._focused = self._lost_at = None
                self._on_blur()


def focused_input_context(debug_info):
    """'  IC [e837...] program:x frontend:wayland_v2 cap:72 focus:1' -> 'e837...'"""
    focused = None
    for line in debug_info.splitlines():
        line = line.strip()
        if line.startswith("IC [") and "focus:1" in line:
            focused = line[4:].split("]", 1)[0]
    return focused
