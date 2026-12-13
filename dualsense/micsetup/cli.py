"""ds5 mic setup | status | filter on|off | gain <0-101> | lock on|off | buttons on|off | remove"""
import subprocess
import sys

from . import browser_buttons, dependencies, gain, noise_filter, volume_lock
from .state import State

USAGE = __doc__
SWITCH = {"on": True, "off": False}
RESTART_BROWSERS = "Close open browsers fully and open them again."
PLUG_IN = "No controller found over USB. Plug it in and run this again."


class UsageError(Exception):
    pass


class MicCommands:
    def __init__(self, state, ask):
        self._state, self._ask = state, ask

    # ---- commands: each returns True if it did what was asked
    def setup(self):
        """One question per change; every change can be undone on its own."""
        results = [self._offer(question, action) for question, action in (
            ("Remove background noise from the controller mic?", lambda: self.filter("on")),
            (f"Make the controller mic louder (gain {gain.SUGGESTED} of {gain.MAXIMUM})?",
             lambda: self.gain(gain.SUGGESTED)),
            ("Let ds5 press mic buttons on web pages (browser pages get a little slower)?",
             lambda: self.buttons("on")),
            ("Stop Chrome, Chromium and Discord from changing the volume of ANY mic by themselves?",
             lambda: self.lock("on")))]
        print("\nChange anything later: " + USAGE)
        return all(results)

    def filter(self, switch):
        on = _parse_switch(switch)
        if not on:
            return not noise_filter.is_installed() or _report(noise_filter.turn(False), "Noise removal off.",
                                                              "Could not turn noise removal off.")
        if not self._provide(dependencies.FOR_FILTER):
            return False
        return _report(noise_filter.install(), "Noise removal on.",
                       f"The filter did not start: journalctl --user -u {noise_filter.SERVICE}")

    def gain(self, value):
        value = _parse_gain(value)
        if not self._provide(dependencies.FOR_GAIN):
            return False
        before = gain.current_gain()
        if before is None:
            return _report(False, "", PLUG_IN)
        if not gain.set_gain(value):
            return _report(False, "", "The controller refused the gain.")
        self._state.set(gain=value, gain_before=self._state.get("gain_before", before))
        return _report(True, f"Mic gain {before} -> {value} of {gain.MAXIMUM}. ds5 sets it again on every connect.", "")

    def buttons(self, switch):
        on = _parse_switch(switch)
        if on and not browser_buttons.flag_files():
            return _report(False, "", f"No Chrome or Chromium launcher found. Start yours with {browser_buttons.FLAG}")
        changed = browser_buttons.turn(on, self._state)
        print("\n".join(f"Changed {path}. {RESTART_BROWSERS}" for path in changed) or "Already so.")
        return True

    def lock(self, switch):
        changed = volume_lock.turn(_parse_switch(switch))
        print(f"Volume lock {switch}. {RESTART_BROWSERS}" if changed else "Already so.")
        return True

    def status(self):
        card, current = gain.find_card(), gain.current_gain()
        print("Controller mic   ", f"connected ({card[1]})" if card else "not connected over USB")
        print("Gain             ", f"{current} of {gain.MAXIMUM}" if current is not None else "unknown")
        print("Noise removal    ", _on_off(noise_filter.is_on()))
        print("Web mic buttons  ", _on_off(browser_buttons.is_on()))
        print("Volume lock      ", _on_off(volume_lock.is_on()))
        for dependency in dependencies.missing(dependencies.FOR_STATUS):
            print("Missing          ", f"{dependency.name}  ({dependencies.how_to_install(dependency)})")
        return True

    def remove(self):
        noise_filter.remove()
        self._restore_gain()
        flags_changed = browser_buttons.turn(False, self._state)
        lock_changed = volume_lock.turn(False)
        self._state.clear()
        print("Mic setup removed. Installed packages stay.", RESTART_BROWSERS if flags_changed or lock_changed else "")
        return True

    # ---- helpers
    def _offer(self, question, action):
        return action() if self._ask(question) else True

    def _provide(self, needed):
        """True once everything needed is there; offers to install it where pacman can."""
        absent = dependencies.missing(needed)
        if not absent:
            return True
        command = dependencies.pacman_command(absent)
        if command and self._ask(f"Install what is missing ({' '.join(command)})?"):
            subprocess.run(command)
            absent = dependencies.missing(needed)
        for dependency in absent:
            print(f"Missing: {dependency.name}  ({dependencies.how_to_install(dependency)})", file=sys.stderr)
        return not absent

    def _restore_gain(self):
        before = self._state.get("gain_before")
        if before is not None and not gain.set_gain(before):
            print("The controller is not plugged in: its gain stays as it is.", file=sys.stderr)


def _on_off(on):
    return "on" if on else "off"


def _report(succeeded, message, problem):
    print(message if succeeded else problem, file=sys.stdout if succeeded else sys.stderr)
    return succeeded


def _parse_switch(word):
    if word not in SWITCH:
        raise UsageError
    return SWITCH[word]


def _parse_gain(value):
    if not str(value).isdecimal() or int(value) > gain.MAXIMUM:
        raise UsageError
    return int(value)


def ask_user(question):
    if not sys.stdin.isatty():
        return False
    return input(f"{question} [y/N] ").strip().lower().startswith("y")


def run(argv, commands):
    """Exit status: 0 done, 1 could not, 2 wrong usage."""
    with_value = {"filter": commands.filter, "gain": commands.gain, "lock": commands.lock, "buttons": commands.buttons}
    plain = {"setup": commands.setup, "status": commands.status, "remove": commands.remove}
    try:
        if len(argv) == 2 and argv[0] in with_value:
            return 0 if with_value[argv[0]](argv[1]) else 1
        if len(argv) == 1 and argv[0] in plain:
            return 0 if plain[argv[0]]() else 1
        raise UsageError
    except UsageError:
        print("usage: " + USAGE, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:], MicCommands(State(), ask_user)))
