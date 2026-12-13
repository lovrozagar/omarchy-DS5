from .system import log


class ModeFile:
    """The current mode in a file, for `ds5 mode` and the menu in the top bar."""

    def __init__(self, path, modes):
        self._path, self._modes = path, modes
        modes.when_game_changes(self._write)
        self._write()

    def _write(self):
        try:
            with open(self._path, "w") as file:
                file.write(self._modes.mode.value)
        except OSError as error:
            log("mode file:", error)
