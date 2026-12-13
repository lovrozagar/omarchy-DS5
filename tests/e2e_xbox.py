#!/usr/bin/python3
"""Xbox mode end to end: the real daemon, a fake DualSense, and a fake game started the way `ds5 run` does it.

    ds5 stop; /usr/bin/python3 -m tests.e2e_xbox; ds5 start

Needs no grant script: the fake controller is a joystick, which systemd hands to the user. Toasts show on screen."""
import os
import subprocess
import sys
import tempfile
import threading
import time

from evdev import AbsInfo, InputDevice, UInput, ecodes as e, ff, list_devices

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAD = "ds5-e2e-xbox-source"
SOCKET = os.path.join(os.environ["XDG_RUNTIME_DIR"], "ds5-e2e-xbox.sock")
os.environ.update(DS5_PAD_NAME=PAD, DS5_SOCKET=SOCKET, DS5_MODE_FILE=SOCKET + ".mode", DS5_DEVICE_NAME=f"ds5-e2e-xbox-{os.getpid()}")

from dualsense.xbox.pad import NAME, PRODUCT, VENDOR
from dualsense.xbox.run import Daemon, launch, run_game

GAME = f"""
import time, select
from evdev import InputDevice, ecodes as e, ff, list_devices
pad = next(d for d in map(InputDevice, list_devices()) if d.info.vendor == {VENDOR} and d.info.product == {PRODUCT})
effect = ff.Effect(e.FF_RUMBLE, -1, 0, ff.Trigger(0, 0), ff.Replay(500, 0),
                   ff.EffectType(ff_rumble_effect=ff.Rumble(strong_magnitude=40000, weak_magnitude=20000)))
number = pad.upload_effect(effect)
pad.write(e.EV_FF, number, 1)
print("ready", flush=True)
end = time.monotonic() + 5
while time.monotonic() < end:
    if select.select([pad.fd], [], [], 0.1)[0]:
        for event in pad.read():
            if event.type in (e.EV_KEY, e.EV_ABS):
                print(event.type, event.code, event.value, flush=True)
"""
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   -> {detail}"), flush=True)
    if not ok:
        failures.append(name)


def fake_dualsense():
    stick, trigger, hat = AbsInfo(128, 0, 255, 0, 0, 0), AbsInfo(0, 0, 255, 0, 0, 0), AbsInfo(0, -1, 1, 0, 0, 0)
    buttons = [e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_TL, e.BTN_TR, e.BTN_TL2, e.BTN_TR2,
               e.BTN_SELECT, e.BTN_START, e.BTN_MODE, e.BTN_THUMBL, e.BTN_THUMBR]
    axes = [(c, stick) for c in (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY)] + [(e.ABS_Z, trigger), (e.ABS_RZ, trigger),
                                                                           (e.ABS_HAT0X, hat), (e.ABS_HAT0Y, hat)]
    return UInput({e.EV_KEY: buttons, e.EV_ABS: axes, e.EV_FF: [e.FF_RUMBLE, e.FF_GAIN]}, name=PAD, max_effects=16)


def record_vibration(pad, log):
    for event in pad.read_loop():
        if event.type == e.EV_FF:
            log.append(("play", event.value))
        elif event.type == e.EV_UINPUT and event.code == e.UI_FF_UPLOAD:
            upload = pad.begin_upload(event.value)
            log.append(("upload", upload.effect.u.ff_rumble_effect.strong_magnitude))
            upload.retval = 0
            pad.end_upload(upload)
        elif event.type == e.EV_UINPUT and event.code == e.UI_FF_ERASE:
            erase = pad.begin_erase(event.value)
            erase.retval = 0
            pad.end_erase(erase)


def names():
    with open("/proc/bus/input/devices") as file:
        return file.read()


def press(pad, kind, code, value, rest=0):
    for state in (value, rest):
        pad.write(kind, code, state)
        pad.syn()
        time.sleep(0.08)


def play(source, seen):
    """What the player does while the game runs; the game's own output is in `seen`."""
    while "ready" not in open(seen).read():
        time.sleep(0.05)
    press(source, e.EV_KEY, e.BTN_WEST, 1)
    press(source, e.EV_ABS, e.ABS_X, 255, 128)
    press(source, e.EV_ABS, e.ABS_RZ, 200)
    source.write(e.EV_KEY, e.BTN_TL2, 1), source.syn(), time.sleep(0.08)
    press(source, e.EV_KEY, e.BTN_MODE, 1)          # L2 + PS: to the desktop
    source.write(e.EV_KEY, e.BTN_TL2, 0), source.syn(), time.sleep(0.8)
    check("on the desktop the game keeps its controller", NAME in names())
    press(source, e.EV_ABS, e.ABS_Y, 200, 128)
    source.write(e.EV_KEY, e.BTN_TL2, 1), source.syn(), time.sleep(0.08)
    press(source, e.EV_KEY, e.BTN_MODE, 1)          # and back
    source.write(e.EV_KEY, e.BTN_TL2, 0), source.syn(), time.sleep(0.8)
    press(source, e.EV_KEY, e.BTN_EAST, 1)


class RunningDaemon(Daemon):
    running = True                                  # the test's own: systemd has nothing to do


def main():
    if subprocess.run(["systemctl", "--user", "is-active", "--quiet", "ds5"], check=False).returncode == 0:
        sys.exit("ds5.service is running: stop it first")
    source, vibration, log_lines = fake_dualsense(), [], []
    threading.Thread(target=record_vibration, args=(source, vibration), daemon=True).start()
    time.sleep(1)
    environment = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    environment.update(LD_PRELOAD="/usr/lib/libgtk4-layer-shell.so", PYTHONUNBUFFERED="1")
    daemon = subprocess.Popen(["/usr/bin/python3", os.path.join(ROOT, "ds5.py")], env=environment,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=lambda: [log_lines.append(line.rstrip()) for line in daemon.stdout], daemon=True).start()
    while not any("controller /dev/input" in line for line in log_lines) and daemon.poll() is None:
        time.sleep(0.1)
    time.sleep(0.3)
    try:
        check("no Xbox controller before", NAME not in names())
        with tempfile.NamedTemporaryFile("w+") as seen:
            threading.Thread(target=play, args=(source, seen.name), daemon=True).start()
            holder = subprocess.Popen([sys.executable, "-m", "tests.e2e_xbox", "game", seen.name], cwd=ROOT)
            code = holder.wait(30)
            time.sleep(0.5)
            events = open(seen.name).read().split("\n")
        check("the game ran", code == 0, code)
        for name, event in (("square arrives as X", f"{e.EV_KEY} {e.BTN_X} 1"),
                            ("stick reaches the end", f"{e.EV_ABS} {e.ABS_X} 32767"),
                            ("trigger arrives", f"{e.EV_ABS} {e.ABS_RZ} 200"),
                            ("after the desktop the game is back in control", f"{e.EV_KEY} {e.BTN_B} 1")):
            check(name, event in events, events)
        check("the mode combo is no press in the game", f"{e.EV_KEY} {e.BTN_MODE} 1" not in events, events)
        check("the desktop's stick stays out of the game", not any(l.startswith(f"{e.EV_ABS} {e.ABS_Y} ") for l in events))
        check("vibration reaches the controller", ("upload", 40000) in vibration and ("play", 1) in vibration, vibration)
        check("no Xbox controller after the game", NAME not in names())
        check("back on the desktop", [l for l in log_lines if " mode " in l][-1].endswith("mode desktop"))
        killed_game_switches_back(log_lines)
        for word in ("xbox", "game", "xbox", "desktop"):
            send(word)
        check("picking modes ends on the desktop", [l for l in log_lines if " mode " in l][-1].endswith("mode desktop"))
        check("no errors in the log", not any("Traceback" in l for l in log_lines))
    finally:
        daemon.terminate()
        daemon.wait(5)
        print("\n".join(log_lines))
    sys.exit(f"failed: {failures}" if failures else 0)


def send(word):
    import socket
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
        sender.sendto(word.encode(), SOCKET)
    time.sleep(0.4)


def killed_game_switches_back(log_lines):
    with tempfile.NamedTemporaryFile("w+") as seen:
        runner = subprocess.Popen([sys.executable, "-m", "tests.e2e_xbox", "game", seen.name], cwd=ROOT)
        while "ready" not in open(seen.name).read():
            time.sleep(0.05)
        runner.kill()
        runner.wait()
        time.sleep(0.5)
    check("a killed run switches back too", log_lines[-1].endswith("xbox pad off"), log_lines[-3:])


if __name__ == "__main__":
    if sys.argv[1:2] == ["game"]:
        with open(sys.argv[2], "w") as out:
            os.dup2(out.fileno(), 1)
            sys.exit(run_game(["/usr/bin/python3", "-c", GAME], RunningDaemon(), launch))
    main()
