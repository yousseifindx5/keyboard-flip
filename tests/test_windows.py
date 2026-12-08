"""Checks against the real Windows API. Skipped on other systems.

The clipboard test changes the clipboard (and puts it back afterwards), so it only runs on
CI or when KF_CLIPBOARD_TESTS=1 is set.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyboardflip import winapi  # noqa: E402
from keyboardflip.layouts import get_layout  # noqa: E402

WINDOWS = sys.platform == "win32"
TOUCH_CLIPBOARD = WINDOWS and bool(os.environ.get("CI") or os.environ.get("KF_CLIPBOARD_TESTS"))


@unittest.skipUnless(WINDOWS, "Windows only")
class RealWindows(unittest.TestCase):
    def test_a_layout_read_from_windows_matches_the_built_in_table(self):
        before = sorted(int(h) for h in winapi.installed_layouts())
        normal, shift = winapi.read_layout("00000409")  # English (US)
        table = get_layout("en-US")
        for slot, letter in enumerate(table["normal"]):
            if letter.isalpha():
                self.assertEqual(normal[slot], letter)
                self.assertEqual(shift[slot], table["shift"][slot])
        # Reading a layout must never take one out of the user's language list.
        self.assertEqual(sorted(int(h) for h in winapi.installed_layouts()), before)

    def test_installed_keyboards_are_recognised(self):
        layouts = winapi.installed_layouts()
        self.assertTrue(layouts)
        for hkl in layouts:
            klid = winapi.hkl_klid(hkl)
            self.assertTrue(klid is None or re.fullmatch("[0-9A-F]{8}", klid), klid)
        self.assertIsInstance(winapi.window_layout(), int)

    def test_window_helpers_answer_without_crashing(self):
        self.assertIsInstance(winapi.foreground_window(), int)
        where = winapi.caret_position()
        self.assertTrue(where is None or len(where) == 2)
        self.assertIsInstance(winapi.focus_is_password(), bool)
        self.assertIsNotNone(winapi.input_idle_seconds())
        area = winapi.work_area(0, 0)
        self.assertTrue(area and area[2] > area[0] and area[3] > area[1])

    def test_the_typing_hook_starts_and_stops(self):
        hook = winapi.InputHook(lambda *args: None, lambda: None)
        self.assertTrue(hook.start())
        self.assertFalse(hook.stalled())
        hook.stop()
        self.assertFalse(hook.running)

    @unittest.skipUnless(TOUCH_CLIPBOARD, "changes the clipboard: runs on CI, or with KF_CLIPBOARD_TESTS=1")
    def test_clipboard_snapshot_round_trip(self):
        original = winapi.clipboard_snapshot()
        try:
            text = "Keyboard Flip ✓ اختبار"
            self.assertTrue(winapi.set_clipboard_text(text, private=False))
            snapshot = winapi.clipboard_snapshot()
            winapi.set_clipboard_text("something else")
            self.assertTrue(winapi.clipboard_restore(snapshot))
            self.assertEqual(winapi.get_clipboard_text(), text)
            self.assertTrue(winapi.clipboard_restore([]))  # an empty clipboard stays empty
            self.assertEqual(winapi.get_clipboard_text(), "")
        finally:
            if original is not None:
                winapi.clipboard_restore(original)


if __name__ == "__main__":
    unittest.main()
