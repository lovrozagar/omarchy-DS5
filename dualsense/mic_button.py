"""Finds the microphone button of an app and presses it, through AT-SPI (the desktop's accessibility tree).

Runs as a child process (python3 -m dualsense.mic_button <pid> <window title>): a stuck or crashing app can't take
ds5 down with it. Prints the pressed button's name; exit 1 when there is none.

Pressing goes through the button's own accessibility action, so the cursor does not move, and browsers count it as a
real click (needed before a page may listen)."""
import sys
import time

from .mic_identity import BUTTON_ROLES, identity_of, is_mic_identity
from .mic_labels import KINDS, is_other_button, label_rank

TIME_LIMIT = 2.0                # seconds to search a huge page
MAX_CHILDREN = 1000


def rank(label, identity=""):
    """0 is the best match; None is not a microphone button. A label that says something else wins over the code."""
    by_label = label_rank(label)
    if is_mic_identity(identity) and not is_other_button(label):
        return 0
    return None if by_label is None else by_label + 1


def best_button(root, showing, deadline):
    """The best-named visible button under root. `showing` is AT-SPI's SHOWING state."""
    best, best_rank, pending = None, len(KINDS) + 1, [root]
    while pending and time.monotonic() < deadline:
        node = pending.pop()
        try:
            if node.get_role_name() in BUTTON_ROLES and node.get_state_set().contains(showing):
                found = rank(node.get_name(), identity_of(node))
                if found is not None and found < best_rank:
                    best, best_rank = node, found
                    if found == 0:
                        break
            count = min(node.get_child_count(), MAX_CHILDREN)
            pending += [child for child in (node.get_child_at_index(i) for i in range(count)) if child]
        except Exception:           # the node went away while we looked (pages change under us)
            continue
    return best


def press_in_app(pid, title):
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    Atspi.init()
    deadline = time.monotonic() + TIME_LIMIT
    desktop = Atspi.get_desktop(0)
    windows = []
    for index in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(index)
        try:
            if app and app.get_process_id() == pid:
                windows += [w for w in (app.get_child_at_index(i) for i in range(app.get_child_count())) if w]
        except Exception:
            continue
    buttons = []
    for window in focused_windows(windows, title, Atspi.StateType.ACTIVE):
        button = best_button(window, Atspi.StateType.SHOWING, deadline)
        if button:
            name = button.get_name() or "Microphone"
            if button.do_action(0):
                return name
            buttons.append(name)
    print(f"no button pressed: {len(windows)} windows, "
          f"{len(focused_windows(windows, title, Atspi.StateType.ACTIVE))} focused, refused {buttons}",
          file=sys.stderr)
    return None


def focused_windows(windows, title, active):
    """Never a window you aren't looking at. Tooltips and popups count as windows too, and browsers may add the profile
    to the title here ("YouTube - Google Chrome - Ana") but not in the compositor."""
    if len(windows) <= 1:
        return windows
    by_title = [w for w in windows if (w.get_name() or "") == title] or \
               [w for w in windows if title and (w.get_name() or "").startswith(title + " - ")]
    return by_title or [w for w in windows if w.get_state_set().contains(active)]


if __name__ == "__main__":
    pressed = press_in_app(int(sys.argv[1]), sys.argv[2])
    if pressed is None:
        sys.exit(1)
    print(pressed)
