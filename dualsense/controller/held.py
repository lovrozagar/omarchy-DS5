from dataclasses import dataclass
from collections.abc import Callable


@dataclass
class _Hold:
    codes: list
    on_release: Callable | None = None


class HeldButtons:
    """What each held controller button keeps pressed, and what its release does.

    Codes are fixed at press time, so letting go of L2 first can never leave a modifier stuck down."""

    def __init__(self, device):
        self._device = device
        self._holds = {}

    def hold_keys(self, button, codes, then=None):
        self._device.press(codes)
        self._holds[button] = _Hold(codes, then)

    def hold_action(self, button, on_release):
        self._holds[button] = _Hold([], on_release)

    def release(self, button):
        hold = self._holds.pop(button, None)
        if not hold:
            return
        self._device.release(hold.codes)
        if hold.on_release:
            hold.on_release()

    def codes_held(self):
        return {code for hold in self._holds.values() for code in hold.codes}

    def forget_all(self):
        self._holds.clear()
