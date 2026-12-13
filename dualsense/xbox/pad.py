"""The virtual Xbox 360 controller games see."""
import os
import select
import threading
from contextlib import suppress

from evdev import AbsInfo, UInput, ecodes as e
from evdev.uinput import UInputError

from ..system import log
from .translation import BUTTONS, HATS, NEUTRAL, STICK_MAX, STICK_MIN, STICKS, TRIGGERS, translate

NAME = "Microsoft X-Box 360 pad"
VENDOR, PRODUCT, VERSION = 0x045e, 0x028e, 0x110        # the wired one: what every game knows
FORCE_FEEDBACK = [e.FF_RUMBLE, e.FF_PERIODIC, e.FF_SQUARE, e.FF_TRIANGLE, e.FF_SINE, e.FF_GAIN]
MAX_EFFECTS = 16                                        # as many as the DualSense takes


class PadDevice(UInput):
    def _find_device(self, _fd):
        """UInput would open the device it makes. A game already sending a vibration keeps it locked until we answer,
        and we can't answer yet: both would wait."""
        return None


def make_uinput():
    axes = [(code, AbsInfo(0, STICK_MIN, STICK_MAX, 16, 128, 0)) for code in STICKS]
    axes += [(code, AbsInfo(0, 0, 255, 0, 0, 0)) for code in TRIGGERS]
    axes += [(code, AbsInfo(0, -1, 1, 0, 0, 0)) for code in HATS]
    return PadDevice({e.EV_KEY: sorted(BUTTONS.values()), e.EV_ABS: axes, e.EV_FF: FORCE_FEEDBACK},
                     name=NAME, vendor=VENDOR, product=PRODUCT, version=VERSION, bustype=e.BUS_USB,
                     max_effects=MAX_EFFECTS)


class XboxPad:
    """Safe to call from any thread."""

    def __init__(self, rumble, make=make_uinput, listen=None):
        self._rumble, self._make = rumble, make
        self._listen = listen or (lambda uinput: RumbleListener(uinput, rumble))
        self._lock = threading.Lock()
        self._uinput = self._listener = None

    def open(self):
        with self._lock:
            if self._uinput:
                return
            try:
                self._uinput = self._make()
            except (OSError, UInputError) as error:
                log("xbox pad:", error, "- run install.sh to let ds5 make it")
                return
            self._listener = self._listen(self._uinput)
            log("xbox pad on")

    def close(self):
        with self._lock:
            if not self._uinput:
                return
            self._listener.stop()
            self._uinput.close()
            self._uinput = self._listener = None
        self._rumble.clear()
        log("xbox pad off")

    def forward(self, event):
        if event.type == e.EV_SYN:
            self._write([])
        elif translated := translate(event.type, event.code, event.value):
            self._write([translated], end_report=False)

    def let_go(self):
        """Nothing is pressed any more."""
        self._write(NEUTRAL)

    def _write(self, events, end_report=True):
        with self._lock:
            if not self._uinput:
                return
            for event in events:
                self._uinput.write(*event)
            if end_report:
                self._uinput.syn()


class RumbleListener:
    """Answers what games send to the pad. A game waits for the answer to an upload, so this never may stop."""

    def __init__(self, uinput, rumble):
        self._uinput, self._rumble = uinput, rumble
        self._wake = os.eventfd(0)
        self._thread = threading.Thread(target=self._run, daemon=True, name="xbox-rumble")
        self._thread.start()

    def stop(self):
        os.eventfd_write(self._wake, 1)
        self._thread.join()
        os.close(self._wake)

    def _run(self):
        while True:
            ready, _, _ = select.select([self._uinput.fd, self._wake], [], [])
            if self._wake in ready:
                return
            with suppress(BlockingIOError, UInputError):        # UInputError: the game gave up waiting
                for event in self._uinput.read():
                    self._answer(event)

    def _answer(self, event):
        if event.type == e.EV_FF:
            self._rumble.play(event.code, event.value)
        elif event.type == e.EV_UINPUT and event.code == e.UI_FF_UPLOAD:
            upload = self._uinput.begin_upload(event.value)
            self._rumble.upload(upload.effect)
            upload.retval = 0
            self._uinput.end_upload(upload)
        elif event.type == e.EV_UINPUT and event.code == e.UI_FF_ERASE:
            erase = self._uinput.begin_erase(event.value)
            self._rumble.erase(erase.effect_id)
            erase.retval = 0
            self._uinput.end_erase(erase)
