"""What an on-screen key does when it is pressed."""
from dataclasses import dataclass

CHAR, KEY, CHORD, MODIFIER = "char", "key", "chord", "modifier"     # typed through the virtual device
SWITCH_PAGE, HIDE, CLEAR_FIELD = "page", "hide", "clear"            # handled by the keyboard itself


@dataclass(frozen=True)
class Action:
    kind: str
    value: object = None

    @property
    def is_letter(self):
        return self.kind == CHAR and len(self.value) == 1 and self.value.isalpha()

    @property
    def is_function_key(self):
        """Drawn smaller and dimmer than the keys that type text."""
        return self.kind != CHAR or self.value == " "


def char(ch):
    return Action(CHAR, ch)


def key(name):
    return Action(KEY, name)


def chord(*names):
    return Action(CHORD, names)


def modifier(name):
    """shift, ctrl or alt (sticky: apply to the next key), or caps (lock)."""
    return Action(MODIFIER, name)


SPACE = char(" ")
ENTER = key("ENTER")
PAGE = Action(SWITCH_PAGE)
HIDE_KEYBOARD = Action(HIDE)
CLEAR = Action(CLEAR_FIELD)
