"""Keeps Chrome, Chromium and Discord from moving the microphone volume by themselves.

PipeWire can only block this per app, so it covers every microphone those apps use, not just the controller's."""
import os

from .shell import read_text, remove_file, user_service, write_text

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "system", "ds5-mic-lock.conf")
CONFIG_FILE = os.path.expanduser("~/.config/pipewire/pipewire-pulse.conf.d/ds5-mic-lock.conf")


def is_on():
    return os.path.exists(CONFIG_FILE)


def turn(on):
    """True if anything changed. A change restarts pipewire-pulse: open browsers lose the mic until they restart."""
    if on == is_on():
        return False
    if on:
        write_text(CONFIG_FILE, read_text(TEMPLATE))
    else:
        remove_file(CONFIG_FILE)
    user_service("restart", "pipewire-pulse.service")
    return True
