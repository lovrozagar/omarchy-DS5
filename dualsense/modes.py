"""The two switches the user flips: game mode, and whether the keyboard opens by itself."""
import json
import os

from .system import log, notify


class Modes:
    def __init__(self, settings_file):
        self._settings_file = settings_file
        self.game = False                # the controller is handed to games
        self.auto_open = self._load_auto_open()   # AUTO: text fields + touchpad, MANUAL: touchpad only
        self._game_listeners = []
        self._auto_open_listeners = []

    def when_game_changes(self, listener):
        self._game_listeners.append(listener)

    def when_auto_open_changes(self, listener):
        self._auto_open_listeners.append(listener)

    def toggle_game(self):
        self.game = not self.game
        log("game mode", self.game)
        notify("Game mode: controller released (L2 + PS to take it back)" if self.game
               else "Desktop mode: the controller drives the PC")
        _tell(self._game_listeners)

    def toggle_auto_open(self):
        self.auto_open = not self.auto_open
        self._save_auto_open()
        log("keyboard auto", self.auto_open)
        notify("Keyboard: AUTO (text fields + touchpad)" if self.auto_open
               else "Keyboard: MANUAL (touchpad only)")
        _tell(self._auto_open_listeners)

    def _load_auto_open(self):
        try:
            with open(self._settings_file) as file:
                return bool(json.load(file).get("auto", True))
        except (OSError, ValueError, AttributeError):
            return True

    def _save_auto_open(self):
        try:
            os.makedirs(os.path.dirname(self._settings_file), exist_ok=True)
            with open(self._settings_file, "w") as file:
                json.dump({"auto": self.auto_open}, file)
        except OSError as error:
            log("settings:", error)


def _tell(listeners):
    for listener in listeners:
        listener()
