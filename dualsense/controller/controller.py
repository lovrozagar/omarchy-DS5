import threading
import time
import traceback

from ..modes import Mode
from ..output import MotionAccumulator
from ..system import log
from .buttons import ButtonRouter
from .devices import close_all, set_grabbed, wait_for_dualsense
from .held import HeldButtons
from .pad_state import PadState
from .session import Session


class Controller(threading.Thread):
    """Waits for the DualSense, grabs it, runs a Session until it disconnects, and repeats.

    Game mode ungrabs it, so games see the raw controller; every other mode grabs it.
    on_connection(True / False) is called from this thread when the controller comes and goes."""

    def __init__(self, device, modes, keyboard, cheat_sheet, active_window, lights, mic,
                 xbox, on_connection):
        super().__init__(daemon=True, name="controller")
        self._device, self._modes, self._keyboard = device, modes, keyboard
        self._xbox, self._on_connection = xbox, on_connection
        self._pad = PadState()
        self._held = HeldButtons(device)
        self._router = ButtonRouter(device, self._held, self._pad, modes, keyboard, cheat_sheet, active_window,
                                    lights, mic)
        self._motion = MotionAccumulator(device)
        self._inputs = ()
        modes.when_game_changes(self._on_game_change)

    def run(self):
        while True:
            self._serve(*wait_for_dualsense())
            time.sleep(1)

    def _serve(self, gamepad, touchpad):
        self._inputs = tuple(d for d in (gamepad, touchpad) if d)
        try:
            self._grab_unless_game_mode()
            log("controller", gamepad.path, "touchpad", touchpad.path if touchpad else None)
            self._on_connection(True)
            self._xbox.controller_found(gamepad)
            self._pad.reset()
            Session(gamepad, touchpad, self._router, self._pad, self._motion, self._modes,
                    self._keyboard, self._device, self._xbox).run()
        except OSError as error:
            log("controller gone:", error)
        except Exception:
            traceback.print_exc()
        self._let_go()
        self._xbox.controller_lost()
        close_all(self._inputs)
        self._inputs = ()
        self._on_connection(False)

    def _on_game_change(self):
        self._let_go()
        self._grab_unless_game_mode()

    def _grab_unless_game_mode(self):
        set_grabbed(self._inputs, self._modes.mode is not Mode.GAME)

    def _let_go(self):
        self._device.release_all()
        self._held.forget_all()
