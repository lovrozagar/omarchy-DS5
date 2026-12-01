import threading
import time
import traceback

from ..output import MotionAccumulator
from ..system import log
from .buttons import ButtonRouter
from .devices import close_all, set_grabbed, wait_for_dualsense
from .held import HeldButtons
from .pad_state import PadState
from .session import Session


class Controller(threading.Thread):
    """Waits for the DualSense, grabs it, runs a Session until it disconnects, and repeats.

    Game mode ungrabs it, so games see the raw controller; leaving game mode grabs it again.
    on_connection(True / False) is called from this thread when the controller comes and goes."""

    def __init__(self, device, modes, keyboard, cheat_sheet, active_window, lights, on_connection):
        super().__init__(daemon=True, name="controller")
        self._device, self._modes, self._keyboard = device, modes, keyboard
        self._on_connection = on_connection
        self._pad = PadState()
        self._held = HeldButtons(device)
        self._router = ButtonRouter(device, self._held, self._pad, modes, keyboard, cheat_sheet, active_window,
                                    lights)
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
            set_grabbed(self._inputs, not self._modes.game)
            log("controller", gamepad.path, "touchpad", touchpad.path if touchpad else None)
            self._on_connection(True)
            self._pad.reset()
            Session(gamepad, touchpad, self._router, self._pad, self._motion, self._modes,
                    self._keyboard, self._device).run()
        except OSError as error:
            log("controller gone:", error)
        except Exception:
            traceback.print_exc()
        self._let_go()
        close_all(self._inputs)
        self._inputs = ()
        self._on_connection(False)

    def _on_game_change(self):
        self._let_go()
        set_grabbed(self._inputs, not self._modes.game)

    def _let_go(self):
        self._device.release_all()
        self._held.forget_all()
