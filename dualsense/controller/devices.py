from contextlib import suppress

import evdev

from ..config import PAD_NAME


def find_dualsense():
    """(gamepad, touchpad) evdev devices of the DualSense; either may be None."""
    gamepad = touchpad = None
    for path in evdev.list_devices():
        try:
            device = evdev.InputDevice(path)
        except OSError:
            continue
        if device.name.endswith(PAD_NAME):
            gamepad = device
        elif device.name.endswith(PAD_NAME + " Touchpad"):
            touchpad = device
        else:
            device.close()
    return gamepad, touchpad


def set_grabbed(devices, grabbed):
    """Grabbed: only this process sees the controller, so no raw gamepad input leaks into apps."""
    for device in devices:
        with suppress(OSError):                    # already (un)grabbed, or just unplugged
            device.grab() if grabbed else device.ungrab()


def close_all(devices):
    for device in devices:
        with suppress(OSError):
            device.close()
