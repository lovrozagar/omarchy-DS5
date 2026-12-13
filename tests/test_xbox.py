import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from evdev import ecodes as e
from evdev import ff
from evdev.uinput import UInputError

from dualsense.cheatsheet.content import current_layer
from dualsense.control import run_command
from dualsense.controller.session import Session
from dualsense.controller.controller import Controller
from dualsense.mode_file import ModeFile
from dualsense.modes import Mode, Modes
from dualsense.ui import announcements
from dualsense.xbox.mode import XboxMode
from dualsense.xbox.pad import PadDevice, XboxPad
from dualsense.xbox.rumble import Rumble
from dualsense.xbox.run import game_environment, run_game
from dualsense.xbox.runs import GameRuns
from dualsense.xbox.translation import NEUTRAL, translate


class FakeUInput:
    def __init__(self):
        self.written, self.closed = [], False

    def write(self, *event):
        self.written.append(event)

    def syn(self):
        self.written.append("syn")

    def close(self):
        self.closed = True


class FakeMotor:
    """The controller as far as vibration goes."""

    def __init__(self):
        self.effects, self.written = {}, []

    def upload_effect(self, effect):
        if effect.id == -1:
            effect.id = 10 + len(self.effects)
        self.effects[effect.id] = effect.u.ff_rumble_effect.strong_magnitude
        return effect.id

    def erase_effect(self, effect_id):
        del self.effects[effect_id]

    def write(self, *event):
        self.written.append(event)


def key(code, value):
    return SimpleNamespace(type=e.EV_KEY, code=code, value=value)


def syn():
    return SimpleNamespace(type=e.EV_SYN, code=e.SYN_REPORT, value=0)


def new_modes(later=lambda _seconds, action: action()):
    return Modes(os.path.join(tempfile.gettempdir(), "ds5-test-no-such-settings.json"), later)


class TranslationTest(unittest.TestCase):
    def test_the_face_buttons_keep_their_place_on_the_pad(self):
        places = {e.BTN_SOUTH: e.BTN_A, e.BTN_EAST: e.BTN_B, e.BTN_WEST: e.BTN_X, e.BTN_NORTH: e.BTN_Y}
        for dualsense, xbox in places.items():
            self.assertEqual(translate(e.EV_KEY, dualsense, 1), (e.EV_KEY, xbox, 1))

    def test_sticks_reach_both_ends_and_rest_in_the_middle(self):
        for raw, expected in ((0, -32768), (128, 0), (255, 32767)):
            self.assertEqual(translate(e.EV_ABS, e.ABS_X, raw), (e.EV_ABS, e.ABS_X, expected))

    def test_triggers_and_dpad_stay_the_same(self):
        for code, value in ((e.ABS_Z, 200), (e.ABS_RZ, 255), (e.ABS_HAT0X, -1), (e.ABS_HAT0Y, 1)):
            self.assertEqual(translate(e.EV_ABS, code, value), (e.EV_ABS, code, value))

    def test_what_an_xbox_controller_lacks_is_dropped(self):
        self.assertIsNone(translate(e.EV_KEY, e.BTN_TL2, 1))      # its triggers are axes only
        self.assertIsNone(translate(e.EV_ABS, e.ABS_MISC, 1))

    def test_neutral_lets_go_of_everything(self):
        self.assertIn((e.EV_KEY, e.BTN_A, 0), NEUTRAL)
        self.assertIn((e.EV_ABS, e.ABS_X, 0), NEUTRAL)
        self.assertTrue(all(value == 0 for _, _, value in NEUTRAL))


class PadDeviceTest(unittest.TestCase):
    def test_making_the_pad_never_opens_its_device(self):
        """A game that is quick to send a vibration keeps it locked until the pad answers, which would come too late."""
        self.assertIsNone(PadDevice._find_device(mock.Mock(spec=PadDevice), 5))


class XboxPadTest(unittest.TestCase):
    def setUp(self):
        self.made = []
        self.pad = XboxPad(Rumble(), make=self.make, listen=mock.Mock())

    def make(self):
        self.made.append(FakeUInput())
        return self.made[-1]

    def test_opens_once_and_closes(self):
        self.pad.open()
        self.pad.open()
        self.assertEqual(len(self.made), 1)
        self.pad.close()
        self.assertTrue(self.made[0].closed)

    def test_forwards_presses_and_the_end_of_each_report(self):
        self.pad.open()
        self.pad.forward(key(e.BTN_SOUTH, 1))
        self.pad.forward(syn())
        self.assertEqual(self.made[0].written, [(e.EV_KEY, e.BTN_A, 1), "syn"])

    def test_a_closed_pad_ignores_everything(self):
        self.pad.forward(key(e.BTN_SOUTH, 1))
        self.pad.let_go()
        self.pad.close()
        self.assertEqual(self.made, [])

    def test_let_go_releases_everything(self):
        self.pad.open()
        self.pad.let_go()
        self.assertEqual(self.made[0].written, [*NEUTRAL, "syn"])

    def test_no_permission_is_reported_not_raised(self):
        for error in (OSError("no"), UInputError("no")):
            pad = XboxPad(Rumble(), make=mock.Mock(side_effect=error), listen=mock.Mock())
            pad.open()
            pad.forward(key(e.BTN_SOUTH, 1))


class RumbleTest(unittest.TestCase):
    def setUp(self):
        self.motor, self.rumble = FakeMotor(), Rumble()

    def effect(self, strength, effect_id=0):
        effect = ff.Effect(type=e.FF_RUMBLE, id=effect_id)
        effect.u.ff_rumble_effect.strong_magnitude = strength
        return effect

    def test_playing_an_effect_vibrates_the_controller(self):
        self.rumble.attach(self.motor)
        self.rumble.upload(self.effect(500))
        self.rumble.play(0, 1)
        self.assertEqual(self.motor.effects, {10: 500})
        self.assertEqual(self.motor.written, [(e.EV_FF, 10, 1)])

    def test_changing_an_effect_reuses_its_place(self):
        self.rumble.attach(self.motor)
        self.rumble.upload(self.effect(500))
        self.rumble.upload(self.effect(900))
        self.assertEqual(self.motor.effects, {10: 900})

    def test_erasing_takes_it_off_the_controller(self):
        self.rumble.attach(self.motor)
        self.rumble.upload(self.effect(500))
        self.rumble.erase(0)
        self.rumble.play(0, 1)
        self.assertEqual((self.motor.effects, self.motor.written), ({}, []))

    def test_a_reconnected_controller_gets_the_effects_again(self):
        self.rumble.attach(self.motor)
        self.rumble.upload(self.effect(500))
        self.rumble.detach()
        self.rumble.play(0, 1)
        again = FakeMotor()
        self.rumble.attach(again)
        self.rumble.play(0, 1)
        self.assertEqual(again.written, [(e.EV_FF, 10, 1)])

    def test_stop_ends_every_effect(self):
        self.rumble.attach(self.motor)
        self.rumble.upload(self.effect(500))
        self.rumble.stop()
        self.assertEqual(self.motor.written, [(e.EV_FF, 10, 0)])

    def test_strength_setting_is_passed_on(self):
        self.rumble.attach(self.motor)
        self.rumble.play(e.FF_GAIN, 30000)
        self.assertEqual(self.motor.written, [(e.EV_FF, e.FF_GAIN, 30000)])

    def test_the_games_own_effect_is_not_changed(self):
        self.rumble.attach(self.motor)
        effect = self.effect(500, effect_id=3)
        self.rumble.upload(effect)
        self.assertEqual(effect.id, 3)

    def test_a_controller_that_vanishes_mid_effect_is_no_error(self):
        self.motor.write = mock.Mock(side_effect=OSError)
        self.rumble.attach(self.motor)
        self.rumble.upload(self.effect(500))
        self.rumble.play(0, 1)
        self.rumble.stop()


class Later:
    """Stands in for the clock: runs what was asked for when told to."""

    def __init__(self):
        self.waiting = []

    def __call__(self, _seconds, action):
        self.waiting.append(action)

    def pass_time(self):
        waiting, self.waiting = self.waiting, []
        for action in waiting:
            action()


class ModesTest(unittest.TestCase):
    def setUp(self):
        self.later = Later()
        self.modes = new_modes(self.later)

    def press_combo(self, times=1):
        for _ in range(times):
            self.modes.select_next()

    def after(self, presses):
        self.press_combo(presses)
        self.later.pass_time()
        return self.modes.mode

    def test_the_combo_goes_round_the_three_modes(self):
        self.assertIs(self.modes.mode, Mode.DESKTOP)
        self.assertEqual([self.after(1) for _ in range(3)], [Mode.GAME, Mode.XBOX, Mode.DESKTOP])

    def test_the_choice_shows_at_once_but_switches_after_a_moment(self):
        self.press_combo()
        self.assertEqual((self.modes.selected, self.modes.mode), (Mode.GAME, Mode.DESKTOP))
        self.later.pass_time()
        self.assertIs(self.modes.mode, Mode.GAME)

    def test_quick_presses_never_touch_the_modes_in_between(self):
        self.modes.enter(Mode.GAME)
        seen = []
        self.modes.when_game_changes(lambda: seen.append(self.modes.mode))
        self.after(2)
        self.assertEqual(seen, [Mode.DESKTOP])

    def test_only_the_last_press_counts_down(self):
        self.press_combo()
        first, self.later.waiting = self.later.waiting, []
        self.press_combo()
        first[0]()
        self.assertIs(self.modes.mode, Mode.DESKTOP)
        self.later.pass_time()
        self.assertIs(self.modes.mode, Mode.XBOX)

    def test_going_all_the_way_round_changes_nothing(self):
        listener = mock.Mock()
        self.modes.when_game_changes(listener)
        self.after(3)
        listener.assert_not_called()

    def test_picking_a_mode_is_immediate_and_beats_a_combo_still_counting(self):
        self.press_combo()
        self.modes.enter(Mode.XBOX)
        self.later.pass_time()
        self.assertEqual((self.modes.selected, self.modes.mode), (Mode.XBOX, Mode.XBOX))

    def test_both_game_modes_stop_the_desktop_controls(self):
        self.assertFalse(self.modes.game)
        for mode in (Mode.GAME, Mode.XBOX):
            self.modes.enter(mode)
            self.assertTrue(self.modes.game)

    def test_listeners_hear_real_changes_only(self):
        changed, selected = mock.Mock(), mock.Mock()
        self.modes.when_game_changes(changed)
        self.modes.when_selection_changes(selected)
        self.modes.enter(Mode.XBOX)
        self.modes.enter(Mode.XBOX)
        changed.assert_called_once()
        self.assertEqual(selected.call_count, 2)        # asking again shows the popup again

    def test_with_fewer_choices_the_combo_skips_the_rest(self):
        self.modes.offer(Mode.DESKTOP, Mode.XBOX)
        self.modes.enter(Mode.XBOX)
        self.assertEqual([self.after(1), self.after(1)], [Mode.DESKTOP, Mode.XBOX])

    def test_from_a_mode_that_is_not_offered_the_combo_goes_to_the_desktop(self):
        self.modes.offer(Mode.DESKTOP, Mode.XBOX)
        self.modes.enter(Mode.GAME)
        self.assertIs(self.after(1), Mode.DESKTOP)

    def test_names(self):
        self.assertEqual([mode.label for mode in Mode], ["Desktop", "PS5 game", "Xbox game"])


class ModeFileTest(unittest.TestCase):
    def test_the_menu_can_read_the_current_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "mode")
            modes = new_modes()
            ModeFile(path, modes)
            for mode in (Mode.DESKTOP, Mode.XBOX, Mode.GAME):
                modes.enter(mode)
                with open(path) as file:
                    self.assertEqual(file.read(), mode.value)

    def test_a_file_it_may_not_write_is_reported_not_raised(self):
        ModeFile("/no/such/folder/mode", new_modes())


class XboxModeTest(unittest.TestCase):
    def setUp(self):
        self.modes, self.pad, self.rumble = new_modes(), mock.Mock(), mock.Mock()
        self.xbox = XboxMode(self.modes, self.pad, self.rumble)

    def test_the_pad_exists_only_in_xbox_mode(self):
        self.modes.enter(Mode.XBOX)
        self.pad.open.assert_called_once()
        self.modes.enter(Mode.GAME)
        self.pad.close.assert_called_once()
        self.rumble.stop.assert_called_once()

    def test_presses_reach_the_pad_in_xbox_mode_only(self):
        event = key(e.BTN_SOUTH, 1)
        self.xbox.forward(event)
        self.pad.forward.assert_not_called()
        self.modes.enter(Mode.XBOX)
        self.xbox.forward(event)
        self.pad.forward.assert_called_once_with(event)

    def test_a_running_game_keeps_its_pad_while_the_user_is_on_the_desktop(self):
        self.xbox.keep_pad(True)
        self.modes.enter(Mode.XBOX)
        self.modes.enter(Mode.DESKTOP)
        self.pad.close.assert_not_called()
        self.pad.let_go.assert_called()
        self.xbox.keep_pad(False)
        self.pad.close.assert_called_once()

    def test_losing_the_controller_lets_go_of_the_pad(self):
        self.xbox.controller_lost()
        self.rumble.detach.assert_called_once()
        self.pad.let_go.assert_called_once()

    def test_a_new_controller_gets_the_vibration(self):
        self.xbox.controller_found("gamepad")
        self.rumble.attach.assert_called_once_with("gamepad")


class GameRunsTest(unittest.TestCase):
    def setUp(self):
        self.modes, self.xbox, self.ends = new_modes(), mock.Mock(), {}
        self.runs = GameRuns(self.modes, self.xbox, watch=self.watch)

    def watch(self, pid, on_exit):
        self.ends[pid] = lambda: on_exit(pid)

    def test_a_game_gets_xbox_mode_and_the_mode_before_comes_back_after_it(self):
        self.runs.start("7")
        self.assertIs(self.modes.mode, Mode.XBOX)
        self.xbox.keep_pad.assert_called_with(True)
        self.ends[7]()
        self.assertIs(self.modes.mode, Mode.DESKTOP)
        self.xbox.keep_pad.assert_called_with(False)

    def test_game_mode_comes_back_if_that_was_on(self):
        self.modes.enter(Mode.GAME)
        self.runs.start("7")
        self.ends[7]()
        self.assertIs(self.modes.mode, Mode.GAME)

    def test_the_last_of_two_games_switches_back(self):
        self.runs.start("7")
        self.runs.start("8")
        self.ends[7]()
        self.assertIs(self.modes.mode, Mode.XBOX)
        self.ends[8]()
        self.assertIs(self.modes.mode, Mode.DESKTOP)

    def test_a_mode_the_user_picked_meanwhile_stays(self):
        self.runs.start("7")
        self.modes.enter(Mode.GAME)
        self.ends[7]()
        self.assertIs(self.modes.mode, Mode.GAME)

    def test_the_combo_skips_ps5_game_while_the_game_runs(self):
        self.runs.start("7")
        self.modes.select_next()
        self.assertIs(self.modes.mode, Mode.DESKTOP)
        self.modes.select_next()
        self.assertIs(self.modes.mode, Mode.XBOX)
        self.ends[7]()
        self.modes.select_next()
        self.assertIs(self.modes.mode, Mode.GAME)

    def test_a_game_that_is_gone_already_changes_nothing(self):
        runs = GameRuns(self.modes, self.xbox, watch=mock.Mock(side_effect=ProcessLookupError))
        runs.start("7")
        self.assertIs(self.modes.mode, Mode.DESKTOP)
        self.xbox.keep_pad.assert_not_called()


class RunTest(unittest.TestCase):
    def test_the_daemon_is_told_before_the_game_starts(self):
        steps = []
        daemon = mock.Mock(running=True, announce=lambda pid: steps.append("announce"))
        result = run_game(["game"], daemon, launch=lambda command: steps.append("launch") or 3)
        self.assertEqual((steps, result), (["announce", "launch"], 3))
        daemon.start.assert_not_called()
        daemon.stop.assert_not_called()

    def test_ds5_that_was_off_is_off_again_afterwards(self):
        daemon = mock.Mock(running=False)
        run_game(["game"], daemon, launch=lambda command: 0)
        daemon.start.assert_called_once()
        daemon.stop.assert_called_once()

    def test_it_stops_again_even_when_the_game_cannot_start(self):
        daemon = mock.Mock(running=False)
        with self.assertRaises(FileNotFoundError):
            run_game(["game"], daemon, launch=mock.Mock(side_effect=FileNotFoundError))
        daemon.stop.assert_called_once()

    def test_old_games_find_the_library_they_look_for_and_not_the_real_controller(self):
        with tempfile.TemporaryDirectory() as folder:
            current = os.path.join(folder, "libudev.so.1")
            open(current, "w").close()
            libraries = os.path.join(folder, "old-games")
            environment = game_environment({"LD_LIBRARY_PATH": "/x"}, libraries, candidates=[current])
            self.assertEqual(os.readlink(os.path.join(libraries, "libudev.so.0")), current)
        self.assertEqual(environment["LD_LIBRARY_PATH"], libraries + ":/x")
        self.assertIn("0x054c/0x0ce6", environment["SDL_GAMECONTROLLER_IGNORE_DEVICES"])

    def test_without_the_library_the_path_stays_as_it_is(self):
        environment = game_environment({}, "/nowhere", candidates=["/no/such/file"])
        self.assertNotIn("LD_LIBRARY_PATH", environment)


class CommandTest(unittest.TestCase):
    def test_a_word_runs_its_command_with_what_follows_it(self):
        plain, with_value = mock.Mock(), mock.Mock()
        commands = {"game": plain, "run": with_value}
        run_command(commands, "game")
        run_command(commands, "run 42")
        plain.assert_called_once_with()
        with_value.assert_called_once_with("42")

    def test_nonsense_never_raises(self):
        commands = {"game": lambda: None, "run": lambda pid: int(pid)}
        for text in ("", "what", "game 1", "run", "run x"):
            run_command(commands, text)


class SessionTest(unittest.TestCase):
    def test_every_gamepad_event_is_offered_to_xbox_mode_after_the_router(self):
        steps = []
        router = SimpleNamespace(handle=lambda *_: steps.append("router"), touchpad_pressed=None)
        xbox = SimpleNamespace(forward=lambda event: steps.append("xbox"))
        gamepad = SimpleNamespace(fd=1, read=lambda: [key(e.BTN_SOUTH, 1)])
        session = Session(gamepad, None, router, mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock(), xbox)
        session._read(gamepad)
        self.assertEqual(steps, ["router", "xbox"])


    def test_the_combo_that_switches_modes_is_not_a_press_in_the_game(self):
        xbox = mock.Mock()
        router = SimpleNamespace(handle=lambda *_: True, touchpad_pressed=None)
        gamepad = SimpleNamespace(fd=1, read=lambda: [key(e.BTN_MODE, 1)])
        session = Session(gamepad, None, router, mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock(), xbox)
        session._read(gamepad)
        xbox.forward.assert_not_called()


class GrabTest(unittest.TestCase):
    def test_only_game_mode_lets_games_see_the_real_controller(self):
        modes = new_modes()
        parts = [mock.Mock() for _ in range(7)]
        Controller(parts[0], modes, *parts[1:], on_connection=mock.Mock())
        with mock.patch("dualsense.controller.controller.set_grabbed") as grab:
            for mode, grabbed in ((Mode.XBOX, True), (Mode.GAME, False), (Mode.DESKTOP, True)):
                modes.enter(mode)
                self.assertEqual(grab.call_args.args[1], grabbed, mode)


class WordingTest(unittest.TestCase):
    def test_the_toast_lists_the_modes_with_the_current_one_lit(self):
        for mode in Mode:
            toast = announcements.mode(mode, tuple(Mode))
            self.assertEqual(toast.options, ("Desktop", "PS5 game", "Xbox game"))
            self.assertEqual(toast.options[toast.current], mode.label)

    def test_during_a_run_it_lists_what_the_combo_offers(self):
        self.assertEqual(announcements.mode(Mode.XBOX, (Mode.DESKTOP, Mode.XBOX)).options, ("Desktop", "Xbox game"))

    def test_a_mode_outside_the_offer_is_listed_too(self):
        toast = announcements.mode(Mode.GAME, (Mode.DESKTOP, Mode.XBOX))
        self.assertEqual(toast.options[toast.current], "PS5 game")

    def test_the_cheat_sheet_says_which_game_mode(self):
        self.assertEqual(current_layer(Mode.XBOX, False, False)[1], "XBOX GAME")
        self.assertEqual(current_layer(Mode.GAME, False, False)[1], "PS5 GAME")


if __name__ == "__main__":
    unittest.main()
