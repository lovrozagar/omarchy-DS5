import threading
import time
import traceback

from ..output import MotionAccumulator
from ..system import log
from .buttons import ButtonRouter
from .devices import close_all, find_dualsense, set_grabbed
from .held import HeldButtons
from .pad_state import PadState
from .session import Session


class Controller(threading.Thread):
    """Waits for the DualSense, grabs it, runs a Session until it disconnects, and repeats.

    Game mode ungrabs it, so games see the raw controller; leaving game mode grabs it again."""

    def __init__(self, device, modes, keyboard, cheat_sheet, active_window):
        super().__init__(daemon=True, name="controller")
        self._device, self._modes, self._keyboard = device, modes, keyboard
        self._pad = PadState()
        self._held = HeldButtons(device)
        self._router = ButtonRouter(device, self._held, self._pad, modes, keyboard, cheat_sheet, active_window)
        self._motion = MotionAccumulator(device)
        self._inputs = ()
        modes.when_game_changes(self._on_game_change)

    def run(self):
        while True:
            gamepad, touchpad = find_dualsense()
            if gamepad:
                self._serve(gamepad, touchpad)
                time.sleep(1)
            else:
                time.sleep(2)

    def _serve(self, gamepad, touchpad):
        self._inputs = tuple(d for d in (gamepad, touchpad) if d)
        try:
            set_grabbed(self._inputs, not self._modes.game)
            log("controller", gamepad.path, "touchpad", touchpad.path if touchpad else None)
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

    def _on_game_change(self):
        self._let_go()
        set_grabbed(self._inputs, not self._modes.game)

    def _let_go(self):
        self._device.release_all()
        self._held.forget_all()
