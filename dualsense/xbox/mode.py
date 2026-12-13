from ..modes import Mode


class XboxMode:
    """Connects the mode, the controller and the Xbox pad."""

    def __init__(self, modes, pad, rumble):
        self._modes, self._pad, self._rumble = modes, pad, rumble
        self._keep = False
        modes.when_game_changes(self._follow)

    def keep_pad(self, keep):
        """A game started with `ds5 run` keeps its controller while the user is on the desktop."""
        self._keep = keep
        self._follow()

    def forward(self, event):
        if self._modes.mode is Mode.XBOX:
            self._pad.forward(event)

    def controller_found(self, gamepad):
        self._rumble.attach(gamepad)

    def controller_lost(self):
        self._rumble.detach()
        self._pad.let_go()

    def _follow(self):
        if self._modes.mode is Mode.XBOX:
            self._pad.open()
            return
        self._rumble.stop()
        if self._keep:
            self._pad.open()
            self._pad.let_go()
        else:
            self._pad.close()
