"""The datagram socket the `ds5` launcher sends commands to: a word, or a word and a value."""
import os
import socket
from contextlib import suppress

from gi.repository import GLib

from .system import log


class ControlSocket:
    def __init__(self, path, commands):
        self._commands = commands       # word -> callable(*values), run on the GTK main thread
        with suppress(FileNotFoundError):         # left over from the previous run
            os.unlink(path)
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self._socket.bind(path)
        channel = GLib.IOChannel.unix_new(self._socket.fileno())
        GLib.io_add_watch(channel, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self._on_readable)

    def _on_readable(self, _channel, _condition):
        run_command(self._commands, self._socket.recv(64).decode(errors="ignore"))
        return GLib.SOURCE_CONTINUE


def run_command(commands, text):
    log("cmd", text)
    word, *values = text.split() or [""]
    if word not in commands:
        log("unknown command:", word, "- known:", " ".join(commands))
        return
    try:
        commands[word](*values)
    except (TypeError, ValueError) as error:
        log("command failed:", error)
