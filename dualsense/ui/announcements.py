"""What the toast says for each event: plain data, no GTK, so it can be tested and read in one place.

A switch shows both of its states with the current one lit, so you see where you are and where L2 + ... goes."""
from typing import NamedTuple


class Announcement(NamedTuple):
    label: str                  # small caps line on top: what this is about
    kind: str                   # css class: colour of the lit state and the countdown
    options: tuple = ()         # a switch's states, in order ...
    current: int = 0            # ... and the one that is on
    headline: str = ""          # instead of options, for events that are not a switch
    keys: str = ""              # controls spec drawn as keycaps, e.g. "L2 + PS"
    hint: str = ""
    seconds: float = 2.5


def mode(game):
    return Announcement("Controller", "game" if game else "desktop", ("Desktop", "Game"), int(game),
                        keys="L2 + PS", hint="to switch", seconds=3.5 if game else 2.5)


def keyboard_auto(auto_open):
    return Announcement("Keyboard opens", "keyboard", ("In text fields", "By hand only"), int(not auto_open),
                        keys="L2 + Opt", hint="to switch")


def lights(on):
    return Announcement("Controller lights", "lights", ("On", "Off"), int(not on), keys="L2 + Create", hint="to switch")


def connected(game):
    return mode(game)._replace(label="Controller connected")


def lost():
    return Announcement("Controller", "lost", headline="Disconnected", hint="waiting for it to come back")
