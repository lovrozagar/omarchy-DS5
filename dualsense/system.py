"""Logging, notifications, child processes and the hop onto the GTK main thread."""
import json
import subprocess
import time

from gi.repository import GLib


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def notify(message):
    spawn("notify-send", "-a", "DualSense", "-t", "2500", message)


def spawn(*argv):
    subprocess.Popen(argv)


def command_json(*argv, timeout=1):
    """Run a command and parse what it prints as JSON; None if either fails."""
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return json.loads(result.stdout or "null")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def on_main_thread(function, *args):
    """GTK may only be touched from the main loop: queue the call there."""
    def call():
        function(*args)
        return GLib.SOURCE_REMOVE
    GLib.idle_add(call)
