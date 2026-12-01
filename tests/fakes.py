from types import SimpleNamespace


class FakeDevice:
    """Records what would go out through the virtual device."""

    def __init__(self):
        self.events = []
        self.down = set()

    def set_key(self, code, down):
        self.events.append((code, down))
        (self.down.add if down else self.down.discard)(code)

    def press(self, codes):
        for code in codes:
            self.set_key(code, True)

    def release(self, codes):
        for code in reversed(codes):
            self.set_key(code, False)

    def tap(self, codes):
        self.press(codes)
        self.release(codes)

    def keys_down(self):
        return set(self.down)

    def move(self, events):
        self.events.append(("move", events))


class FakeModes(SimpleNamespace):
    def __init__(self):
        super().__init__(game=False, auto_open=True, game_toggles=0)

    def toggle_game(self):
        self.game_toggles += 1
