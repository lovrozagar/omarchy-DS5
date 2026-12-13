"""ds5: the DualSense drives an Omarchy / Hyprland desktop. Runs as the user, no root.

One process:
  * reads the DualSense and its touchpad, both grabbed, so no raw gamepad input or touchpad click
    reaches apps (controller/)
  * sends keys and mouse through one virtual device, ds5-desktop (output.py)
  * draws the on-screen keyboard, the cheat sheet and a top-left toast for mode changes as layer-shell
    overlays (keyboard/, cheatsheet/, ui/toast.py)
  * opens the keyboard by itself when a text field takes focus, if AUTO is on (focus.py)

Layers: desktop (sticks = cursor / scroll, hold L2 = functions), keyboard (while it is open the
controller drives it), game modes (L2 + PS: games see the PS5 controller, or an
Xbox 360 controller instead, xbox/).

Control: ~/.local/bin/ds5 {start|stop|restart|status|log|osk|help|game|auto|lights|mic|desktop|xbox|next|mode|run}
"""
import threading
from functools import partial

from gi.repository import Gio, Gtk

from .cheatsheet.window import CheatSheet
from .config import CONTROL_SOCKET, MODE_FILE, NO_AUTO_OPEN, SETTINGS_FILE
from .control import ControlSocket
from .controller.controller import Controller
from .focus import TextFocusWatcher
from .hyprland import ActiveWindow, HyprlandEvents
from .keyboard.window import OnScreenKeyboard
from .lights import Lights
from .mic import Mic, enable_accessibility
from .micsetup.gain import apply_saved_gain
from .micsetup.state import State as MicState
from .mode_file import ModeFile
from .modes import Mode, Modes
from .output import VirtualDevice
from .system import log, on_main_thread
from .ui import announcements
from .ui.style import install_styles
from .ui.toast import Toast
from .xbox.mode import XboxMode
from .xbox.pad import XboxPad
from .xbox.rumble import Rumble
from .xbox.runs import GameRuns


def main():
    app = Gtk.Application(application_id="local.ds5", flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", _start)
    app.run([])


def _start(app):
    app.hold()                          # no window is open most of the time; keep running anyway
    install_styles()
    device, modes, active_window = VirtualDevice(), Modes(SETTINGS_FILE), ActiveWindow()

    cheat_sheet = None
    keyboard = OnScreenKeyboard(app, device, modes, on_visibility_change=lambda: cheat_sheet.update())
    cheat_sheet = CheatSheet(app, modes, keyboard)
    toast = Toast(app)
    lights = Lights()
    xbox = _xbox_mode(modes)
    ModeFile(MODE_FILE, modes)
    enable_accessibility()
    mic = Mic(on_result=lambda *result: on_main_thread(lambda: toast.show(announcements.mic(*result))))

    modes.when_auto_open_changes(keyboard.auto_open_changed)
    modes.when_auto_open_changes(lambda: toast.show(announcements.keyboard_auto(modes.auto_open)))  # main thread
    lights.when_changed(lambda on: toast.show(announcements.lights(on)))                         # main thread
    modes.when_game_changes(lambda: on_main_thread(_after_game_change, modes, keyboard, cheat_sheet))
    modes.when_selection_changes(lambda: on_main_thread(_show_mode, toast, modes))

    HyprlandEvents(active_window, on_layout_change=lambda: on_main_thread(keyboard.layout_changed)).start()
    app.focus_watcher = TextFocusWatcher(on_focus=lambda: _open_for_text_field(modes, active_window, keyboard),
                                         on_blur=lambda: _close_after_text_field(keyboard))
    app.control_socket = ControlSocket(CONTROL_SOCKET, {
        "osk": keyboard.toggle_pinned, "help": cheat_sheet.toggle,
        **{mode.value: partial(modes.enter, mode) for mode in Mode}, "next": modes.select_next,
        "run": GameRuns(modes, xbox).start, "auto": modes.toggle_auto_open, "lights": lights.toggle,
        "mic": mic.toggle})
    Controller(device, modes, keyboard, cheat_sheet, active_window, lights, mic, xbox,
               on_connection=lambda up: _on_connection(toast, modes, up)).start()
    log("ds5 ready")


def _xbox_mode(modes):
    rumble = Rumble()
    return XboxMode(modes, XboxPad(rumble), rumble)


def _after_game_change(modes, keyboard, cheat_sheet):
    if modes.game:
        keyboard.hide("game mode")
    cheat_sheet.update()


def _show_mode(toast, modes):
    toast.show(announcements.mode(modes.selected, modes.offered))    # reads the state now: after a burst of toggles, the last one


def _on_connection(toast, modes, up):
    on_main_thread(_announce_connection, toast, modes, up)
    if up:          # in the background: the sound card can show up seconds after the gamepad
        threading.Thread(target=apply_saved_gain, args=(MicState(),), daemon=True, name="mic-gain").start()


def _announce_connection(toast, modes, up):
    toast.show(announcements.connected(modes.selected, modes.offered) if up else announcements.lost())


def _open_for_text_field(modes, active_window, keyboard):
    if modes.auto_open and not modes.game and active_window.class_name not in NO_AUTO_OPEN:
        keyboard.show(pinned=False)


def _close_after_text_field(keyboard):
    if not keyboard.pinned:
        keyboard.hide("focus left")
