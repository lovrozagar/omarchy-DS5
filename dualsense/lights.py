"""The controller's lightbar and player dots, through the LED files the kernel driver (hid-playstation) makes.

The udev rule (system/70-ds5.rules) makes them writable for the user, and the optional
system/71-ds5-lights-off.rules turns them off as the controller connects. Without the rule a write fails, is logged,
and the lights stay as they are."""
import glob
import os

from .system import log

LEDS = "/sys/bus/hid/drivers/playstation/*/leds/*"
LIGHTBAR_ON = "0 0 128"         # the driver's own blue
PLAYER_ON = "player-3"          # the middle dot: the driver's player 1


class Lights:
    def __init__(self, pattern=LEDS):
        self._pattern = pattern
        self._listeners = []

    def when_changed(self, listener):
        self._listeners.append(listener)

    @property
    def on(self):
        return any(_read(led, "brightness") not in ("", "0") for led in self._leds())

    def toggle(self):
        leds = self._leds()
        if not leds:
            log("lights: no controller")
            return
        self.set(not self.on)

    def set(self, on):
        try:
            for led in self._leds():
                if os.path.exists(os.path.join(led, "multi_intensity")):
                    _write(led, "multi_intensity", LIGHTBAR_ON if on else "0 0 0")
                    _write(led, "brightness", _read(led, "max_brightness") if on else "0")
                else:
                    _write(led, "brightness", "1" if on and led.endswith(PLAYER_ON) else "0")
        except OSError as error:
            log("lights:", error, "- run install.sh to let ds5 switch them")
            return
        log("lights", on)
        for listener in self._listeners:
            listener(on)

    def _leds(self):
        return sorted(glob.glob(self._pattern))


def _read(led, name):
    try:
        with open(os.path.join(led, name)) as file:
            return file.read().strip()
    except OSError:
        return ""


def _write(led, name, value):
    with open(os.path.join(led, name), "w") as file:
        file.write(value)


if __name__ == "__main__":         # `ds5 lights` while the daemon is not running: python3 -m dualsense.lights
    Lights().toggle()
