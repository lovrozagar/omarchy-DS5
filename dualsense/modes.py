"""The two switches the user flips: who gets the controller, and whether the keyboard opens by itself."""
import json
import os
from enum import Enum

from .system import after, log

SETTLE = 0.5                    # seconds after the last L2 + PS until the mode switches


class Mode(Enum):
    """In the order L2 + PS goes through them."""
    DESKTOP = "desktop"
    GAME = "game"               # games see the real controller
    XBOX = "xbox"               # games see an Xbox 360 controller

    @property
    def label(self):
        return _LABELS[self]


_LABELS = {Mode.DESKTOP: "Desktop", Mode.GAME: "PS5 game", Mode.XBOX: "Xbox game"}


class Modes:
    def __init__(self, settings_file, later=after):
        self._settings_file, self._later = settings_file, later
        self.mode = Mode.DESKTOP
        self.selected = Mode.DESKTOP     # what the popup shows; becomes the mode a moment later
        self.offered = tuple(Mode)       # what L2 + PS goes through
        self._selections = 0
        self._selection_listeners = []
        self.auto_open = self._load_auto_open()   # AUTO: text fields + touchpad, MANUAL: touchpad only
        self._game_listeners = []
        self._auto_open_listeners = []

    def when_game_changes(self, listener):
        self._game_listeners.append(listener)

    def when_selection_changes(self, listener):
        self._selection_listeners.append(listener)

    def when_auto_open_changes(self, listener):
        self._auto_open_listeners.append(listener)

    @property
    def game(self):
        """The controller belongs to games, in one way or the other: the desktop controls rest."""
        return self.mode is not Mode.DESKTOP

    def offer(self, *modes):
        self.offered = modes

    def select_next(self):
        """Waits a moment before switching, so a game never sees the modes pressed through on the way."""
        selection = self._select(_next(self.selected, self.offered))
        self._later(SETTLE, lambda: self._switch_to_selected() if selection == self._selections else None)

    def enter(self, mode):
        self._select(mode)
        self._switch_to_selected()

    def _select(self, mode):
        self.selected = mode
        self._selections += 1
        _tell(self._selection_listeners)
        return self._selections

    def _switch_to_selected(self):
        if self.selected is self.mode:
            return
        self.mode = mode = self.selected
        log("mode", mode.value)
        _tell(self._game_listeners)

    def toggle_auto_open(self):
        self.auto_open = not self.auto_open
        self._save_auto_open()
        log("keyboard auto", self.auto_open)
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


def _next(mode, modes):
    return modes[(modes.index(mode) + 1) % len(modes)] if mode in modes else Mode.DESKTOP


def _tell(listeners):
    for listener in listeners:
        listener()
