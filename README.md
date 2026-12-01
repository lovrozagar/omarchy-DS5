# omarchy-DS5

Use a PS5 DualSense controller as the mouse and keyboard on a Hyprland desktop (built on [Omarchy](https://omarchy.org)).
Control it from the couch: cursor, scroll, window and workspace shortcuts, a full on-screen keyboard, a cheat sheet you
can pull up at any time, one button combo that hands the controller to a game and takes it back, and the controller's
lights off if you want them dark.

![On-screen keyboard over YouTube](docs/keyboard.webp)

| | |
|---|---|
| [Features](#features) | What it does |
| [Install](#install) | Packages, `install.sh`, start at login or not |
| [Controls](#controls) | Every button, per layer: desktop, L2, keyboard, game mode |
| [On-screen keyboard](#on-screen-keyboard) | Layouts, opening it, picking suggestions |
| [Cheat sheet](#cheat-sheet) | The built-in reference and how to read it |
| [Game mode and toasts](#game-mode-and-toasts) | Giving the controller to games, the popups that say what changed |
| [Controller lights](#controller-lights) | Lightbar and player dots off at connect, on / off switch |
| [Commands](#commands) | `ds5 start \| stop \| osk \| help \| game \| auto \| lights ...` |
| [Configuration](#configuration) | Settings file, tuning knobs, environment variables, Hyprland device line |
| [Development](#development) | Code map, unit and end-to-end tests |
| [Uninstall](#uninstall) | Remove everything |

## Features

- **Mouse**: left stick or touchpad for the cursor, right stick or two fingers for scrolling, hold R2 for 3× speed.
- **Shortcuts**: back, Esc, play/pause, fullscreen, close window, workspaces, volume, mute, app launcher.
- **On-screen keyboard**: opens by itself on any text field (through fcitx5), or by pressing the touchpad. It has a
  symbols layer, caps lock, and lets you pick the app's own suggestions without leaving it.
- **Cheat sheet**: every control on one screen. The box that applies right now is highlighted.
- **Game mode**: L2 + PS releases the raw controller to games (Steam, emulators) and takes it back.
- **Lights**: the lightbar and player dots can stay dark from the moment the controller connects (no blue glow at
  night), and L2 + Create switches them.
- **Toasts**: a small top-right popup confirms every switch. It shows above fullscreen games, lets clicks through and
  never takes focus.
- Runs as your user (no root daemon) as a systemd user service. Reconnects by itself over USB or Bluetooth.

## Install

Arch / Omarchy packages:

```sh
sudo pacman -S --needed python-evdev python-cairo python-gobject gtk4 gtk4-layer-shell libadwaita wtype
```

fcitx5 is optional: without it the keyboard only opens by hand. Omarchy already runs it.

```sh
git clone https://github.com/lovrozagar/omarchy-DS5 ~/.local/share/ds5
~/.local/share/ds5/install.sh
```

`install.sh` checks the packages, installs the `ds5` command (`~/.local/bin`), the user service and a udev rule
(`/etc/udev/rules.d/70-ds5.rules`; it asks for sudo). The rule gives your session `/dev/uinput`, the DualSense
touchpad and its lights. Then it asks two questions:

```
Turn the controller lights off when it connects? [y/N]
Start ds5 at every login? [y/N]
```

- Lights: yes installs a second rule that switches the lightbar and player dots off as soon as the controller connects
  (see [Controller lights](#controller-lights)).
- Login: yes enables the service. No leaves it off, and you start it with `ds5 start` (or a bar button) when you pick
  up the controller.

To answer without the prompts, pass `--lights-off` / `--lights-on` and `--autostart` / `--no-autostart`. Run it
again any time to change your answers.

Add the virtual device to your Hyprland config, so the cursor speed is exactly what ds5 sends and keys type as US
layout whatever your keyboard layout is:

```lua
-- hyprland.lua
hl.device({ name = "ds5-desktop", accel_profile = "flat", sensitivity = 0, kb_layout = "us" })
```

```ini
# hyprland.conf
device {
    name = ds5-desktop
    accel_profile = flat
    sensitivity = 0
    kb_layout = us
}
```

## Controls

There are three layers. Hold **L2** for functions, and the keyboard layer applies while the on-screen keyboard is open.
The shortcut keys sent are listed so you can map them to your own Hyprland binds. They match Omarchy's defaults.

### Desktop

| Button | Does | Sends |
|---|---|---|
| Left stick | Cursor | |
| Right stick | Scroll | |
| R2 (hold) | Cursor and scroll 3× faster | |
| Touchpad slide | Cursor; two fingers scroll | |
| Touchpad press | Keyboard on / off | |
| × | Click (Enter right after a D-pad press) | |
| □ | Right click | |
| L3 | Middle click | |
| D-pad | Arrow keys | |
| ○ | Back / Esc | Esc |
| △ | Space: play / pause | Space |
| L1 / R1 | Mouse back / forward | |
| Options | App launcher | Super + Alt + Space |
| Create | Enter | Enter |
| PS | Fullscreen | Super + F |
| R3 | Close window | Super + W |

In mpv: △ play / pause, □ `j` (subtitles), ○ `q` (quit), L1 / R1 previous / next chapter.

### Functions: hold L2

| Button | Does | Sends |
|---|---|---|
| L1 / R1 | Previous / next workspace | Super + Shift + Tab / Super + Tab |
| ↑ / ↓ | Volume up / down | |
| ← | Mute | |
| → | Show / hide the cheat sheet | |
| △ | Fullscreen video | f |
| □ | Search box | Ctrl + K |
| ○ | Theater mode | t |
| Options | Keyboard: opens by itself ↔ by hand only | |
| Create | Controller lights on / off | |
| PS | Game mode on / off | |

### Keyboard open

| Button | Does |
|---|---|
| D-pad / right stick | Move between keys (hold to repeat) |
| × | Type the key (hold repeats) |
| □ / △ | Backspace / space |
| R2 | Tap: Enter. Hold: mouse 3× faster (left stick still moves the cursor) |
| L3 | Shift; twice: caps lock |
| L1 / R1 | Text cursor ← / → |
| R3 | Symbols layer |
| Options | Delete word |
| Create | Tab |
| ○ | Close the keyboard |
| PS | Fullscreen |
| Left stick | Mouse; × clicks until you press the D-pad again |
| L2 + ↑ / ↓ | Move in the app's suggestion list, × picks |
| L2 + → | Show / hide the cheat sheet |
| L2 + Options | Clear the whole field |
| L2 + △ / □ | f (fullscreen) / Ctrl + K (search) |

## On-screen keyboard

The keyboard docks at the bottom of the monitor you are working on. Its top row is a legend of the controls. Each
key that has a button shortcut shows a small badge (R2 on Enter, L3 on Shift, R3 on ?123 ...).

![Keyboard](docs/keyboard.webp)

**Symbols** (R3): brackets, punctuation and F-keys on the same grid.

![Symbols layer](docs/keyboard-symbols.webp)

**Hold L2** to reach the app's own list (search suggestions, autocomplete, menus) while you type. The legend turns green
and shows what L2 does: ↑ ↓ move the highlight in the page, × picks it, let go of L2 to keep typing.

![Keyboard with L2 held](docs/keyboard-l2.webp)

The badges at the top right: **PIN** means you opened it by hand, so it stays open until you close it (○). **AUTO / MAN** shows whether it
opens by itself on text fields (L2 + Options toggles it). **EN** is the layout (US, plus č ć đ š ž).

## Cheat sheet

L2 + → (or `ds5 help`) shows every control. The badge at the top says which layer is live (DESKTOP, DESKTOP · L2,
KEYBOARD, GAME), and the box that applies right now is highlighted.

![Cheat sheet](docs/cheatsheet.webp)

It fits any screen. On 1440p and up it shows at full size. On smaller screens (1080p, laptops, portrait monitors,
a TV at scale 2) everything in it shrinks just enough to fit next to your bar, so nothing runs off the edge.

Holding L2 moves the highlight to **Functions**:

![Cheat sheet with L2 held](docs/cheatsheet-l2.webp)

## Game mode and toasts

**L2 + PS** hands the raw controller to games: ds5 stops reading it and lets go of it, so Steam and emulators see a
normal DualSense. The only combo still watched is L2 + PS, which takes the controller back. The on-screen keyboard
closes and stays closed in game mode.

Every switch shows a toast in the top-right corner. It shows both states with the current one lit, and the combo that
switches back. It sits above fullscreen games, clicks go through it, it never takes focus, and it closes by itself (the
bar at the bottom counts down). Pressing the combo many times in a row updates the same toast. Toasts never stack.

![Game mode toast](docs/toast-game.webp)

| | |
|---|---|
| ![All toasts](docs/toasts.webp) | Controller: Desktop ↔ Game (L2 + PS)<br>Keyboard opens: In text fields ↔ By hand only (L2 + Options)<br>Controller lights: On ↔ Off (L2 + Create)<br>Controller connected: shown when the controller comes back, with the current mode<br>Disconnected: the controller went away (unplugged, Bluetooth off, battery) |

## Controller lights

The kernel driver lights the bar blue and one player dot as soon as the controller connects, even before ds5 runs. If
you answered yes to the lights question, a udev rule (`71-ds5-lights-off.rules`) switches them off right after that,
so they never stay on. It works over USB and Bluetooth, whether ds5 is running or not.

**L2 + Create** or `ds5 lights` switches them on or off. With ds5 running a toast confirms it. Without ds5, `ds5
lights` still works. "On" restores the driver's defaults: blue bar, middle dot. In game mode, games and Steam may set
their own colours. The next connect turns the lights off again.

## Commands

| Command | Does |
|---|---|
| `ds5 start` / `stop` / `restart` / `status` | The `ds5.service` user service |
| `ds5 log` | Follow the log |
| `ds5 osk` | Toggle the on-screen keyboard |
| `ds5 help` | Toggle the cheat sheet |
| `ds5 game` | Toggle game mode |
| `ds5 auto` | Toggle whether the keyboard opens by itself |
| `ds5 lights` | Controller lights on / off (works without the service too) |

Bind them to keys, or to a bar button. In Omarchy's shell, a command widget like this toggles the service:

```json
{ "id": "ds5", "type": "command", "text": "󰊴", "tooltip": "DualSense",
  "onClick": "systemctl --user is-active -q ds5 && ds5 stop || ds5 start" }
```

## Configuration

| Where | What |
|---|---|
| `/etc/udev/rules.d/71-ds5-lights-off.rules` | Present: lights off at connect. `install.sh --lights-on` removes it |
| `~/.config/ds5/settings.json` | `{"auto": true}`: keyboard opens by itself on text fields. Written when you toggle it |
| `dualsense/config.py` | Cursor and scroll speed and curves, R2 boost, dead zone, touchpad gain and acceleration, D-pad repeat, `NO_AUTO_OPEN` (window classes that never auto-open the keyboard), `INVERT_SCROLL` |
| `dualsense/bindings.py` | What every button sends, per layer |
| `dualsense/keyboard/layout.py` | Keyboard keys and the symbols layer |
| `dualsense/cheatsheet/content.py` | Cheat sheet text |

Environment variables (mainly for tests):

| Variable | Default | |
|---|---|---|
| `DS5_PAD_NAME` | `DualSense Wireless Controller` | evdev name of the controller to use |
| `DS5_DEVICE_NAME` | `ds5-desktop` | Name of the virtual mouse + keyboard (match it in the Hyprland `device` block) |
| `DS5_SOCKET` | `$XDG_RUNTIME_DIR/ds5.sock` | Socket the `ds5` command talks to |

After editing, run `ds5 restart`.

### Monitors and TVs

Everything is sized in Hyprland's logical pixels, like every other app, so the monitor's scale sets how big ds5 looks.
Scale is per monitor, and ds5 always opens on the focused one, so a desk monitor at scale 1 and a TV at scale 2 work
side by side with nothing to switch. On a 4K TV you sit 3 m from, use scale 2 (1.5 if closer), e.g.
`monitor = HDMI-A-1, 3840x2160@120, auto, 2`. The keyboard sizes itself to the monitor's width, the cheat sheet shrinks
when it would not fit, and toasts are a fixed 360 × 165.

## Development

Start reading at `dualsense/app.py`. The controller thread (`dualsense/controller/`) reads evdev and writes to one uinput
device (`dualsense/output.py`). GTK4 + gtk4-layer-shell draws the keyboard, cheat sheet and toasts
(`dualsense/keyboard/`, `dualsense/cheatsheet/`, `dualsense/ui/`). `dualsense/hyprland.py` follows the focused monitor and
window, and `dualsense/focus.py` watches fcitx5 for text fields.

```sh
/usr/bin/python3 -m unittest discover -s tests -t .   # unit tests
ds5 stop; /usr/bin/python3 -m tests.e2e <grant-script>; ds5 start   # end to end
```

The end-to-end test makes a fake DualSense through uinput and drives the real daemon with it. Its output device is
grabbed, so nothing reaches your desktop. `<grant-script> <devnode>` must make a new input node readable for you (for
example `sudo setfacl -m u:$USER:rw "$1"`), because uinput-made nodes get no seat ACL. It refuses to run while
`ds5.service` is active.

## Uninstall

```sh
systemctl --user disable --now ds5
rm ~/.local/bin/ds5 ~/.config/systemd/user/ds5.service
sudo rm -f /etc/udev/rules.d/70-ds5.rules /etc/udev/rules.d/71-ds5-lights-off.rules
rm -rf ~/.local/share/ds5 ~/.config/ds5
```
