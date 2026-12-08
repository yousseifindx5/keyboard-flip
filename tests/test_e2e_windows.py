"""End to end with the real keyboard and clipboard: a conversion in a real text box.

Opt-in: it opens a small window and types into it for a few seconds (don't touch the
keyboard meanwhile). Runs in CI when the Tests workflow is started by hand with "e2e",
or locally with:

    set KF_E2E=1
    python -m unittest tests.test_e2e_windows -v
"""
import copy
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyboardflip import config, winapi  # noqa: E402
from keyboardflip.engine import Engine  # noqa: E402

ENABLED = sys.platform == "win32" and bool(os.environ.get("KF_E2E"))


@unittest.skipUnless(ENABLED, "set KF_E2E=1 to run it (Windows; it types into a window for a few seconds)")
class RealTyping(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.title("Keyboard Flip e2e")
        self.root.geometry("420x160+200+200")
        self.root.attributes("-topmost", True)
        self.box = tk.Text(self.root, font=("Segoe UI", 14))
        self.box.pack(fill="both", expand=True)
        self.pump(0.3)
        self.root.focus_force()
        self.box.focus_set()
        winapi.focus_window(int(self.root.wm_frame(), 16))
        self.pump(0.5)
        if not winapi.foreground_is_ours():
            self.skipTest("could not bring the test window to the front")
        self.clipboard = winapi.clipboard_snapshot()

    def tearDown(self):
        if self.clipboard is not None:
            winapi.clipboard_restore(self.clipboard)
        self.root.destroy()

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def run_in_background(self, action, timeout=10):
        done = threading.Event()
        threading.Thread(target=lambda: (action(), done.set()), daemon=True).start()
        end = time.monotonic() + timeout
        while not done.is_set() and time.monotonic() < end:
            self.root.update()  # the window must answer while the engine copies and pastes
            time.sleep(0.01)
        self.pump(0.4)
        self.assertTrue(done.is_set(), "the conversion did not finish")

    def test_the_last_word_is_converted_and_the_clipboard_restored(self):
        winapi.set_clipboard_text("keep me", private=False)
        winapi.type_text("hello")
        self.pump(0.3)
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["settings"]["switch_layout"] = False  # don't change the keyboard of the machine running the test
        engine = Engine(cfg, lambda *args, **kwargs: None)
        engine.practice = True  # conversions inside Keyboard Flip's own windows are allowed (like the tour)
        self.run_in_background(lambda: engine._run(cfg["rules"][0]))
        self.assertEqual(self.box.get("1.0", "end-1c"), "اثممخ")
        self.assertEqual(winapi.get_clipboard_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
