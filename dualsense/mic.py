"""L2 + touchpad press: talk. Presses the focused app's own microphone button; without one, dictates into the focused field
with Voxtype. Pressing again stops the dictation."""
import os
import shutil
import subprocess
import sys
import threading
from contextlib import suppress

from gi.repository import Gio, GLib

from .system import command_json, log

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEARCH_TIMEOUT = 4


class Mic:
    def __init__(self, on_result):
        self._on_result = on_result             # ("app", button name) / ("dictate", "") / ("stop", "") / ("none", "")
        self._busy = threading.Lock()

    def toggle(self):
        """From any thread; the search runs in the background. A second press while it runs is ignored."""
        if self._busy.acquire(blocking=False):
            threading.Thread(target=self._toggle, daemon=True, name="mic").start()

    def _toggle(self):
        try:
            result = self._act()
            log("mic", *result)
            self._on_result(*result)
        finally:
            self._busy.release()

    def _act(self):
        if dictation_state() in ("recording", "streaming"):
            return ("stop", "") if _voxtype("record", "stop") is not None else ("none", "")
        name = press_focused_app()
        if name:
            return "app", name
        if dictation_state() == "idle" and _voxtype("record", "start") is not None:
            return "dictate", ""
        return "none", ""


def press_focused_app():
    window = command_json("hyprctl", "activewindow", "-j") or {}
    if not window.get("pid"):
        return None
    try:
        result = subprocess.run([sys.executable, "-m", "dualsense.mic_button", str(window["pid"]),
                                 window.get("title", "")],
                                cwd=PROJECT, capture_output=True, text=True, timeout=SEARCH_TIMEOUT,
                                env={k: v for k, v in os.environ.items() if k != "LD_PRELOAD"})
    except (OSError, subprocess.SubprocessError) as error:
        log("mic:", error)
        return None
    if result.stderr.strip():
        log("mic:", result.stderr.strip().splitlines()[-1])
    return result.stdout.strip() or None


def dictation_state():
    """Voxtype's state ("idle", "recording", ...), "" when it isn't there."""
    return (_voxtype("status") or "").strip()


def _voxtype(*args):
    """What it printed; None if it failed or isn't installed."""
    if not shutil.which("voxtype"):
        return None
    with suppress(OSError, subprocess.SubprocessError):
        result = subprocess.run(["voxtype", *args], capture_output=True, text=True, timeout=3)
        if result.returncode == 0:
            return result.stdout
    return None


def enable_accessibility():
    """Apps only publish their buttons while this switch is on. Until logout; Chrome also needs its own flag."""
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION).call(
            "org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
            GLib.Variant("(ssv)", ("org.a11y.Status", "IsEnabled", GLib.Variant("b", True))),
            None, Gio.DBusCallFlags.NONE, 1000, None, None)
    except GLib.Error as error:
        log("accessibility:", error.message)
