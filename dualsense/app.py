"""ds5: the DualSense drives an Omarchy / Hyprland desktop. Runs as the user, no root.

One process:
  * reads the DualSense and its touchpad, both grabbed, so no raw gamepad input or touchpad click
    reaches apps (controller/)
  * sends keys and mouse through one virtual device, ds5-desktop (output.py)
  * draws the on-screen keyboard, the cheat sheet and a top-left toast for mode changes as layer-shell
    overlays (keyboard/, cheatsheet/, ui/toast.py)
  * opens the keyboard by itself when a text field takes focus, if AUTO is on (focus.py)

Layers: desktop (sticks = cursor / scroll, hold L2 = functions), keyboard (while it is open the
controller drives it), game mode (L2 + PS hands the controller to games and back).

Control: ~/.local/bin/ds5 {start|stop|restart|status|log|osk|help|game|auto|lights}
"""
from gi.repository import Gio, Gtk

from .cheatsheet.window import CheatSheet
from .config import CONTROL_SOCKET, NO_AUTO_OPEN, SETTINGS_FILE
from .control import ControlSocket
from .controller.controller import Controller
from .focus import TextFocusWatcher
from .hyprland import ActiveWindow, HyprlandEvents
from .keyboard.window import OnScreenKeyboard
from .lights import Lights
from .modes import Modes
from .output import VirtualDevice
from .system import log, on_main_thread
from .ui import announcements
from .ui.style import install_styles
from .ui.toast import Toast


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

    modes.when_auto_open_changes(keyboard.auto_open_changed)
    modes.when_auto_open_changes(lambda: toast.show(announcements.keyboard_auto(modes.auto_open)))  # main thread
    lights.when_changed(lambda on: toast.show(announcements.lights(on)))                         # main thread
    modes.when_game_changes(lambda: on_main_thread(_after_game_change, modes, keyboard, cheat_sheet, toast))

    HyprlandEvents(active_window, on_layout_change=lambda: on_main_thread(keyboard.layout_changed)).start()
    app.focus_watcher = TextFocusWatcher(on_focus=lambda: _open_for_text_field(modes, active_window, keyboard),
                                         on_blur=lambda: _close_after_text_field(keyboard))
    app.control_socket = ControlSocket(CONTROL_SOCKET, {
        "osk": keyboard.toggle_pinned, "help": cheat_sheet.toggle,
        "game": modes.toggle_game, "auto": modes.toggle_auto_open, "lights": lights.toggle})
    Controller(device, modes, keyboard, cheat_sheet, active_window, lights,
               on_connection=lambda up: on_main_thread(_announce_connection, toast, modes, up)).start()
    log("ds5 ready")


def _after_game_change(modes, keyboard, cheat_sheet, toast):
    if modes.game:
        keyboard.hide("game mode")
    cheat_sheet.update()
    toast.show(announcements.mode(modes.game))    # reads the state now: after a burst of toggles, the last one


def _announce_connection(toast, modes, up):
    toast.show(announcements.connected(modes.game) if up else announcements.lost())


def _open_for_text_field(modes, active_window, keyboard):
    if modes.auto_open and not modes.game and active_window.class_name not in NO_AUTO_OPEN:
        keyboard.show(pinned=False)


def _close_after_text_field(keyboard):
    if not keyboard.pinned:
        keyboard.hide("focus left")
