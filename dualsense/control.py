"""The datagram socket the `ds5` launcher sends one-word commands to."""
import os
import socket
from contextlib import suppress

from gi.repository import GLib

from .system import log


class ControlSocket:
    def __init__(self, path, commands):
        self._commands = commands       # word -> callable, run on the GTK main thread
        with suppress(FileNotFoundError):         # left over from the previous run
            os.unlink(path)
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self._socket.bind(path)
        channel = GLib.IOChannel.unix_new(self._socket.fileno())
        GLib.io_add_watch(channel, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self._on_readable)

    def _on_readable(self, _channel, _condition):
        word = self._socket.recv(64).decode(errors="ignore").strip()
        log("cmd", word)
        command = self._commands.get(word)
        if command:
            command()
        else:
            log("unknown command:", word, "- known:", " ".join(self._commands))
        return GLib.SOURCE_CONTINUE
