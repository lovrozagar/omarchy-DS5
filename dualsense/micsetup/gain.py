"""The controller's own microphone gain: a hardware control the desktop's volume slider does not show."""
import glob
import os
import re
import time

from .shell import output_of, read_text, succeeds

USB_IDS = ("054c:0ce6", "054c:0df2")        # DualSense, DualSense Edge
CONTROL = "name=Headset Capture Volume"
MAXIMUM = 101
SUGGESTED = 48                              # about +8 dB over the usual 31, safe for a loud voice
CARD_GRACE = 5.0                            # seconds the sound card may trail the gamepad on connect


def find_card(root="/proc/asound"):
    """(card number, USB id) of the connected controller, or None (Bluetooth has no sound card)."""
    for path in sorted(glob.glob(os.path.join(root, "card[0-9]*", "usbid"))):
        usb_id = read_text(path).strip()
        if usb_id in USB_IDS:
            return os.path.basename(os.path.dirname(path)).removeprefix("card"), usb_id
    return None


def wait_for_card(grace=CARD_GRACE):
    deadline = time.monotonic() + grace
    card = find_card()
    while not card and time.monotonic() < deadline:
        time.sleep(0.25)
        card = find_card()
    return card


def parse_gain(amixer_output):
    """'  : values=62' -> 62"""
    match = re.search(r": values=(\d+)", amixer_output or "")
    return int(match.group(1)) if match else None


def current_gain():
    card = find_card()
    return parse_gain(output_of("amixer", "-c", card[0], "cget", CONTROL)) if card else None


def set_gain(value):
    card = find_card()
    return bool(card) and succeeds("amixer", "-q", "-c", card[0], "cset", CONTROL, str(value))


def apply_saved_gain(state):
    """The daemon calls this when a controller connects: the hardware does not remember its gain."""
    saved = state.get("gain")
    return saved is not None and bool(wait_for_card()) and set_gain(saved)
