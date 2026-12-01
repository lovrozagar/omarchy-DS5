#!/bin/sh
# Installs ds5 from this checkout: the `ds5` command, the user service and the udev rule.
# Asks whether ds5 should start at every login. --autostart / --no-autostart answer without asking.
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
systemctl --user daemon-reload

case "${1:-}" in
    --autostart) answer=y ;;
    --no-autostart) answer=n ;;
    *)
        if [ -t 0 ]; then
            printf "Start ds5 at every login? [y/N] "
            read -r answer
        else
            answer=n
        fi ;;
esac
case "$answer" in
    [yY]*) systemctl --user enable --now ds5
           echo "ds5 is running and starts at every login." ;;
    *)     systemctl --user disable ds5 2>/dev/null || true
           echo "Installed. ds5 does not start at login: run 'ds5 start' (or 'ds5 stop') when you want it." ;;
esac
