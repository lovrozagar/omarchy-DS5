"""One connected controller: reads its events and moves the cursor / scroll every tick."""
import select
import time

from evdev import ecodes

from ..bindings import BUTTONS, DPAD, DPAD_STEPS
from ..config import CURSOR_CURVE, CURSOR_SPEED, INVERT_SCROLL, SCROLL_CURVE, SCROLL_SPEED, TICK
from ..keymap import keys
from ..system import on_main_thread
from .pacing import DpadRepeat, StickSteps
from .sticks import Sticks, curve
from .touchpad import Touchpad


class Session:
    def __init__(self, gamepad, touchpad, router, pad, motion, modes, keyboard, device, xbox):
        self._gamepad, self._router, self._pad, self._xbox = gamepad, router, pad, xbox
        self._motion, self._modes, self._keyboard, self._device = motion, modes, keyboard, device
        self._inputs = {source.fd: source for source in (gamepad, touchpad) if source}
        self._touchpad = Touchpad(motion, modes, on_press=router.touchpad_pressed)
        self._sticks = Sticks()
        self._hat = {ecodes.ABS_HAT0X: 0, ecodes.ABS_HAT0Y: 0}
        self._dpad_repeat = DpadRepeat()
        self._stick_steps = StickSteps()

    def run(self):
        """Until the controller disconnects (OSError)."""
        next_tick = time.monotonic()
        while True:
            ready, _, _ = select.select(list(self._inputs), [], [], max(0, next_tick - time.monotonic()))
            for fd in ready:
                self._read(self._inputs[fd])
            now = time.monotonic()
            if now >= next_tick:
                next_tick = now + TICK
                self._tick(now)

    def _read(self, device):
        for event in device.read():
            if device is self._gamepad:
                self._dispatch(event)
            else:
                self._touchpad.handle(event)

    def _dispatch(self, event):
        if not self._on_gamepad_event(event):
            self._xbox.forward(event)

    def _on_gamepad_event(self, event):
        """True if the event is not for games."""
        if event.type == ecodes.EV_ABS and self._sticks.handles(event.code):
            self._sticks.set(event.code, event.value)
        elif event.type == ecodes.EV_ABS and event.code in self._hat:
            self._on_dpad(event.code, event.value)
        elif event.type == ecodes.EV_KEY and event.code in BUTTONS and event.value in (0, 1):
            return self._on_button(BUTTONS[event.code], event.value == 1)
        return False

    def _on_button(self, button, down):
        if button == "L2" and down:
            self._dpad_repeat.stop()        # L2 takes the D-pad over
        return self._router.handle(button, down)

    def _on_dpad(self, axis, value):
        """The D-pad reports an axis, the router wants a release of the old direction and a press of the new."""
        previous, self._hat[axis] = self._hat[axis], value
        if previous:
            self._router.handle(DPAD[axis, previous], False)
        if value:
            self._router.handle(DPAD[axis, value], True)
        self._dpad_repeat.stop()
        if value and self._keyboard.visible and not self._modes.game and not self._pad.l2:
            step = DPAD_STEPS[DPAD[axis, value]]
            on_main_thread(self._keyboard.move, *step)
            self._dpad_repeat.start(step, time.monotonic())

    def _tick(self, now):
        if self._modes.game:
            return
        keyboard_open = self._keyboard.visible
        if keyboard_open and not self._pad.l2:
            self._repeat_dpad(now)
        self._move_cursor(keyboard_open)
        if keyboard_open:
            self._step_with_right_stick(now)
        else:
            self._scroll()
        self._motion.flush()

    def _repeat_dpad(self, now):
        step = self._dpad_repeat.due(now)
        if step:
            on_main_thread(self._keyboard.move, *step)

    def _move_cursor(self, keyboard_open):
        x, y = self._sticks.left
        if x or y:
            self._pad.left_stick_moved()
            if keyboard_open and self._keyboard.typing_mode:
                on_main_thread(self._keyboard.use_mouse_mode)
        speed = CURSOR_SPEED * self._pad.speed * TICK
        self._motion.add_cursor(curve(x, CURSOR_CURVE) * speed, curve(y, CURSOR_CURVE) * speed)

    def _step_with_right_stick(self, now):
        step = self._stick_steps.step(*self._sticks.right, now)
        if not step:
            return
        rows, _ = step
        if not self._pad.l2:
            on_main_thread(self._keyboard.move, *step)
        elif rows:                          # L2 held: up / down go to the app's list
            self._device.tap(keys("DOWN" if rows > 0 else "UP"))

    def _scroll(self):
        x, y = self._sticks.right
        speed = SCROLL_SPEED * self._pad.speed * TICK * (-1 if INVERT_SCROLL else 1)
        self._motion.add_scroll(vertical=-curve(y, SCROLL_CURVE) * speed,     # push down = scroll down
                                horizontal=curve(x, SCROLL_CURVE) * speed)
