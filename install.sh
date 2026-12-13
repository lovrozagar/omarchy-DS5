#!/bin/sh
# Installs ds5 from this checkout: the `ds5` command, the user service and the udev rule.
# Asks whether the controller lights go off when it connects, and whether ds5 starts at every login.
# Optional: the controller mic (ds5 mic setup, which asks before each change).
# Each question has flags that answer it: see the usage line.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
home_dir="$HOME/.local/share/ds5"

if [ "$here" != "$home_dir" ]; then
    echo "Clone this repo to $home_dir first: the service runs it from there." >&2
    exit 1
fi

missing=""
/usr/bin/python3 -c "import evdev, cairo" 2>/dev/null || missing="$missing python-evdev python-cairo"
/usr/bin/python3 -c "
import gi
gi.require_version('Gtk', '4.0'); gi.require_version('Gtk4LayerShell', '1.0'); gi.require_version('Adw', '1')
from gi.repository import Adw, Gtk, Gtk4LayerShell" 2>/dev/null || missing="$missing python-gobject gtk4 gtk4-layer-shell libadwaita"
/usr/bin/python3 -c "
import gi
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi" 2>/dev/null || missing="$missing at-spi2-core"
command -v wtype >/dev/null || missing="$missing wtype"
command -v hyprctl >/dev/null || echo "Note: hyprctl not found. ds5 is built for Hyprland." >&2
command -v fcitx5 >/dev/null || echo "Note: no fcitx5, so the keyboard will not open by itself on text fields." >&2
if [ -n "$missing" ]; then
    echo "Missing:$missing" >&2
    echo "Arch: sudo pacman -S --needed$missing" >&2
    exit 1
fi

install -Dm755 "$here/bin/ds5" "$HOME/.local/bin/ds5"
install -Dm644 "$here/system/ds5.service" "$HOME/.config/systemd/user/ds5.service"
sudo install -Dm644 "$here/system/70-ds5.rules" /etc/udev/rules.d/70-ds5.rules
sudo rm -f /etc/udev/rules.d/70-ds5-touchpad.rules          # its old name
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput
sudo udevadm trigger --subsystem-match=sound --sysname-match="card*"
systemctl --user daemon-reload

autostart="" lights="" mic=""
for arg in "$@"; do
    case "$arg" in
        --autostart) autostart=y ;;
        --no-autostart) autostart=n ;;
        --lights-off) lights=n ;;
        --lights-on) lights=y ;;
        --mic) mic=y ;;
        --no-mic) mic=n ;;
        *) echo "usage: install.sh [--autostart | --no-autostart] [--lights-off | --lights-on] [--mic | --no-mic]" >&2; exit 2 ;;
    esac
done

ask() {     # ask <question>: y or n; n when there is nobody to ask
    if [ -t 0 ]; then
        printf "%s [y/N] " "$1" >&2
        read -r reply
        case "$reply" in [yY]*) echo y ;; *) echo n ;; esac
    else
        echo n
    fi
}

[ -n "$lights" ] || { [ "$(ask "Turn the controller lights off when it connects?")" = y ] && lights=n || lights=y; }
if [ "$lights" = n ]; then
    sudo install -Dm644 "$here/system/71-ds5-lights-off.rules" /etc/udev/rules.d/71-ds5-lights-off.rules
else
    sudo rm -f /etc/udev/rules.d/71-ds5-lights-off.rules
fi
sudo udevadm control --reload
sudo udevadm trigger --action=bind --subsystem-match=hid --attr-match=driver=playstation 2>/dev/null || true

[ -n "$mic" ] || mic=$(ask "Set up the controller mic (noise removal, volume, mic buttons on web pages)?")
if [ "$mic" = y ]; then "$HOME/.local/bin/ds5" mic setup || echo "Some mic steps did not work: see above, then run 'ds5 mic setup' again." >&2; fi

[ -n "$autostart" ] || autostart=$(ask "Start ds5 at every login?")
case "$autostart" in
    y) systemctl --user enable --now ds5
       echo "ds5 is running and starts at every login." ;;
    *) systemctl --user disable ds5 2>/dev/null || true
       echo "Installed. ds5 does not start at login: run 'ds5 start' (or 'ds5 stop') when you want it." ;;
esac
[ "$lights" = n ] && echo "Controller lights: off when it connects. 'ds5 lights' switches them." || true
