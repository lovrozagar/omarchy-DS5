"""What the toast says for each event: plain data, no GTK, so it can be tested and read in one place.

A switch shows both of its states with the current one lit, so you see where you are and where L2 + ... goes."""
from typing import NamedTuple

from ..modes import Mode


class Announcement(NamedTuple):
    label: str                  # small caps line on top: what this is about
    kind: str                   # css class: colour of the lit state and the countdown
    options: tuple = ()         # a switch's states, in order ...
    current: int = 0            # ... and the one that is on
    headline: str = ""          # instead of options, for events that are not a switch
    keys: str = ""              # controls spec drawn as keycaps, e.g. "L2 + PS"
    hint: str = ""
    seconds: float = 2.5


def mode(current, offered):
    """offered: what L2 + PS goes through."""
    game = current is not Mode.DESKTOP
    listed = [mode for mode in Mode if mode in offered or mode is current]
    return Announcement("Controller", "game" if game else "desktop", tuple(mode.label for mode in listed),
                        listed.index(current), keys="L2 + PS", hint="for the next one", seconds=3.5 if game else 2.5)


def keyboard_auto(auto_open):
    return Announcement("Keyboard opens", "keyboard", ("In text fields", "By hand only"), int(not auto_open),
                        keys="L2 + Opt", hint="to switch")


def lights(on):
    return Announcement("Controller lights", "lights", ("On", "Off"), int(not on), keys="L2 + Create", hint="to switch")


def mic(outcome, button=""):
    if outcome == "none":
        return Announcement("Microphone", "lost", headline="Nothing to talk to", hint="no mic button, no dictation")
    if outcome == "app":
        return Announcement("Microphone", "mic", headline="Mic pressed", hint=_short(button))
    return Announcement("Dictation", "mic", ("Listening", "Off"), int(outcome == "stop"), keys="L2 + Touchpad",
                        hint="to stop" if outcome == "dictate" else "to talk")


def _short(name, limit=34):
    return name if len(name) <= limit else name[:limit - 1].rstrip() + "…"


def connected(current, offered):
    return mode(current, offered)._replace(label="Controller connected")


def lost():
    return Announcement("Controller", "lost", headline="Disconnected", hint="waiting for it to come back")
