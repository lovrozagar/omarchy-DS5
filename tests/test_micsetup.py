import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import mock

from dualsense.micsetup import browser_buttons, cli, dependencies, gain, noise_filter, volume_lock
from dualsense.micsetup.state import State


class TempFolderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def path(self, *parts):
        return os.path.join(self.folder, *parts)

    def write(self, content, *parts):
        os.makedirs(os.path.dirname(self.path(*parts)), exist_ok=True)
        with open(self.path(*parts), "w") as file:
            file.write(content)

    def read(self, *parts):
        with open(self.path(*parts)) as file:
            return file.read()

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        self.addCleanup(patcher.stop)
        return patcher.start()


class GainTest(TempFolderTest):
    def test_finds_the_controller_and_the_edge_by_usb_id(self):
        self.write("046d:0a87\n", "card0", "usbid")
        self.assertIsNone(gain.find_card(self.folder))
        self.write("054c:0df2\n", "card3", "usbid")
        self.assertEqual(gain.find_card(self.folder), ("3", "054c:0df2"))

    def test_reads_the_gain_from_amixer(self):
        self.assertEqual(gain.parse_gain("  ; values=1,min=0,max=101\n  : values=62\n"), 62)
        self.assertIsNone(gain.parse_gain(None))

    def test_connecting_sets_the_saved_gain_only_if_there_is_one(self):
        state = State(self.path("mic.json"))
        self.patch(gain, "wait_for_card", lambda: ("2", "054c:0ce6"))
        set_gain = self.patch(gain, "set_gain", mock.Mock(return_value=True))
        self.assertFalse(gain.apply_saved_gain(state))
        state.set(gain=62)
        self.assertTrue(gain.apply_saved_gain(state))
        set_gain.assert_called_once_with(62)


class NoiseFilterTest(TempFolderTest):
    def test_finds_the_plugin_wherever_it_lives(self):
        self.assertIsNone(noise_filter.find_plugin([self.folder]))
        self.write("", "libdeep_filter_ladspa-0.5.6-x86_64-unknown-linux-gnu.so")
        self.assertTrue(noise_filter.find_plugin(["/nowhere", self.folder]))

    def test_the_config_names_the_plugin_and_the_controller(self):
        with open(os.path.join(noise_filter.TEMPLATES, "ds5-mic.conf")) as file:
            config = noise_filter.render_config(file.read(), "/x/df.so", "054c:0df2")
        self.assertIn('"/x/df.so"', config)
        self.assertIn("USB054c:0df2", config)
        self.assertNotIn("@", config)


class FilterServiceTest(TempFolderTest):
    def install_with(self, card, active):
        for name in ("CONFIG_FILE", "SERVICE_FILE"):
            self.patch(noise_filter, name, self.path(name))
        self.patch(noise_filter, "START_GRACE", 0)
        self.patch(noise_filter, "find_plugin", lambda: "/x/df.so")
        self.patch(noise_filter, "find_card", lambda: card)
        self.patch(noise_filter, "service_is_active", lambda name: active)
        self.patch(noise_filter, "user_service", mock.Mock(return_value=True))
        return noise_filter.install()

    def test_a_filter_that_dies_right_after_starting_is_a_failure(self):
        self.assertFalse(self.install_with(("2", "054c:0ce6"), active=False))
        self.assertTrue(self.install_with(("2", "054c:0ce6"), active=True))

    def test_without_the_controller_it_waits_for_one(self):
        self.assertTrue(self.install_with(None, active=False))


class BrowserButtonsTest(TempFolderTest):
    def setUp(self):
        super().setUp()
        self.file = self.path("chrome-flags.conf")
        self.patch(browser_buttons, "flag_files", lambda: [self.file])
        self.state = State(self.path("mic.json"))

    def test_on_then_off_leaves_the_users_flags(self):
        self.write("--mine", "chrome-flags.conf")
        self.assertEqual(browser_buttons.turn(True, self.state), [self.file])
        self.assertEqual(self.read("chrome-flags.conf"), f"--mine\n{browser_buttons.FLAG}\n")
        self.assertEqual(browser_buttons.turn(True, self.state), [])
        self.assertEqual(browser_buttons.turn(False, self.state), [self.file])
        self.assertEqual(self.read("chrome-flags.conf"), "--mine\n")

    def test_off_keeps_a_flag_the_user_had_before(self):
        self.write(browser_buttons.FLAG + "\n", "chrome-flags.conf")
        browser_buttons.turn(True, self.state)
        self.assertEqual(browser_buttons.turn(False, self.state), [])
        self.assertTrue(browser_buttons.has_flag(self.file))


class VolumeLockTest(TempFolderTest):
    def test_restarts_the_sound_service_only_on_a_change(self):
        self.patch(volume_lock, "CONFIG_FILE", self.path("lock.conf"))
        restart = self.patch(volume_lock, "user_service", mock.Mock())
        self.assertTrue(volume_lock.turn(True))
        self.assertFalse(volume_lock.turn(True))
        self.assertTrue(volume_lock.turn(False))
        self.assertEqual(restart.call_count, 2)


class StateTest(TempFolderTest):
    def test_survives_a_missing_or_broken_file(self):
        state = State(self.path("mic.json"))
        self.assertIsNone(state.get("gain"))
        self.write("not json", "mic.json")
        self.assertIsNone(state.get("gain"))
        state.set(gain=40)
        self.assertEqual(state.get("gain"), 40)


class CommandsTest(TempFolderTest):
    def setUp(self):
        super().setUp()
        self.state = State(self.path("mic.json"))
        self.questions = []
        self.commands = cli.MicCommands(self.state, self.say_no)

    def say_no(self, question):
        self.questions.append(question)
        return False

    def run_command(self, *argv):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return cli.run(list(argv), self.commands)

    def test_wrong_usage(self):
        for argv in ((), ("nonsense",), ("gain",), ("gain", "102"), ("gain", "-1"), ("gain", "loud"),
                     ("filter", "maybe"), ("status", "extra")):
            self.assertEqual(self.run_command(*argv), 2, argv)

    def test_saying_no_to_everything_changes_nothing(self):
        for name in ("filter", "gain", "buttons", "lock"):
            setattr(self.commands, name, mock.Mock(side_effect=AssertionError(name)))
        self.assertEqual(self.run_command("setup"), 0)
        self.assertEqual(len(self.questions), 4)

    def test_gain_remembers_the_value_before_the_first_change(self):
        self.patch(gain, "current_gain", mock.Mock(side_effect=[31, 48]))
        self.patch(gain, "set_gain", mock.Mock(return_value=True))
        self.patch(dependencies, "missing", lambda needed: [])
        self.run_command("gain", "48")
        self.run_command("gain", "62")
        self.assertEqual((self.state.get("gain"), self.state.get("gain_before")), (62, 31))

    def test_gain_without_a_controller_fails_and_saves_nothing(self):
        self.patch(gain, "current_gain", lambda: None)
        self.patch(dependencies, "missing", lambda needed: [])
        self.assertEqual(self.run_command("gain", "48"), 1)
        self.assertIsNone(self.state.get("gain"))

    def test_a_missing_plugin_stops_the_filter_before_anything_is_written(self):
        self.patch(dependencies, "missing", lambda needed: [dependencies.DEEP_FILTER])
        install = self.patch(noise_filter, "install", mock.Mock())
        self.assertEqual(self.run_command("filter", "on"), 1)
        install.assert_not_called()


if __name__ == "__main__":
    unittest.main()
