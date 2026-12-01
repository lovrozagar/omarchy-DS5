"""Hyprland: the focused monitor, the keyboard layout, and the live event stream (socket2)."""
import os
import re
import socket
import threading
import time

from .config import RUNTIME_DIR
from .system import command_json, log

# Keyboards nobody types on (virtual ones, power buttons, headsets ...): their layout means nothing.
_NOT_TYPED_ON = re.compile(r"^(hl-virtual-keyboard|ds5-desktop|power-button|sleep-button|lid-switch|video-bus|"
                           r"makima)|consumer-control|system-control|avrcp|openlogi-|ol-action|gamepad")
_SHORT_LAYOUT_NAMES = {"English (US)": "EN", "Croatian": "HR"}


def focused_monitor_name():
    for monitor in command_json("hyprctl", "monitors", "-j") or []:
        if monitor.get("focused"):
            return monitor["name"]
    return None


def reserved_space(name):
    """(horizontal, vertical) pixels that bars and docks keep on that monitor (Hyprland: left, top, right, bottom)."""
    for monitor in command_json("hyprctl", "monitors", "-j") or []:
        if monitor.get("name") == name:
            left, top, right, bottom = (monitor.get("reserved") or [0, 0, 0, 0])[:4]
            return left + right, top + bottom
    return 0, 0


def keyboard_layout():
    """(short, full) name of the layout the real keyboards are on.

    Same rule as the bar widget: only the keyboard being typed on advances, so the furthest-advanced one counts."""
    devices = command_json("hyprctl", "devices", "-j") or {}
    keyboards = [k for k in devices.get("keyboards", []) if not _NOT_TYPED_ON.search(k["name"])]
    if not keyboards:
        return "?", ""
    full = max(keyboards, key=lambda k: k.get("active_layout_index", 0)).get("active_keymap", "")
    return _SHORT_LAYOUT_NAMES.get(full, full.split(" ")[0][:3].upper()), full


class ActiveWindow:
    """Class of the focused window, kept current by HyprlandEvents."""
    class_name = None


class HyprlandEvents(threading.Thread):
    def __init__(self, active_window, on_layout_change):
        super().__init__(daemon=True, name="hyprland-events")
        self._active_window = active_window
        self._on_layout_change = on_layout_change

    def run(self):
        self._active_window.class_name = (command_json("hyprctl", "activewindow", "-j") or {}).get("class")
        while True:
            try:
                self._follow()
            except Exception as error:       # the compositor restarted, or a callback failed: reconnect
                log("hyprland events:", error)
            time.sleep(2)

    def _follow(self):
        path = os.path.join(RUNTIME_DIR, "hypr", os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", ""),
                            ".socket2.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(path)
            for line in _lines(connection):
                self._handle(line)

    def _handle(self, line):
        event, _, data = line.partition(">>")
        if event == "activewindow":
            self._active_window.class_name = data.split(",", 1)[0]
        elif event == "activelayout":
            self._on_layout_change()


def _lines(connection):
    buffer = b""
    while chunk := connection.recv(4096):
        buffer += chunk
        *complete, buffer = buffer.split(b"\n")
        for line in complete:
            yield line.decode(errors="ignore")
