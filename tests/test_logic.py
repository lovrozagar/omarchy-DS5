import os
import unittest
from types import SimpleNamespace
from unittest import mock

from evdev import ecodes

from dualsense.controller.buttons import ButtonRouter
from dualsense.controller.held import HeldButtons
from dualsense.controller.pacing import DpadRepeat, StickSteps
from dualsense.controller.pad_state import PadState
from dualsense.controller.sticks import curve, stick_axis
from dualsense.focus import TextFocusWatcher, focused_input_context
from dualsense.keyboard.actions import char, chord, key
from dualsense.keyboard.highlight import Highlight
from dualsense.keyboard.layout import TOTAL_WIDTH, place_keys
from dualsense.keyboard.typist import Typist
from dualsense.keymap import CTRL, SHIFT, SUPER, char_codes, keys
from dualsense.mic import Mic
from dualsense.mic_button import focused_windows, rank
from dualsense.mic_identity import identity_of, is_mic_identity
from dualsense.modes import Mode
from dualsense.output import MotionAccumulator
from dualsense.ui import announcements
from tests.fakes import FakeDevice, FakeModes


class KeymapTest(unittest.TestCase):
    def test_letters_digits_and_shifted_symbols(self):
        self.assertEqual(char_codes("a"), keys("A"))
        self.assertEqual(char_codes("A"), [SHIFT] + keys("A"))
        self.assertEqual(char_codes("?"), [SHIFT] + keys("SLASH"))

    def test_characters_outside_the_us_layout_have_no_keys(self):
        self.assertIsNone(char_codes("č"))
        self.assertIsNone(char_codes("€"))


class TypistTest(unittest.TestCase):
    def setUp(self):
        self.device = FakeDevice()
        self.typist = Typist(self.device)

    def test_sticky_shift_capitalises_one_letter(self):
        self.typist.toggle("shift")
        self.typist.press(char("a"))
        self.assertEqual(self.device.down, {SHIFT, *keys("A")})
        self.typist.release()
        self.assertFalse(self.typist.uppercase)

    def test_ctrl_with_a_character_presses_the_bare_key(self):
        self.typist.toggle("ctrl")
        self.typist.press(char("c"))
        self.assertEqual(self.device.down, {CTRL, *keys("C")})

    def test_chords_ignore_sticky_modifiers(self):
        self.typist.toggle("alt")
        self.typist.press(chord("LEFTCTRL", "V"))
        self.assertEqual(self.device.down, set(keys("LEFTCTRL", "V")))

    def test_unicode_goes_through_wtype(self):
        with mock.patch("dualsense.keyboard.typist.spawn") as spawn:
            self.typist.press(char("č"))
        spawn.assert_called_once_with("wtype", "č")

    def test_caps_lock_and_shift_cancel_out(self):
        self.typist.toggle("caps")
        self.typist.toggle("shift")
        self.typist.press(char("a"))
        self.assertEqual(self.device.down, set(keys("A")))

    def test_shift_tapped_twice_quickly_is_caps_lock(self):
        self.typist.tap_shift(10.0)
        self.typist.tap_shift(10.2)
        self.assertTrue(self.typist.caps)
        self.assertNotIn("shift", self.typist.sticky)

    def test_shift_tapped_slowly_toggles_shift(self):
        self.typist.tap_shift(10.0)
        self.typist.tap_shift(11.0)
        self.assertFalse(self.typist.caps)
        self.assertNotIn("shift", self.typist.sticky)

    def test_named_keys_take_sticky_shift(self):
        self.typist.toggle("shift")
        self.typist.press(key("END"))
        self.assertEqual(self.device.down, {SHIFT, *keys("END")})


class LayoutTest(unittest.TestCase):
    def test_rows_fill_the_main_block_exactly(self):
        for page in ("abc", "sym"):
            for row in range(5):
                main = [k for k in place_keys(page) if k.row == row and k.x < 15]
                self.assertAlmostEqual(sum(k.key.width for k in main), 15, msg=(page, row))

    def test_side_block_ends_at_total_width(self):
        self.assertAlmostEqual(max(k.x + k.key.width for k in place_keys("abc")), TOTAL_WIDTH)


class HighlightTest(unittest.TestCase):
    def setUp(self):
        self.keys = place_keys("abc")
        self.highlight = Highlight()
        self.highlight.attach(self.keys)

    def label(self):
        return self.keys[self.highlight.index].key.label

    def test_starts_on_g(self):
        self.assertEqual(self.label(), "g")

    def test_up_and_down_keep_the_column(self):
        self.highlight.move(-1, 0)
        self.assertEqual(self.label(), "t")
        self.highlight.move(1, 0)
        self.assertEqual(self.label(), "g")

    def test_left_wraps_around_the_row(self):
        self.highlight.point_at(next(i for i, k in enumerate(self.keys) if k.key.label == "Caps"))
        self.highlight.move(0, -1)
        self.assertEqual(self.label(), "Hide")


class MotionTest(unittest.TestCase):
    def test_fractions_carry_over_and_notches_follow_hi_res(self):
        device = FakeDevice()
        motion = MotionAccumulator(device)
        motion.add_cursor(0.6, 0)
        motion.flush()
        motion.add_cursor(0.6, 0)
        motion.add_scroll(vertical=130)
        motion.flush()
        self.assertEqual(device.events, [("move", [(ecodes.REL_X, 1), (ecodes.REL_WHEEL_HI_RES, 130),
                                                    (ecodes.REL_WHEEL, 1)])])


class SticksTest(unittest.TestCase):
    def test_dead_zone_and_full_tilt(self):
        self.assertEqual(stick_axis(128 + 10), 0.0)
        self.assertEqual(stick_axis(255), 1.0)
        self.assertEqual(stick_axis(0), -1.0)

    def test_curve_keeps_the_sign(self):
        self.assertAlmostEqual(curve(-0.5, 2), -0.25)


class PacingTest(unittest.TestCase):
    def test_dpad_repeats_after_the_delay(self):
        repeat = DpadRepeat()
        repeat.start((0, 1), now=0)
        self.assertIsNone(repeat.due(0.1))
        self.assertEqual(repeat.due(0.3), (0, 1))
        self.assertIsNone(repeat.due(0.31))

    def test_stick_steps_along_the_stronger_axis(self):
        steps = StickSteps()
        self.assertIsNone(steps.step(0.3, 0.1, now=0))
        self.assertEqual(steps.step(0.2, -0.9, now=0), (-1, 0))
        self.assertIsNone(steps.step(0.2, -0.9, now=0.01))


class FocusTest(unittest.TestCase):
    DEBUG = ("Group [wayland:] has 2 InputContext(s)\n"
             "  IC [aaa] program:code frontend:wayland_v2 cap:72 focus:0\n"
             "  IC [bbb] program:google-chrome frontend:wayland_v2 cap:80072 focus:1\n")

    def test_finds_the_focused_context(self):
        self.assertEqual(focused_input_context(self.DEBUG), "bbb")
        self.assertIsNone(focused_input_context(self.DEBUG.replace("focus:1", "focus:0")))

    def test_blur_waits_for_the_debounce(self):
        calls = []
        watcher = TextFocusWatcher.__new__(TextFocusWatcher)
        watcher._on_focus, watcher._on_blur = lambda: calls.append("focus"), lambda: calls.append("blur")
        watcher._focused = watcher._lost_at = None
        watcher.update("bbb", 0)
        watcher.update(None, 1)
        watcher.update(None, 1.2)
        watcher.update(None, 1.4)
        self.assertEqual(calls, ["focus", "blur"])


class RouterTest(unittest.TestCase):
    def setUp(self):
        self.device = FakeDevice()
        self.pad, self.mic = PadState(), mock.Mock()
        self.modes = FakeModes()
        self.keyboard = mock.Mock(visible=False, typing_mode=True)
        self.router = ButtonRouter(self.device, HeldButtons(self.device), self.pad, self.modes, self.keyboard,
                                   cheat_sheet=mock.Mock(), active_window=SimpleNamespace(class_name=None),
                                   lights=mock.Mock(), mic=self.mic)
        patcher = mock.patch("dualsense.controller.buttons.on_main_thread")
        self.on_main = patcher.start()
        self.addCleanup(patcher.stop)

    def press(self, *buttons):
        for button in buttons:
            self.router.handle(button, True)

    def test_r3_closes_the_window_even_after_a_stuck_shift(self):
        self.device.set_key(SHIFT, True)
        self.press("R3")
        self.assertEqual(self.device.down, {SUPER, *keys("W")})

    def test_cross_clicks_after_the_stick_and_presses_enter_after_the_dpad(self):
        self.press("CROSS")
        self.assertIn(ecodes.BTN_LEFT, self.device.down)
        self.router.handle("CROSS", False)
        self.press("DOWN")
        self.router.handle("DOWN", False)
        self.press("CROSS")
        self.assertIn(keys("ENTER")[0], self.device.down)

    def test_l2_functions_on_the_desktop(self):
        self.press("L2", "EAST")
        self.assertEqual(self.device.down, set(keys("T")))

    def test_l2_touchpad_press_talks_on_the_desktop_and_with_the_keyboard_open(self):
        self.press("L2")
        for visible in (False, True):
            self.keyboard.visible = visible
            self.router.touchpad_pressed()
        self.assertEqual(self.mic.toggle.call_count, 2)

    def test_touchpad_press_alone_toggles_the_keyboard(self):
        self.router.touchpad_pressed()
        self.on_main.assert_called_with(self.keyboard.toggle_pinned)
        self.mic.toggle.assert_not_called()

    def test_stick_clicks_do_nothing_while_l2_is_held(self):
        self.press("L2", "L3", "R3")
        self.assertEqual(self.device.down, set())

    def test_releasing_l2_first_leaves_nothing_stuck(self):
        self.press("L2", "L1")
        self.router.handle("L2", False)
        self.router.handle("L1", False)
        self.assertEqual(self.device.down, set())

    def test_l2_ps_selects_the_next_mode_and_game_modes_ignore_the_rest(self):
        self.press("L2", "PS")
        self.assertEqual(self.modes.next_presses, 1)
        self.modes.game = True
        self.press("CROSS")
        self.assertEqual(self.device.down, set())

    def test_it_says_which_press_was_the_mode_combo(self):
        self.assertFalse(self.router.handle("L2", True))
        self.assertTrue(self.router.handle("PS", True))
        self.assertFalse(self.router.handle("PS", False))

    def test_theater_mode_is_desktop_only(self):
        self.keyboard.visible = True
        self.press("L2", "EAST")
        self.assertEqual(self.device.down, set())
        self.on_main.assert_any_call(self.keyboard.hide, "○")

    def test_keyboard_r2_tap_is_enter_but_not_after_a_boost(self):
        self.keyboard.visible = True
        self.press("R2")
        self.router.handle("R2", False)
        self.assertEqual(self.device.events, [(keys("ENTER")[0], True), (keys("ENTER")[0], False)])
        self.device.events.clear()
        self.press("R2")
        self.pad.left_stick_moved()
        self.router.handle("R2", False)
        self.assertEqual(self.device.events, [])

    def test_keyboard_l2_up_goes_to_the_app(self):
        self.keyboard.visible = True
        self.press("L2", "UP")
        self.assertEqual(self.device.down, set(keys("UP")))


if __name__ == "__main__":
    unittest.main()


GAME, DESKTOP = (Mode.GAME, tuple(Mode)), (Mode.DESKTOP, tuple(Mode))


class AnnouncementsTest(unittest.TestCase):
    def test_each_mode_says_how_to_switch_back(self):
        self.assertEqual(announcements.mode(*GAME).keys, "L2 + PS")
        self.assertEqual(announcements.mode(*DESKTOP).keys, "L2 + PS")

    def test_game_mode_stays_up_longer_and_is_coloured_differently(self):
        game, desktop = announcements.mode(*GAME), announcements.mode(*DESKTOP)
        self.assertGreater(game.seconds, desktop.seconds)
        self.assertNotEqual(game.kind, desktop.kind)

    def test_the_switch_lights_the_current_state(self):
        game, desktop = announcements.mode(*GAME), announcements.mode(*DESKTOP)
        self.assertEqual(game.options[game.current], "PS5 game")
        self.assertEqual(desktop.options[desktop.current], "Desktop")
        manual = announcements.keyboard_auto(False)
        self.assertEqual(manual.options[manual.current], "By hand only")

    def test_reconnecting_shows_which_mode_the_controller_is_in(self):
        for state in (GAME, DESKTOP):
            self.assertEqual(announcements.connected(*state).current, announcements.mode(*state).current)
            self.assertIn("connected", announcements.connected(*state).label)

    def test_every_kind_has_a_style(self):
        from dualsense.ui.toast import KINDS
        events = [announcements.mode(*GAME), announcements.mode(*DESKTOP), announcements.keyboard_auto(True),
                  announcements.keyboard_auto(False), announcements.connected(*GAME), announcements.lost(),
                  announcements.lights(True), announcements.lights(False),
                  *(announcements.mic(o) for o in ("app", "dictate", "stop", "none"))]
        self.assertTrue({event.kind for event in events} <= set(KINDS))


class MicTest(unittest.TestCase):
    def test_code_names_beat_the_language_of_the_page(self):
        self.assertEqual(rank("音声で検索", "style-scope div voice-search-button"), 0)
        for identity in ("mic", "MicButton", "composer-speech-button", "speech-to-text"):
            self.assertTrue(is_mic_identity(identity), identity)
        for identity in ("microsoft-btn", "dynamic-btn", "invoice-button", "text-to-speech-button", "voice-settings"):
            self.assertFalse(is_mic_identity(identity), identity)

    def test_labels_work_in_other_languages_and_word_forms(self):
        for label in ("Pretražujte glasom", "Pretraživanje po glasu", "Sprachsuche", "Recherche vocale", "음성으로 검색",
                      "Mikrofon einschalten", "Включить микрофон", "打开麦克风", "マイクをオン", "Uključi mikrofon"):
            self.assertIsNotNone(rank(label), label)
        for label in ("Postavke mikrofona", "Настройки микрофона", "麦克风设置", "Dopusti mikrofon", "マイクロソフト",
                      "Buscar", "Pretraživanje", "Sesi kapat", "Moj centar za oglase"):
            self.assertIsNone(rank(label), label)

    def test_a_label_in_any_language_that_says_something_else_beats_the_code(self):
        self.assertIsNone(rank("Настройки микрофона", "mic-button"))

    def test_identity_takes_in_the_icon_and_a_wrapper_of_its_own_but_not_a_shared_toolbar(self):
        def node(role, identity="", children=(), name=""):
            made = mock.Mock()
            made.get_role_name.return_value, made.get_name.return_value = role, name
            made.get_attributes.return_value, made.get_accessible_id.return_value = {"id": identity}, ""
            made.get_child_count.return_value = len(children)
            made.get_child_at_index.side_effect = lambda i: children[i]
            made.get_parent.return_value = None
            for child in children:
                child.get_parent.return_value = made
            return made
        icon = node("image", name="audio-input-microphone-symbolic")
        alone, with_icon, neighbour = node("button"), node("button", children=[icon]), node("button")
        wrapper = node("section", "voice-search-button", [alone])
        node("section", "mic-toolbar", [wrapper, with_icon, neighbour])
        self.assertTrue(is_mic_identity(identity_of(alone)))
        self.assertTrue(is_mic_identity(identity_of(with_icon)))
        self.assertFalse(is_mic_identity(identity_of(neighbour)))

    def test_focused_window_is_found_despite_profile_suffix_and_popups(self):
        page, popup, other = mock.Mock(), mock.Mock(), mock.Mock()
        for window, name in ((page, "YouTube - Google Chrome - Ana"), (popup, ""), (other, "Mail - Google Chrome - Ana")):
            window.get_name.return_value = name
        self.assertEqual(focused_windows([popup, other, page], "YouTube - Google Chrome", "active"), [page])

    def test_microphone_buttons_rank_by_how_clearly_they_say_so(self):
        for name in ("Search with your voice", "Search by voice", "Pretraživanje glasom"):
            self.assertIsNotNone(rank(name), name)
        self.assertEqual(rank("Search with your voice"), 1)
        self.assertLess(rank("Start dictation"), rank("Turn on microphone"))

    def test_other_buttons_are_left_alone(self):
        for name in ("", None, "Microsoft", "Invoice", "Glasanje", "Mute (m)", "Mute tab", "Microphone settings",
                     "Select microphone", "Search", "Allow microphone", "Voicemail"):
            self.assertIsNone(rank(name), name)

    def run_mic(self, states, pressed):
        results, voxtype = [], mock.Mock(return_value="")
        with mock.patch("dualsense.mic.dictation_state", side_effect=states), \
                mock.patch("dualsense.mic.press_focused_app", return_value=pressed) as press, \
                mock.patch("dualsense.mic._voxtype", voxtype):
            results = Mic(on_result=None)._act()
        return results, voxtype.call_args, press.called

    def test_the_apps_own_button_wins(self):
        self.assertEqual(self.run_mic(["idle"], "Search with your voice"), (("app", "Search with your voice"), None, True))

    def test_without_a_button_it_dictates_and_the_next_press_stops_it(self):
        self.assertEqual(self.run_mic(["idle", "idle"], None), (("dictate", ""), mock.call("record", "start"), True))
        self.assertEqual(self.run_mic(["recording"], None), (("stop", ""), mock.call("record", "stop"), False))

    def test_without_either_it_says_so(self):
        self.assertEqual(self.run_mic(["", ""], None)[0], ("none", ""))


class LightsTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from dualsense.lights import Lights
        self.root = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.root)
        self.make("input9:rgb:indicator", brightness="255", max_brightness="255", multi_intensity="0 0 128")
        for n in range(1, 6):
            self.make(f"input9:white:player-{n}", brightness="1" if n == 3 else "0", max_brightness="1")
        self.lights = Lights(os.path.join(self.root, "*"))
        self.changes = []
        self.lights.when_changed(self.changes.append)

    def make(self, name, **files):
        os.makedirs(os.path.join(self.root, name))
        for file, value in files.items():
            with open(os.path.join(self.root, name, file), "w") as handle:
                handle.write(value + "\n")

    def read(self, name, file):
        with open(os.path.join(self.root, name, file)) as handle:
            return handle.read().strip()

    def test_toggle_turns_everything_off_then_back_to_the_drivers_defaults(self):
        self.lights.toggle()
        self.assertFalse(self.lights.on)
        self.assertEqual(self.read("input9:rgb:indicator", "multi_intensity"), "0 0 0")
        self.lights.toggle()
        self.assertEqual(self.read("input9:rgb:indicator", "brightness"), "255")
        self.assertEqual(self.read("input9:rgb:indicator", "multi_intensity"), "0 0 128")
        self.assertEqual([self.read(f"input9:white:player-{n}", "brightness") for n in range(1, 6)],
                         ["0", "0", "1", "0", "0"])
        self.assertEqual(self.changes, [False, True])

    def test_no_controller_changes_nothing(self):
        from dualsense.lights import Lights
        lights = Lights(os.path.join(self.root, "missing*"))
        lights.when_changed(self.changes.append)
        lights.toggle()
        self.assertEqual(self.changes, [])

    def test_a_file_it_may_not_write_is_reported_not_raised(self):
        os.chmod(os.path.join(self.root, "input9:rgb:indicator", "multi_intensity"), 0o444)
        if os.access(os.path.join(self.root, "input9:rgb:indicator", "multi_intensity"), os.W_OK):
            self.skipTest("running as root")
        self.lights.toggle()
        self.assertEqual(self.changes, [])


class FitTest(unittest.TestCase):
    def test_fits_already_means_full_size(self):
        from dualsense.ui.fit import fit_factor
        self.assertEqual(fit_factor((1000, 1100), (650, 700), (2520, 1400)), 1.0)

    def test_shrinks_by_the_tighter_side_allowing_for_parts_that_do_not_scale(self):
        from dualsense.ui.fit import PROBE_FACTOR, fit_factor
        full, probe = (1000, 1100), (650, 700)          # 1100 -> 700 between 1 and 0.6: slope 1000 per unit
        factor = fit_factor(full, probe, (1880, 1000))
        self.assertAlmostEqual(factor, 0.9)
        self.assertLess(factor, 1000 / 1100)            # more than a plain ratio: not everything shrinks
        self.assertGreater(PROBE_FACTOR, 0)

    def test_never_below_the_minimum(self):
        from dualsense.ui.fit import MIN_FACTOR, fit_factor
        self.assertEqual(fit_factor((1000, 1100), (650, 700), (300, 300)), MIN_FACTOR)

    def test_scaled_css_is_scoped_and_keeps_hairlines(self):
        from dualsense.ui.fit import scaled_css
        css = scaled_css(0.5, "sheet", ".a, .b { padding: 20px; font-size: 10pt; border: 1px solid red; }\n"
                                        "@keyframes x { from { opacity: 0; } to { opacity: 1; } }")
        self.assertEqual(css, ".sheet .a, .sheet .b { padding: 10.00px; font-size: 5.00pt; border: 1px solid red; }")
