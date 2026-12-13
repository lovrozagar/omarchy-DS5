"""Lets ds5 see the buttons inside web pages: a Chrome start flag in the files Arch's browser launchers read."""
import os
import shutil

from .shell import read_text, write_text

FLAG = "--force-renderer-accessibility=complete"
FLAG_FILES = {          # launcher -> its flags file
    "google-chrome-stable": "chrome-flags.conf",
    "chromium": "chromium-flags.conf",
}


def flag_files(config_home=os.path.expanduser("~/.config")):
    return [os.path.join(config_home, name) for launcher, name in FLAG_FILES.items() if shutil.which(launcher)]


def has_flag(path):
    return FLAG in read_text(path).splitlines()


def is_on():
    return any(has_flag(path) for path in flag_files())


def add_flag(path):
    """True if it was not there yet."""
    if has_flag(path):
        return False
    content = read_text(path)
    if content and not content.endswith("\n"):
        content += "\n"
    write_text(path, content + FLAG + "\n")
    return True


def remove_flag(path):
    if not has_flag(path):
        return False
    kept = [line for line in read_text(path).splitlines() if line != FLAG]
    write_text(path, "".join(line + "\n" for line in kept))
    return True


def turn(on, state):
    """The files that changed. Off only touches files this command added the flag to."""
    ours = state.get("flag_files", [])
    if on:
        changed = [path for path in flag_files() if add_flag(path)]
        state.set(flag_files=sorted({*ours, *changed}))
    else:
        changed = [path for path in ours if remove_flag(path)]
        state.set(flag_files=[])
    return changed
