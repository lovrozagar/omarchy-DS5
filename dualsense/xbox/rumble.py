"""Vibration: what the game asks of the Xbox pad, played on the DualSense."""
import threading
from contextlib import suppress

from evdev import ecodes as e
from evdev import ff

NEW_EFFECT = -1


class Rumble:
    """Keeps the game's effects under the game's ids, so a reconnected controller can get them again."""

    def __init__(self):
        self._lock = threading.Lock()
        self._motor = None
        self._effects = {}              # the game's id -> effect
        self._places = {}               # the game's id -> id on the controller

    def attach(self, gamepad):
        with self._lock:
            self._motor, self._places = gamepad, {}

    def detach(self):
        with self._lock:
            self._motor, self._places = None, {}

    def upload(self, effect):
        with self._lock, suppress(OSError):
            self._effects[effect.id] = _copy(effect)
            self._place(effect.id)

    def erase(self, effect_id):
        with self._lock, suppress(OSError):
            self._effects.pop(effect_id, None)
            place = self._places.pop(effect_id, None)
            if place is not None:
                self._motor.erase_effect(place)

    def play(self, code, value):
        """value: how many times an effect plays, 0 = stop; or the setting, for FF_GAIN."""
        with self._lock, suppress(OSError):
            if code >= e.FF_GAIN:
                self._write(code, value)
            elif code in self._effects:
                self._write(self._places[code] if code in self._places else self._place(code), value)

    def stop(self):
        with self._lock, suppress(OSError):
            for place in self._places.values():
                self._write(place, 0)

    def clear(self):
        """The game's pad is gone: free the controller's places too."""
        for effect_id in list(self._effects):
            self.erase(effect_id)

    def _place(self, effect_id):
        if not self._motor:
            return None
        effect = _copy(self._effects[effect_id])
        effect.id = self._places.get(effect_id, NEW_EFFECT)
        self._places[effect_id] = self._motor.upload_effect(effect)
        return self._places[effect_id]

    def _write(self, code, value):
        if self._motor:
            self._motor.write(e.EV_FF, code, value)


def _copy(effect):
    return ff.Effect.from_buffer_copy(effect)
