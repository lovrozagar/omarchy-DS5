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
| [Controls](#controls) | Every button, per layer: desktop, L2, keyboard, game modes |
| [On-screen keyboard](#on-screen-keyboard) | Layouts, opening it, picking suggestions |
| [Cheat sheet](#cheat-sheet) | The built-in reference and how to read it |
| [Game modes and toasts](#game-modes-and-toasts) | Giving the controller to games, the popups that say what changed |
| [Xbox mode](#xbox-mode) | For games that don't know the PS5 controller |
| [Controller lights](#controller-lights) | Lightbar and player dots off at connect, on / off switch |
| [Microphone](#microphone) | Talk with one combo, cleaned-up controller mic |
| [Commands](#commands) | `ds5 start \| stop \| osk \| help \| desktop \| game \| xbox \| run \| auto \| lights \| mic ...` |
| [Configuration](#configuration) | Settings file, tuning knobs, environment variables, Hyprland device line |
| [Development](#development) | Code map, unit and end-to-end tests |
| [Uninstall](#uninstall) | Remove everything |

## Features

- **Mouse**: left stick or touchpad for the cursor, right stick or two fingers for scrolling, hold R2 for 3× speed.
- **Shortcuts**: back, Esc, play/pause, fullscreen, close window, workspaces, volume, mute, app launcher.
- **On-screen keyboard**: opens by itself on any text field (through fcitx5), or by pressing the touchpad. It has a
  symbols layer, caps lock, and lets you pick the app's own suggestions without leaving it.
- **Cheat sheet**: every control on one screen. The box that applies right now is highlighted.
- **Game modes**: L2 + PS gives the controller to games (Steam, emulators) and takes it back.
- **Xbox mode**: games that don't know the DualSense see an Xbox 360 controller instead, with vibration.
- **Lights**: the lightbar and player dots can stay dark from the moment the controller connects (no blue glow at
  night), and L2 + Create switches them.
- **Talk**: L2 + touchpad press presses the app's own microphone button, or dictates when there is none.
- **Toasts**: a small top-right popup confirms every switch. It shows above fullscreen games, lets clicks through and
  never takes focus.
- Runs as your user (no root daemon) as a systemd user service. Reconnects by itself over USB or Bluetooth.

## Install

Arch / Omarchy packages:

```sh
sudo pacman -S --needed python-evdev python-cairo python-gobject gtk4 gtk4-layer-shell libadwaita at-spi2-core wtype
```

fcitx5 is optional: without it the keyboard only opens by hand. Omarchy already runs it.

```sh
git clone https://github.com/lovrozagar/omarchy-DS5 ~/.local/share/ds5
~/.local/share/ds5/install.sh
```

`install.sh` checks the packages, installs the `ds5` command (`~/.local/bin`), the user service and a udev rule
(`/etc/udev/rules.d/70-ds5.rules`; it asks for sudo). The rule gives your session `/dev/uinput`, the DualSense
touchpad and its lights. Then it asks:

```
Turn the controller lights off when it connects? [y/N]
Set up the controller mic (noise removal, volume, mic buttons on web pages)? [y/N]
Start ds5 at every login? [y/N]
```

- Lights: yes installs a second rule that switches the lightbar and player dots off as soon as the controller connects
  (see [Controller lights](#controller-lights)).
- Mic: yes runs `ds5 mic setup` (see [Microphone](#microphone)).
- Login: yes enables the service. No leaves it off, and you start it with `ds5 start` (or a bar button) when you pick
  up the controller.

To answer without the prompts, pass `--lights-off` / `--lights-on` and `--autostart` / `--no-autostart`,
`--mic` / `--no-mic`. Run it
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
| Touchpad press | Talk: the app's mic button, or dictation | |
| PS | Next mode: desktop, PS5 game, Xbox game | |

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
| L2 + touchpad press | Talk |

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

## Game modes and toasts

**L2 + PS** selects the next mode. `ds5 desktop`, `ds5 game` and `ds5 xbox` go straight to one.

| Mode | Games see | |
|---|---|---|
| Desktop | Nothing | The controller is your mouse and keyboard |
| PS5 game | The real controller | For Steam, emulators and games that know the DualSense |
| Xbox game | An Xbox 360 controller | For games that don't: see [Xbox mode](#xbox-mode) |

The switch happens half a second after the last press, so a game never sees the modes you press through. In both game
modes the only combo still watched is L2 + PS, and the on-screen keyboard stays closed.

Every switch shows a toast in the top-right corner. It shows all states with the current one lit, and the combo that
switches. It sits above fullscreen games, clicks go through it, it never takes focus, and it closes by itself (the
bar at the bottom counts down). Pressing the combo many times in a row updates the same toast. Toasts never stack.

![Game mode toast](docs/toast-game.webp)

| | |
|---|---|
| ![All toasts](docs/toasts.webp) | Controller: Desktop → PS5 game → Xbox game (L2 + PS)<br>Keyboard opens: In text fields ↔ By hand only (L2 + Options)<br>Controller lights: On ↔ Off (L2 + Create)<br>Controller connected: shown when the controller comes back, with the current mode<br>Disconnected: the controller went away (unplugged, Bluetooth off, battery) |

## Xbox mode

Some (mostly older) games don't know the DualSense: no input, or the wrong buttons. In Xbox mode they see an Xbox 360
controller instead. Vibration works. What an Xbox controller lacks is gone in that mode: the touchpad in games, adaptive
triggers, and games show Xbox button pictures. So games that know the DualSense are better off in game mode.

- **One game**: `ds5 run GAME [ARGS]`, for example in the game's launcher. Xbox mode is on while the game runs, then the
  mode before comes back. If ds5 is off, it runs for that game only. The command has to run as long as the game does.
- **By hand**: select **Xbox game** with L2 + PS, or run `ds5 xbox`.

In a game started with `ds5 run`, L2 + PS goes to the desktop and back, and the game keeps its controller meanwhile. `ds5 run` also gives the game `libudev.so.0`, which old Unity games look for and current systems don't have.

## Controller lights

The kernel driver lights the bar blue and one player dot as soon as the controller connects, even before ds5 runs. If
you answered yes to the lights question, a udev rule (`71-ds5-lights-off.rules`) switches them off right after that,
so they never stay on. It works over USB and Bluetooth, whether ds5 is running or not.

**L2 + Create** or `ds5 lights` switches them on or off. With ds5 running a toast confirms it. Without ds5, `ds5
lights` still works. "On" restores the driver's defaults: blue bar, middle dot. In game mode, games and Steam may set
their own colours. The next connect turns the lights off again.

## Microphone

### Talk: L2 + touchpad press

1. Looks for a microphone button in the window you are in and presses it. The cursor does not move. It goes by:
   - the button's name in the code (`voice-search-button`, a `microphone` icon), the same in every language. Web pages,
     Qt, GTK 4 and icon buttons in GTK 3 can have one.
   - else its label, in the 80 languages Chrome is translated to. `tools/build_mic_words.py` makes the word list from
     Chromium's translations (BSD-3-Clause), Unicode CLDR (Unicode-3.0) and Wikidata (CC0).
2. No such button: starts dictating into the focused text field with [Voxtype](https://voxtype.io), if it is running.
   Press L2 + touchpad press again to stop. Voxtype then types what you said.

Finding buttons uses the desktop's accessibility tree, which ds5 switches on when it starts (until you log out). Web
pages in Chrome and Chromium also need `ds5 mic buttons on`, then a full browser restart. It makes pages that change a
lot slower: 7% on a page that only rebuilds buttons. Buttons with neither a telling label nor a telling name in the code can't be found. A site's permission
prompt is yours to answer. In a call, the mic button may be the mute button.

### Controller mic

`ds5 mic setup` asks before each of these. Each one is optional and works without the others. The mic needs USB.

| Command | Does | Needs |
|---|---|---|
| `ds5 mic filter on\|off` | Removes background noise and doubles the level. Apps that record from the controller get it by themselves | PipeWire, WirePlumber 0.5+, DeepFilterNet |
| `ds5 mic gain 48` | The controller's own gain, 0 to 101, which no volume slider shows. ds5 sets it again on every connect | `amixer` |
| `ds5 mic buttons on\|off` | Lets ds5 press mic buttons on web pages (a Chrome start flag) | Arch's Chrome / Chromium launcher |
| `ds5 mic lock on\|off` | Stops Chrome, Chromium and Discord from moving the volume of **any** mic by themselves | PipeWire |
| `ds5 mic status` | What is on, and what is missing | |
| `ds5 mic remove` | Undoes all of the above. Packages stay | |

DeepFilterNet is not part of this repo. On Arch, setup offers to install `deepfilternet-ladspa`. Elsewhere, put the
`libdeep_filter_ladspa` file from [its releases](https://github.com/Rikorose/DeepFilterNet/releases) in `~/.ladspa`.
Without it, apps get the plain microphone.

Too quiet: raise the gain. Distorted when you are loud: lower it. Voice sounds choppy: turn off the noise suppression of
the call app, or the filter.

## Commands

| Command | Does |
|---|---|
| `ds5 start` / `stop` / `restart` / `status` | The `ds5.service` user service |
| `ds5 log` | Follow the log |
| `ds5 osk` | Toggle the on-screen keyboard |
| `ds5 help` | Toggle the cheat sheet |
| `ds5 desktop` / `game` / `xbox` | Go to that [mode](#game-modes-and-toasts) |
| `ds5 next` | The next mode, like L2 + PS |
| `ds5 mode` | Print the mode: `desktop`, `game`, `xbox` or `off` |
| `ds5 run GAME [ARGS]` | Run a game in Xbox mode |
| `ds5 auto` | Toggle whether the keyboard opens by itself |
| `ds5 mic` | Talk: press the focused app's mic button, or dictate |
| `ds5 mic setup \| status \| filter \| gain \| lock \| buttons \| remove` | Controller mic: see [Microphone](#microphone) |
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
(`dualsense/keyboard/`, `dualsense/cheatsheet/`, `dualsense/ui/`). `dualsense/xbox/` is the virtual Xbox controller. `dualsense/hyprland.py` follows the focused monitor and
window, and `dualsense/focus.py` watches fcitx5 for text fields.

```sh
/usr/bin/python3 -m unittest discover -s tests -t .   # unit tests
ds5 stop; /usr/bin/python3 -m tests.e2e <grant-script>; ds5 start   # end to end
ds5 stop; /usr/bin/python3 -m tests.e2e_xbox; ds5 start             # Xbox mode, end to end
```

The end-to-end test makes a fake DualSense through uinput and drives the real daemon with it. Its output device is
grabbed, so nothing reaches your desktop. `<grant-script> <devnode>` must make a new input node readable for you (for
example `sudo setfacl -m u:$USER:rw "$1"`), because uinput-made nodes get no seat ACL. It refuses to run while
`ds5.service` is active.

## Uninstall

```sh
ds5 mic remove
systemctl --user disable --now ds5
rm ~/.local/bin/ds5 ~/.config/systemd/user/ds5.service
sudo rm -f /etc/udev/rules.d/70-ds5.rules /etc/udev/rules.d/71-ds5-lights-off.rules
rm -rf ~/.local/share/ds5 ~/.config/ds5
```
