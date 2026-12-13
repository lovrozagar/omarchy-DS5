"""What each part needs, whether it is there, and how to get it."""
import re
import shutil
from collections.abc import Callable
from typing import NamedTuple

from .noise_filter import find_plugin
from .shell import output_of

OLDEST_WIREPLUMBER = (0, 5)         # first with smart filters
PLUGIN_URL = "https://github.com/Rikorose/DeepFilterNet/releases"


class Dependency(NamedTuple):
    name: str
    present: Callable[[], bool]
    arch_package: str
    elsewhere: str


def wireplumber_version():
    match = re.search(r"libwireplumber (\d+)\.(\d+)", output_of("wireplumber", "--version") or "")
    return (int(match.group(1)), int(match.group(2))) if match else (0, 0)


AMIXER = Dependency("amixer", lambda: bool(shutil.which("amixer")), "alsa-utils", "install alsa-utils")
PIPEWIRE = Dependency("PipeWire", lambda: bool(shutil.which("pipewire")), "pipewire", "install pipewire")
WIREPLUMBER = Dependency("WirePlumber 0.5+", lambda: wireplumber_version() >= OLDEST_WIREPLUMBER, "wireplumber",
                         "install wireplumber 0.5 or newer")
DEEP_FILTER = Dependency("DeepFilterNet plugin", lambda: find_plugin() is not None, "deepfilternet-ladspa",
                         f"put libdeep_filter_ladspa .so from {PLUGIN_URL} in ~/.ladspa")
VOXTYPE = Dependency("Voxtype (dictation)", lambda: bool(shutil.which("voxtype")), "voxtype (AUR)",
                     "see https://voxtype.io")

FOR_GAIN = (AMIXER,)
FOR_FILTER = (PIPEWIRE, WIREPLUMBER, DEEP_FILTER)
FOR_STATUS = (*FOR_GAIN, *FOR_FILTER, VOXTYPE)


def missing(dependencies):
    return [dependency for dependency in dependencies if not dependency.present()]


def how_to_install(dependency):
    if shutil.which("pacman"):
        return f"Arch: {dependency.arch_package}"
    return dependency.elsewhere


def pacman_command(dependencies):
    """The command that installs them, or None where there is no pacman."""
    if not shutil.which("pacman"):
        return None
    return ["sudo", "pacman", "-S", "--needed", *(dependency.arch_package for dependency in dependencies)]
