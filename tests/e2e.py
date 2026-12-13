#!/usr/bin/python3
"""End-to-end run of the real daemon against a fake DualSense. Nothing reaches the desktop.

A fake gamepad + touchpad are made through uinput, a daemon is started that looks for them instead of
the real pad, and its ds5-desktop output is grabbed, so the keys it sends are recorded here and never
reach the compositor. Stop ds5.service first (two daemons would fight over the same device name).

    systemctl --user stop ds5; /usr/bin/python3 -m tests.e2e <grant-script>; systemctl --user start ds5

<grant-script> <devnode> must make a new /dev/input node read/writable for this user
(e.g. sudo setfacl -m u:$USER:rw "$1"): uinput-made nodes get no seat ACL of their own."""
import json
import os
import queue
import subprocess
import sys
import threading
import time

import evdev
from evdev import AbsInfo, UInput
from evdev import ecodes as e

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PAD = "ds5-e2e-pad"
SOCKET = os.path.join(os.environ["XDG_RUNTIME_DIR"], "ds5-e2e.sock")
OUTPUT_NAME = f"ds5-e2e-{os.getpid()}"     # never the real daemon's ds5-desktop: grabbing that would freeze the user
GRANT = sys.argv[1]                     # script: grant <devnode>  (makes a node readable for this user)

BUTTON_CODES = {"CROSS": e.BTN_SOUTH, "EAST": e.BTN_EAST, "NORTH": e.BTN_NORTH, "WEST": e.BTN_WEST,
                "L1": e.BTN_TL, "R1": e.BTN_TR, "L2": e.BTN_TL2, "R2": e.BTN_TR2, "CREATE": e.BTN_SELECT,
                "OPTIONS": e.BTN_START, "PS": e.BTN_MODE, "L3": e.BTN_THUMBL, "R3": e.BTN_THUMBR}
DPAD = {"LEFT": (e.ABS_HAT0X, -1), "RIGHT": (e.ABS_HAT0X, 1), "UP": (e.ABS_HAT0Y, -1), "DOWN": (e.ABS_HAT0Y, 1)}
STICK = AbsInfo(128, 0, 255, 0, 0, 0)
HAT = AbsInfo(0, -1, 1, 0, 0, 0)

results = []


def make_pad():
    gamepad = UInput({e.EV_KEY: list(BUTTON_CODES.values()),
                      e.EV_ABS: [(c, STICK) for c in (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY)]
                      + [(e.ABS_HAT0X, HAT), (e.ABS_HAT0Y, HAT)]}, name=PAD)
    touchpad = UInput({e.EV_KEY: [e.BTN_LEFT, e.BTN_TOUCH, e.BTN_TOOL_FINGER, e.BTN_TOOL_DOUBLETAP],
                       e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, 1919, 0, 0, 0)), (e.ABS_Y, AbsInfo(0, 0, 1079, 0, 0, 0))]},
                      name=PAD + " Touchpad", input_props=[e.INPUT_PROP_POINTER, e.INPUT_PROP_BUTTONPAD])
    time.sleep(0.5)
    for name in (PAD, PAD + " Touchpad"):
        grant(name)
    return gamepad, touchpad


def grant(name):
    """Newest /dev/input node with this name, made accessible (found through sysfs: evdev cannot open it yet)."""
    nodes = []
    for entry in os.listdir("/sys/class/input"):
        if entry.startswith("event"):
            with open(f"/sys/class/input/{entry}/device/name") as file:
                if file.read().strip() == name:
                    nodes.append(int(entry[5:]))
    if not nodes:
        raise RuntimeError(f"no input node named {name}")
    path = f"/dev/input/event{max(nodes)}"
    subprocess.run([GRANT, path], check=True)
    return path


def find_output():
    for _ in range(50):
        try:
            return grant(OUTPUT_NAME)
        except RuntimeError:
            time.sleep(0.1)
    raise RuntimeError(OUTPUT_NAME + " never appeared")


class Recorder(threading.Thread):
    def __init__(self, device):
        super().__init__(daemon=True)
        self.device, self.events = device, queue.Queue()

    def run(self):
        for event in self.device.read_loop():
            if event.type in (e.EV_KEY, e.EV_REL):
                self.events.put((event.type, event.code, event.value))

    def drain(self):
        out = []
        while not self.events.empty():
            out.append(self.events.get())
        return out


class Driver:
    def __init__(self, gamepad, touchpad, recorder, log_lines):
        self.gamepad, self.touchpad, self.recorder, self.log_lines = gamepad, touchpad, recorder, log_lines

    def _write(self, device, type_, code, value):
        device.write(type_, code, value)
        device.syn()
        time.sleep(0.03)

    def down(self, name):
        if name in DPAD:
            self._write(self.gamepad, e.EV_ABS, DPAD[name][0], DPAD[name][1])
        else:
            self._write(self.gamepad, e.EV_KEY, BUTTON_CODES[name], 1)

    def up(self, name):
        if name in DPAD:
            self._write(self.gamepad, e.EV_ABS, DPAD[name][0], 0)
        else:
            self._write(self.gamepad, e.EV_KEY, BUTTON_CODES[name], 0)

    def tap(self, *names, hold=0.06):
        for name in names:
            self.down(name)
            time.sleep(hold)
            self.up(name)
            time.sleep(0.05)

    def chord(self, modifier, *names):
        self.down(modifier)
        self.tap(*names)
        self.up(modifier)

    def stick(self, code, value, seconds):
        self._write(self.gamepad, e.EV_ABS, code, value)
        time.sleep(seconds)
        self._write(self.gamepad, e.EV_ABS, code, 128)

    def touch_slide(self, fingers, dx, dy, steps=10):
        pad = self.touchpad
        tool = e.BTN_TOOL_DOUBLETAP if fingers == 2 else e.BTN_TOOL_FINGER
        x, y = 900, 500
        pad.write(e.EV_ABS, e.ABS_X, x); pad.write(e.EV_ABS, e.ABS_Y, y)
        pad.write(e.EV_KEY, e.BTN_TOUCH, 1); pad.write(e.EV_KEY, tool, 1); pad.syn()
        for i in range(1, steps + 1):
            time.sleep(0.01)
            pad.write(e.EV_ABS, e.ABS_X, x + dx * i // steps); pad.write(e.EV_ABS, e.ABS_Y, y + dy * i // steps)
            pad.syn()
        pad.write(e.EV_KEY, e.BTN_TOUCH, 0); pad.write(e.EV_KEY, tool, 0); pad.syn()
        time.sleep(0.05)

    def touch_press(self):
        pad = self.touchpad
        for value in (1, 0):
            pad.write(e.EV_KEY, e.BTN_TOUCH, value); pad.write(e.EV_KEY, e.BTN_LEFT, value); pad.syn()
            time.sleep(0.06)

    def run(self, action, settle=0.3):
        """Do action, return the key presses (names, in order) and the motion it produced."""
        self.recorder.drain()
        action()
        time.sleep(settle)
        events = self.recorder.drain()
        keys = [("+" if v else "-") + _name(c) for t, c, v in events if t == e.EV_KEY]
        motion = {}
        for t, c, v in events:
            if t == e.EV_REL:
                motion[e.REL[c]] = motion.get(e.REL[c], 0) + v
        return keys, motion


def _name(code):
    names = e.KEY.get(code) or e.BTN.get(code)
    names = [names] if isinstance(names, str) else [n for n in names if n != "KEY_MIN_INTERESTING"]
    return names[0].replace("KEY_", "")


def overlays():
    layers = json.loads(subprocess.run(["hyprctl", "layers", "-j"], capture_output=True, text=True).stdout)
    names = set()
    for monitor in layers.values():
        for level in monitor["levels"].values():
            names |= {layer["namespace"] for layer in level}
    return {"osk": "ds5-osk" in names, "help": "ds5-help" in names}


def toasts():
    """How many toast windows are mapped, and on which layer."""
    layers = json.loads(subprocess.run(["hyprctl", "layers", "-j"], capture_output=True, text=True).stdout)
    return [level for monitor in layers.values() for level, entries in monitor["levels"].items()
            for layer in entries if layer["namespace"] == "ds5-toast"]


def check(name, ok, detail=""):
    results.append((name, ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   -> {detail}"), flush=True)


def taps(*names):
    out = []
    for n in names:
        out += ["+" + n, "-" + n]
    return out


def held(*names):
    return ["+" + n for n in names] + ["-" + n for n in reversed(names)]


def main():
    if subprocess.run(["systemctl", "--user", "is-active", "--quiet", "ds5"], check=False).returncode == 0:
        sys.exit("ds5.service is running: stop it first (its overlays would mix with the test's)")
    gamepad, touchpad = make_pad()
    log_lines = []
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}    # the T3 AppImage's, not ours
    env.update(DS5_PAD_NAME=PAD, DS5_SOCKET=SOCKET, DS5_MODE_FILE=SOCKET + ".mode", DS5_DEVICE_NAME=OUTPUT_NAME, LD_PRELOAD="/usr/lib/libgtk4-layer-shell.so",
               PYTHONUNBUFFERED="1")
    daemon = subprocess.Popen(["/usr/bin/python3", os.path.join(ROOT, "ds5.py")], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=lambda: [log_lines.append(l.rstrip()) for l in daemon.stdout], daemon=True).start()
    output = evdev.InputDevice(find_output())
    output.grab()                           # its keys stop here: nothing reaches the desktop
    recorder = Recorder(output)
    recorder.start()
    for _ in range(50):
        if any(" controller " in l or l.split(" ", 1)[-1].startswith("controller ") for l in log_lines):
            break
        time.sleep(0.1)
    check("daemon found the pad", any("controller /dev/input" in l for l in log_lines), log_lines)
    d = Driver(gamepad, touchpad, recorder, log_lines)
    try:
        scenarios(d, gamepad, touchpad)
    except Exception:
        import traceback
        traceback.print_exc()
        check("scenarios ran to the end", False, f"daemon exit code {daemon.poll()}")
    finally:
        daemon.terminate()
        daemon.wait(5)
        print("\n--- daemon log ---\n" + "\n".join(log_lines[-60:]))
        failed = [n for n, ok in results if not ok]
        print(f"\n{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {failed}" if failed else ""))
        sys.exit(1 if failed else 0)


def ensure_closed(d):
    state = overlays()
    if state["osk"]:
        d.run(lambda: d.tap("EAST"))
    if overlays()["help"]:
        subprocess.run([os.path.join(ROOT, "bin", "ds5"), "help"], env=dict(os.environ, XDG_RUNTIME_DIR=os.path.dirname(SOCKET)))


def send(word):
    import socket as s
    sock = s.socket(s.AF_UNIX, s.SOCK_DGRAM)
    sock.sendto(word.encode(), SOCKET)
    time.sleep(0.4)


def scenarios(d, gamepad, touchpad):
    if overlays()["osk"]:
        send("osk")
    check("starts with nothing shown", overlays() == {"osk": False, "help": False}, overlays())

    # ---------------- desktop layer
    print("\n# desktop")
    keys, motion = d.run(lambda: d.stick(e.ABS_X, 255, 0.3))
    check("LS right moves the cursor right", motion.get("REL_X", 0) > 50 and not keys, (keys, motion))
    slow = motion.get("REL_X", 0)
    keys, motion = d.run(lambda: (d.down("R2"), d.stick(e.ABS_X, 255, 0.3), d.up("R2")))
    check("R2 held: cursor ~3x faster", motion.get("REL_X", 0) > 2.2 * slow and not keys, (slow, motion, keys))
    keys, motion = d.run(lambda: d.stick(e.ABS_RY, 255, 0.3))
    check("RS down scrolls down", motion.get("REL_WHEEL_HI_RES", 0) < -100 and motion.get("REL_WHEEL", 0) < 0, motion)
    keys, motion = d.run(lambda: d.stick(e.ABS_RX, 255, 0.3))
    check("RS right scrolls right", motion.get("REL_HWHEEL_HI_RES", 0) > 100, motion)

    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("✕ = left click (after stick)", keys == taps("BTN_LEFT"), keys)
    keys, _ = d.run(lambda: d.tap("DOWN", "CROSS"))
    check("D-pad then ✕ = arrow, Enter", keys == taps("DOWN", "ENTER"), keys)
    d.run(lambda: d.stick(e.ABS_X, 200, 0.05))
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("stick again: ✕ clicks again", keys == taps("BTN_LEFT"), keys)
    for button, expect in [("WEST", taps("BTN_RIGHT")), ("EAST", taps("ESC")), ("NORTH", taps("SPACE")),
                           ("L3", taps("BTN_MIDDLE")), ("R3", held("LEFTMETA", "W")), ("L1", taps("BTN_SIDE")),
                           ("R1", taps("BTN_EXTRA")), ("OPTIONS", held("LEFTMETA", "LEFTALT", "SPACE")),
                           ("PS", held("LEFTMETA", "F")), ("CREATE", taps("ENTER")),
                           ("UP", taps("UP")), ("LEFT", taps("LEFT")), ("RIGHT", taps("RIGHT"))]:
        keys, _ = d.run(lambda b=button: d.tap(b))
        check(f"desktop {button}", keys == expect, keys)

    print("\n# hold L2 (desktop)")
    for button, expect in [("L1", held("LEFTMETA", "LEFTSHIFT", "TAB")), ("R1", held("LEFTMETA", "TAB")),
                           ("UP", taps("VOLUMEUP")), ("DOWN", taps("VOLUMEDOWN")), ("LEFT", taps("MUTE")),
                           ("NORTH", taps("F")), ("WEST", held("LEFTCTRL", "K")), ("EAST", taps("T"))]:
        keys, _ = d.run(lambda b=button: d.chord("L2", b))
        check(f"L2 + {button}", keys == expect, keys)
    keys, _ = d.run(lambda: (d.down("L2"), d.down("L1"), d.up("L2"), d.up("L1")))
    check("L2 let go before L1: nothing stuck", keys == held("LEFTMETA", "LEFTSHIFT", "TAB"), keys)
    keys, _ = d.run(lambda: d.chord("L2", "RIGHT"), settle=0.6)
    check("L2 + → opens the cheat sheet", overlays()["help"] and not keys, (overlays(), keys))
    d.run(lambda: d.chord("L2", "RIGHT"), settle=0.6)
    check("L2 + → closes it", not overlays()["help"], overlays())
    d.run(lambda: d.chord("L2", "OPTIONS"), settle=0.5)
    check("L2 + Options switches auto/manual", any("keyboard auto False" in l for l in d.log_lines[-4:])
          or any("keyboard auto True" in l for l in d.log_lines[-4:]), d.log_lines[-4:])
    d.run(lambda: d.chord("L2", "OPTIONS"), settle=0.5)

    print("\n# touchpad")
    keys, motion = d.run(lambda: d.touch_slide(1, 300, 150))
    check("1 finger moves the cursor", motion.get("REL_X", 0) > 100 and motion.get("REL_Y", 0) > 50, motion)
    keys, motion = d.run(lambda: d.touch_slide(2, 0, 300))
    check("2 fingers down scroll down", motion.get("REL_WHEEL_HI_RES", 0) < -100 and "REL_X" not in motion, motion)
    keys, motion = d.run(lambda: d.touch_press(), settle=0.6)
    check("touchpad press opens the keyboard, no click", overlays()["osk"] and not keys, (overlays(), keys))

    # ---------------- keyboard layer
    print("\n# keyboard open")
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("✕ types the start key g", keys == taps("G"), keys)
    keys, _ = d.run(lambda: d.tap("RIGHT", "CROSS"))
    check("D-pad → then ✕ types h (no arrow sent)", keys == taps("H"), keys)
    keys, _ = d.run(lambda: d.tap("UP", "CROSS"))
    check("D-pad ↑ keeps the column: y", keys == taps("Y"), keys)
    # ✕ must stay off š đ ž č ć: wtype types those straight into the focused window, past the grab
    keys, _ = d.run(lambda: d.tap("UP", "CROSS"))
    check("↑ again: number row above y (6 or 7, equally near)", keys in (taps("6"), taps("7")), keys)
    keys, _ = d.run(lambda: (d.down("LEFT"), time.sleep(0.4), d.up("LEFT"), d.tap("CROSS")))
    check("holding D-pad ← repeats (past 5)", keys in (taps("4"), taps("3"), taps("2")), keys)
    keys, _ = d.run(lambda: d.tap("DOWN", "DOWN", "CROSS"))
    check("↓↓ from there lands on a home-row letter", keys in (taps("S"), taps("D"), taps("A")), keys)
    home = keys
    for button, expect in [("WEST", taps("BACKSPACE")), ("NORTH", taps("SPACE")), ("L1", taps("LEFT")),
                           ("R1", taps("RIGHT")), ("CREATE", taps("TAB")),
                           ("OPTIONS", held("LEFTCTRL", "BACKSPACE")), ("PS", held("LEFTMETA", "F"))]:
        keys, _ = d.run(lambda b=button: d.tap(b))
        check(f"keyboard {button}", keys == expect, keys)
    check("still open after those", overlays()["osk"], overlays())

    keys, _ = d.run(lambda: (d.stick(e.ABS_RX, 255, 0.0), d.tap("CROSS")))
    check("RS → steps one key right", len(keys) == 2 and keys != home, (home, keys))
    keys, _ = d.run(lambda: (d.stick(e.ABS_RX, 0, 0.0), d.tap("CROSS")))
    check("RS ← steps back", keys == home, (home, keys))

    keys, _ = d.run(lambda: d.tap("L3", "CROSS"))
    check("L3 then ✕: one capital", keys[:1] == ["+LEFTSHIFT"] and len(keys) == 4, keys)
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("shift was one-shot", len(keys) == 2 and "LEFTSHIFT" not in str(keys), keys)
    keys, _ = d.run(lambda: (d.tap("L3"), d.tap("L3"), d.tap("CROSS"), d.tap("CROSS")))
    check("L3 twice = caps lock (stays)", keys.count("+LEFTSHIFT") == 2, keys)
    d.run(lambda: (d.tap("L3"), d.tap("L3")))
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("L3 twice again = caps off", "LEFTSHIFT" not in str(keys), keys)

    keys, _ = d.run(lambda: d.tap("R2"))
    check("R2 tap = Enter (pinned: stays open)", keys == taps("ENTER") and overlays()["osk"], (keys, overlays()))
    keys, motion = d.run(lambda: (d.down("R2"), d.stick(e.ABS_X, 255, 0.3), d.up("R2")))
    check("R2 hold + LS = fast mouse, no Enter", "+ENTER" not in keys and motion.get("REL_X", 0) > 2.2 * slow,
          (keys, motion))
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("after the stick ✕ clicks", keys == taps("BTN_LEFT"), keys)
    keys, _ = d.run(lambda: d.tap("RIGHT", "CROSS"))
    check("D-pad again: ✕ types again", len(keys) == 2 and keys[0] not in ("+RIGHT", "+BTN_LEFT"), keys)

    print("\n# keyboard + hold L2")
    for button, expect in [("UP", taps("UP")), ("DOWN", taps("DOWN")), ("CROSS", taps("ENTER")),
                           ("NORTH", taps("F")), ("WEST", held("LEFTCTRL", "K")), ("LEFT", taps("MUTE")),
                           ("OPTIONS", held("LEFTCTRL", "A") + taps("BACKSPACE"))]:
        keys, _ = d.run(lambda b=button: d.chord("L2", b))
        check(f"keyboard L2 + {button}", keys == expect, keys)
    keys, _ = d.run(lambda: (d.down("L2"), d.stick(e.ABS_RY, 255, 0.1), d.up("L2")))
    check("keyboard L2 + RS down = ↓ to the app", keys[:2] == taps("DOWN"), keys)
    keys, _ = d.run(lambda: (d.down("L2"), d.tap("RIGHT"), time.sleep(0.6), d.up("L2")), settle=0.5)
    check("keyboard L2 + → opens the sheet, no stuck repeat", overlays() == {"osk": True, "help": True} and not keys,
          (overlays(), keys))
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("highlight did not run away after L2 + →", len(keys) == 2, keys)
    d.run(lambda: d.chord("L2", "RIGHT"), settle=0.5)
    check("keyboard L2 + → closes the sheet", not overlays()["help"], overlays())

    keys, _ = d.run(lambda: d.tap("R3", "CROSS", "R3"))
    check("R3 = symbols page", len(keys) == 2 and keys != taps("G"), keys)

    keys, _ = d.run(lambda: d.chord("L2", "EAST"), settle=0.5)
    check("keyboard L2 + ○: no t (desktop only), closes", "+T" not in keys and not overlays()["osk"],
          (keys, overlays()))

    print("\n# control socket")
    send("osk")
    check("ds5 osk opens", overlays()["osk"], overlays())
    send("help")
    check("ds5 help opens the sheet", overlays()["help"], overlays())
    send("help")
    send("osk")
    check("and both close", overlays() == {"osk": False, "help": False}, overlays())

    print("\n# game mode")
    time.sleep(3)                                       # let the connect toast expire
    check("toast: gone when nothing happened", toasts() == [], toasts())
    d.run(lambda: d.chord("L2", "PS"), settle=0.9)
    check("toast: game mode shows one, on the overlay layer (above fullscreen)", toasts() == ["3"], toasts())
    check("toast: says game mode", any("mode game" in l for l in d.log_lines[-3:]), d.log_lines[-3:])
    keys, motion = d.run(lambda: (d.tap("CROSS", "NORTH"), d.stick(e.ABS_X, 255, 0.2)))
    check("game mode: controller does nothing", not keys and not motion, (keys, motion))
    keys, _ = d.run(lambda: d.touch_press(), settle=0.5)
    check("game mode: touchpad does not open the keyboard", not overlays()["osk"], overlays())
    d.run(lambda: [d.chord("L2", "PS") for _ in range(2)], settle=0.9)
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("L2 + PS twice: back to desktop", keys == taps("BTN_LEFT"), keys)

    print("\n# toast under spam")
    d.run(lambda: [d.chord("L2", "PS") for _ in range(7)], settle=0.9)     # 7 = 2 rounds and one: ends in game mode
    check("spam: still exactly one toast", toasts() == ["3"], toasts())
    check("spam: ends in game mode", [l for l in d.log_lines if " mode " in l][-1].endswith("mode game"),
          [l for l in d.log_lines if " mode " in l][-2:])
    time.sleep(2.5)
    check("spam: timer restarted by the last press (still up 2.5 s later)", toasts() == ["3"], toasts())
    time.sleep(1.5)
    check("spam: closes by itself", toasts() == [], toasts())
    d.run(lambda: [d.chord("L2", "PS") for _ in range(2)], settle=0.9)
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("spam: back to desktop afterwards", keys == taps("BTN_LEFT"), keys)

    print("\n# reconnect")
    gamepad.close(); touchpad.close()
    time.sleep(1.5)
    check("unplug noticed", any("controller gone" in l for l in d.log_lines[-5:]), d.log_lines[-5:])
    check("unplug: toast says so", toasts() == ["3"], toasts())
    d.gamepad, d.touchpad = make_pad()
    time.sleep(3.5)
    keys, _ = d.run(lambda: d.tap("CROSS"))
    check("plugged back in: works again", keys == taps("BTN_LEFT"), (keys, d.log_lines[-3:]))
    check("plugged back in: touchpad found too", "touchpad None" not in d.log_lines[-1], d.log_lines[-1])
    keys, motion = d.run(lambda: d.touch_slide(1, 300, 150))
    check("plugged back in: touchpad moves the cursor", motion.get("REL_X", 0) > 100, motion)


if __name__ == "__main__":
    main()
