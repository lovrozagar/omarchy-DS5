"""Noise removal: DeepFilterNet in a PipeWire filter that WirePlumber puts in front of the controller's mic.

It runs in its own user service, so a failing filter never takes the sound server down, and without it apps simply
get the plain microphone."""
import glob
import os
import time

from .gain import USB_IDS, find_card
from .shell import read_text, remove_file, service_is_active, user_service, write_text

SERVICE = "ds5-mic.service"
PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATES = os.path.join(PROJECT, "system")
CONFIG_FILE = os.path.expanduser("~/.config/pipewire/ds5-mic.conf")
SERVICE_FILE = os.path.expanduser(f"~/.config/systemd/user/{SERVICE}")
START_GRACE = 1.5
PLUGIN_PATTERN = "libdeep_filter_ladspa*.so"
PLUGIN_FOLDERS = ("~/.ladspa", "/usr/lib/ladspa", "/usr/lib64/ladspa", "/usr/local/lib/ladspa",
                  "/usr/lib/*-linux-gnu/ladspa")


def find_plugin(folders=PLUGIN_FOLDERS):
    for folder in folders:
        found = sorted(glob.glob(os.path.join(os.path.expanduser(folder), PLUGIN_PATTERN)))
        if found:
            return found[0]
    return None


def render_config(template, plugin, usb_id):
    return template.replace("@PLUGIN@", plugin).replace("@USB_ID@", usb_id)


def is_installed():
    return os.path.exists(SERVICE_FILE)


def is_on():
    """Set to run; it only actually runs while the controller is plugged in."""
    return user_service("is-enabled", "--quiet", SERVICE)


def install():
    """Write the config and service for the controller, and start it if that is plugged in. False if it won't run."""
    card = find_card()
    usb_id = card[1] if card else USB_IDS[0]
    write_text(CONFIG_FILE, render_config(read_text(os.path.join(TEMPLATES, "ds5-mic.conf")), find_plugin(), usb_id))
    write_text(SERVICE_FILE, read_text(os.path.join(TEMPLATES, SERVICE)))
    user_service("daemon-reload")
    enabled = user_service("reenable", SERVICE)
    return enabled and (card is None or _runs())


def _runs():
    """A broken plugin or config only fails a moment after the service counts as started."""
    if not user_service("restart", SERVICE):
        return False
    time.sleep(START_GRACE)
    return service_is_active(SERVICE)


def turn(on):
    return user_service("enable" if on else "disable", "--now", SERVICE)


def remove():
    if is_installed():
        turn(False)
    removed = [remove_file(path) for path in (CONFIG_FILE, SERVICE_FILE)]
    user_service("daemon-reload")
    return any(removed)
