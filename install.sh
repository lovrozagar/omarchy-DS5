#!/bin/sh
# Installs the launcher, the user service and the touchpad udev rule from this checkout (~/.local/share/ds5).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
install -Dm755 "$here/bin/ds5" "$HOME/.local/bin/ds5"
install -Dm644 "$here/system/ds5.service" "$HOME/.config/systemd/user/ds5.service"
sudo install -Dm644 "$here/system/70-ds5-touchpad.rules" /etc/udev/rules.d/70-ds5-touchpad.rules
sudo udevadm control --reload
systemctl --user daemon-reload
systemctl --user enable --now ds5
