"""Games started with `ds5 run`: Xbox mode while they run."""
import os

from gi.repository import GLib

from ..modes import Mode
from ..system import log


class GameRuns:
    """Follows the process, not a message at its end: a killed game switches back too."""

    def __init__(self, modes, xbox, watch=None):
        self._modes, self._xbox, self._watch = modes, xbox, watch or watch_process
        self._running = set()
        self._before = None

    def start(self, pid):
        pid = int(pid)
        if pid in self._running:
            return
        try:
            self._watch(pid, self._ended)
        except ProcessLookupError:
            return
        if not self._running:
            self._before = self._modes.mode
            self._modes.offer(Mode.DESKTOP, Mode.XBOX)
        self._running.add(pid)
        log("game", pid, "started")
        self._xbox.keep_pad(True)
        self._modes.enter(Mode.XBOX)

    def _ended(self, pid):
        self._running.discard(pid)
        log("game", pid, "ended")
        if self._running:
            return
        self._modes.offer(*Mode)
        if self._modes.mode is Mode.XBOX:           # otherwise the user picked another one meanwhile
            self._modes.enter(self._before)
        self._xbox.keep_pad(False)


def watch_process(pid, on_exit):
    """Calls on_exit(pid) on the main thread once the process is gone."""
    handle = os.pidfd_open(pid)

    def ended(*_):
        os.close(handle)
        on_exit(pid)
        return GLib.SOURCE_REMOVE

    GLib.io_add_watch(GLib.IOChannel.unix_new(handle), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, ended)
