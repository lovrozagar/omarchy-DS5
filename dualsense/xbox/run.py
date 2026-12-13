"""`ds5 run GAME [ARGS]`: runs a game in Xbox mode. Starts ds5 for it if it is off, and stops it again afterwards."""
import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import suppress

from ..config import CONTROL_SOCKET, RUNTIME_DIR
from .pad import NAME

SERVICE = "ds5.service"
WAIT = 5.0                      # seconds for ds5 and its pad to appear; then the game starts without
POLL = 0.05
DEVICES = "/proc/bus/input/devices"
OLD_LIBRARIES = os.path.join(RUNTIME_DIR, "ds5-old-games")
UDEV = [f"{folder}/libudev.so.1" for folder in ("/usr/lib", "/usr/lib64", "/usr/lib/x86_64-linux-gnu")]
DUALSENSES = "0x054c/0x0ce6,0x054c/0x0df2"      # DualSense, DualSense Edge


class Daemon:
    """The ds5 service, seen from the `ds5 run` process."""

    @property
    def running(self):
        return _systemctl("is-active", "--quiet") == 0

    def start(self):
        _systemctl("start")

    def stop(self):
        _systemctl("stop")

    def announce(self, pid):
        """Tells ds5 about the game and waits for the Xbox pad, as many games look for controllers only once."""
        if not _wait_until(lambda: _send(f"run {pid}")) or not _wait_until(_pad_is_there):
            print("ds5: no Xbox controller, starting the game without it (ds5 log)", file=sys.stderr)


def run_game(command, daemon, launch):
    was_running = daemon.running
    try:
        if not was_running:
            daemon.start()
        daemon.announce(os.getpid())
        return launch(command)
    finally:
        if not was_running:
            daemon.stop()


def game_environment(environment, libraries=OLD_LIBRARIES, candidates=UDEV):
    """For the game: libudev.so.0, which old games look for, and only the Xbox pad, not also the real controller."""
    environment = {**environment, "SDL_GAMECONTROLLER_IGNORE_DEVICES": DUALSENSES}
    current = next(filter(os.path.exists, candidates), None)
    if current:
        os.makedirs(libraries, exist_ok=True)
        with suppress(FileExistsError):
            os.symlink(current, os.path.join(libraries, "libudev.so.0"))
        folders = [libraries, environment.get("LD_LIBRARY_PATH", "")]
        environment["LD_LIBRARY_PATH"] = ":".join(filter(None, folders))
    return environment


def launch(command):
    game = subprocess.Popen(command, env=game_environment(os.environ))
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(number, lambda received, _frame: game.send_signal(received))
    return game.wait()


def _systemctl(*words):
    return subprocess.run(["systemctl", "--user", *words, SERVICE], check=False).returncode


def _send(text):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
        try:
            sender.sendto(text.encode(), CONTROL_SOCKET)
        except OSError:
            return False
    return True


def _pad_is_there():
    with open(DEVICES) as file:
        return f'Name="{NAME}"' in file.read()


def _wait_until(condition):
    deadline = time.monotonic() + WAIT
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(POLL)
    return True


def main(command):
    if not command:
        sys.exit("usage: ds5 run GAME [ARGS]")
    try:
        sys.exit(run_game(command, Daemon(), launch))
    except OSError as error:
        sys.exit(f"ds5 run: {error}")

