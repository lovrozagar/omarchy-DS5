"""Button presses -> keys, mouse buttons and UI actions, by layer.

Layers, checked in order: L2 + PS (next mode, works everywhere), the game modes (nothing else),
the on-screen keyboard while it is open, and the desktop."""
from evdev import ecodes

from ..bindings import (DESKTOP, DESKTOP_PER_APP, DPAD_STEPS, FUNCTIONS, KEYBOARD, KEYBOARD_FUNCTIONS,
                        TRIGGERS, Command)
from ..keymap import MODIFIERS, keys
from ..system import log, on_main_thread

ENTER = keys("ENTER")
LEFT_CLICK = [ecodes.BTN_LEFT]


class ButtonRouter:
    def __init__(self, device, held, pad, modes, keyboard, cheat_sheet, active_window, lights, mic):
        self._mic = mic
        self._device, self._held, self._pad, self._modes = device, held, pad, modes
        self._keyboard, self._cheat_sheet, self._active_window = keyboard, cheat_sheet, active_window
        self._commands = {Command.TOGGLE_CHEAT_SHEET: lambda: on_main_thread(cheat_sheet.toggle),
                          Command.TOGGLE_AUTO_OPEN: lambda: on_main_thread(modes.toggle_auto_open),
                          Command.TOGGLE_LIGHTS: lambda: on_main_thread(lights.toggle)}

    def handle(self, button, down):
        """True if this was the press that selects the next mode: no game should see that one."""
        self._track_trigger(button, down)
        if not down:
            self._held.release(button)
        elif self._pad.l2 and button == "PS":
            self._modes.select_next()
            return True
        elif self._modes.game:
            pass
        elif self._keyboard.visible:
            self._keyboard_press(button)
        else:
            self._desktop_press(button)
        return False

    def touchpad_pressed(self):
        """L2 held: talk. Otherwise the on-screen keyboard."""
        if self._pad.l2:
            self._mic.toggle()
        else:
            on_main_thread(self._keyboard.toggle_pinned)

    def _track_trigger(self, button, down):
        if button == "L2":
            self._pad.l2 = down
            on_main_thread(self._cheat_sheet.set_l2_held, down)
        elif button == "R2":
            self._pad.r2 = down
            if down:
                self._pad.r2_boosted = False

    # ---- desktop
    def _desktop_press(self, button):
        if button in DPAD_STEPS and not self._pad.l2:
            self._pad.cross_clicks = False
        if button in TRIGGERS:
            return
        if self._pad.l2 and button in FUNCTIONS:
            self._run(button, FUNCTIONS[button])
        elif self._pad.l2 and button != "CROSS":
            pass                    # no function on L2: a slip must not close a window or click
        elif button == "CROSS":
            self._held.hold_keys(button, LEFT_CLICK if self._pad.cross_clicks else ENTER)
        else:
            per_app = DESKTOP_PER_APP.get(self._active_window.class_name, {})
            codes = per_app.get(button) or DESKTOP.get(button)
            if codes:
                self._hold_cleanly(button, codes)

    def _run(self, button, binding):
        if isinstance(binding, Command):
            self._commands[binding]()
        else:
            self._hold_cleanly(button, binding)

    def _hold_cleanly(self, button, codes):
        self._release_stray_modifiers()
        self._held.hold_keys(button, codes)

    def _release_stray_modifiers(self):
        """Safety net: a modifier that is down but owned by no held button is stuck."""
        for code in (self._device.keys_down() & MODIFIERS) - self._held.codes_held():
            log("released stuck modifier", code)
            self._device.set_key(code, False)

    # ---- on-screen keyboard
    def _keyboard_press(self, button):
        if button == "L2":
            self._hold_app_list_mode()
        elif not (self._pad.l2 and self._keyboard_function(button)):
            self._keyboard_key(button)

    def _hold_app_list_mode(self):
        """While L2 is held the keyboard stays, but up / down / ✕ go to the app (its suggestions)."""
        on_main_thread(self._keyboard.show_app_list_mode, True)
        self._held.hold_action("L2", lambda: on_main_thread(self._keyboard.show_app_list_mode, False))

    def _keyboard_function(self, button):
        """L2 + button on the keyboard layer; False if that combination means nothing special."""
        keyboard = self._keyboard
        if button == "RIGHT":
            on_main_thread(self._cheat_sheet.toggle)
        elif button == "OPTIONS":
            on_main_thread(keyboard.clear_field)
        elif button == "CROSS":
            self._held.hold_keys(button, ENTER, then=lambda: on_main_thread(keyboard.after_enter))
        elif button in KEYBOARD_FUNCTIONS:
            self._held.hold_keys(button, KEYBOARD_FUNCTIONS[button])
        else:
            return False
        return True

    def _keyboard_key(self, button):
        keyboard = self._keyboard
        if button == "CROSS":
            self._cross_on_keyboard()
        elif button == "R2":
            self._held.hold_action(button, self._enter_unless_boosted)
        elif button == "EAST":
            on_main_thread(keyboard.hide, "○")
        elif button == "L3":
            on_main_thread(keyboard.tap_shift)
        elif button == "R3":
            on_main_thread(keyboard.toggle_page)
        elif button in KEYBOARD:
            self._held.hold_keys(button, KEYBOARD[button])

    def _cross_on_keyboard(self):
        """✕ types the highlighted key, or clicks the mouse once the left stick took over."""
        if self._keyboard.typing_mode:
            on_main_thread(self._keyboard.cross_down)
            self._held.hold_action("CROSS", lambda: on_main_thread(self._keyboard.cross_up))
        else:
            self._held.hold_keys("CROSS", LEFT_CLICK)

    def _enter_unless_boosted(self):
        """R2 tapped = Enter; R2 held while the left stick moved was only a speed boost."""
        if not self._pad.r2_boosted:
            self._device.tap(ENTER)
            on_main_thread(self._keyboard.after_enter)
