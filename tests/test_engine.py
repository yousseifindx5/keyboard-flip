"""Runs the engine against a fake Windows (clipboard + keys), so the logic is tested anywhere."""
import copy
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyboardflip import config, winapi  # noqa: E402
from keyboardflip import engine as engine_module  # noqa: E402
from keyboardflip.autofix import Fix  # noqa: E402
from keyboardflip.engine import STALE_LOCK, Engine, Gate  # noqa: E402

EN, AR = 0x04090409, 0x04010401
KLIDS = {EN: "00000409", AR: "00000401"}
TEXT, PICTURE = 13, 8  # clipboard formats


class FakeWindows:
    """A tiny text box: `selection` is what is selected, `items` what is on the clipboard."""

    def __init__(self, selection, clipboard="old clipboard", picture=None, readable=True):
        self.selection, self.seq = selection, 0
        self.items = ([(TEXT, clipboard)] if clipboard else []) + ([(PICTURE, picture)] if picture else [])
        self.readable = readable
        self.sent, self.events, self.undone, self.switched = [], [], 0, []
        self.process, self.ours, self.hkl, self.layouts = "notepad.exe", False, EN, [EN, AR]

    @property
    def clipboard(self):
        return next((data for fmt, data in self.items if fmt == TEXT), "")

    def send_combo(self, *vks):
        self.sent.append(list(vks))
        if list(vks) == [winapi.VK_LCTRL, winapi.VK_C] or list(vks) == [0xA2, 0x2D]:
            if self.selection:
                self.items, self.seq = [(TEXT, self.selection)], self.seq + 1
        elif list(vks) == [winapi.VK_LCTRL, winapi.VK_V] or list(vks) == [0xA0, 0x2D]:
            self.selection = self.clipboard
        elif list(vks) == [winapi.VK_LCTRL, winapi.VK_Z]:
            self.undone += 1

    def set_clipboard_text(self, text, private=True):
        self.items, self.seq = [(TEXT, text)], self.seq + 1
        return True

    def clipboard_snapshot(self):
        return list(self.items) if self.readable else None

    def clipboard_restore(self, items):
        self.items, self.seq = list(items), self.seq + 1
        return True

    def switch_layout(self, hwnd, hkl):
        self.switched.append(hkl)
        return True

    def patch(self):
        names = dict(
            send_combo=self.send_combo, set_clipboard_text=self.set_clipboard_text,
            get_clipboard_text=lambda: self.clipboard, clipboard_seq=lambda: self.seq,
            clipboard_snapshot=self.clipboard_snapshot, clipboard_restore=self.clipboard_restore,
            wait_clipboard_change=lambda seq, timeout: self.seq != seq,
            foreground_process_name=lambda: self.process, foreground_window=lambda: 1,
            foreground_is_ours=lambda: self.ours, caret_position=lambda: (100, 200),
            release_modifiers=lambda: None, focus_window=lambda hwnd: None,
            send_keys=lambda events: self.events.append(list(events)),
            installed_layouts=lambda: list(self.layouts), window_layout=lambda hwnd=None: self.hkl,
            hkl_klid=KLIDS.get, switch_layout=self.switch_layout)
        return mock.patch.multiple(winapi, **names)


def make_engine():
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    toasts = []
    engine = Engine(cfg, lambda text, ok=True, where=None: toasts.append((text, ok)))
    return engine, cfg, toasts


class EngineFlow(unittest.TestCase):
    def test_convert_replaces_selection_and_restores_clipboard(self):
        engine, cfg, toasts = make_engine()
        win = FakeWindows("hello")
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(win.selection, "اثممخ")
        self.assertEqual(win.clipboard, "old clipboard")
        self.assertEqual(len(engine.history), 1)
        self.assertEqual(engine.history[0]["before"], "hello")
        self.assertTrue(toasts[-1][1])

    def test_pictures_and_files_on_the_clipboard_come_back(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("hello", clipboard="caption", picture=b"BM\x00picture")
        before = list(win.items)
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(win.selection, "اثممخ")
        self.assertEqual(win.items, before)

    def test_an_empty_clipboard_stays_empty(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("hello", clipboard="")
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(win.selection, "اثممخ")
        self.assertEqual(win.items, [])  # the converted text must not stay behind

    def test_a_clipboard_that_cannot_be_read_is_left_alone(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("hello", readable=False)
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(win.selection, "اثممخ")
        self.assertEqual(win.clipboard, "اثممخ")  # better than emptying something we couldn't read

    def test_the_toast_appears_next_to_the_text_cursor(self):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        seen = []
        engine = Engine(cfg, lambda text, ok=True, where=None: seen.append(where))
        with FakeWindows("hello").patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(seen, [(100, 200)])

    def test_history_can_be_turned_off(self):
        engine, cfg, _ = make_engine()
        cfg["settings"]["history"] = False
        win = FakeWindows("hello")
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(len(engine.history), 0)
        self.assertEqual(len(engine.undo_stack), 1)  # undo still works

    def test_history_is_never_written_to_disk(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("hello")
        with win.patch(), mock.patch("builtins.open", side_effect=AssertionError("wrote a file")):
            engine._run(cfg["rules"][0])
        self.assertEqual(win.selection, "اثممخ")
        self.assertEqual(len(engine.history), 1)
        engine.clear_history()
        self.assertEqual(len(engine.history), 0)

    def test_a_history_file_from_an_old_version_is_deleted(self):
        folder = tempfile.mkdtemp()
        old = os.path.join(folder, "history.json")
        with open(old, "w", encoding="utf-8") as f:
            f.write("[]")
        with mock.patch.object(config, "HISTORY_FILE", old):
            config.delete_history_file()
        self.assertFalse(os.path.exists(old))

    def test_case_cycles_and_selects_the_text_again(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("hello world")
        with win.patch():
            engine._change_case()
            self.assertEqual(win.selection, "HELLO WORLD")
            self.assertEqual(len(win.events), 1)
            self.assertEqual(len(win.events[0]), 2 * len("HELLO WORLD") + 2)
            engine._change_case()
            self.assertEqual(win.selection, "Hello world")
            engine._change_case()
            self.assertEqual(win.selection, "hello world")

    def test_reselect_can_be_turned_off(self):
        engine, cfg, _ = make_engine()
        cfg["settings"]["case_reselect"] = False
        win = FakeWindows("hello")
        with win.patch():
            engine._change_case()
        self.assertEqual(win.events, [])

    def test_undo_goes_back_one_change_at_a_time(self):
        engine, cfg, toasts = make_engine()
        win = FakeWindows("hello")
        with win.patch():
            engine._run(cfg["rules"][0])  # hello -> Arabic
            engine._run(cfg["rules"][1])  # Arabic -> hello
            engine._undo()
            engine._undo()
            engine._undo()  # nothing left
        self.assertEqual(win.undone, 2)
        self.assertFalse(toasts[-1][1])

    def test_undo_stack_is_limited_to_ten(self):
        engine, cfg, _ = make_engine()
        with FakeWindows("x").patch():
            for _ in range(15):
                engine._remember("m", "a", "b")
        self.assertEqual(len(engine.undo_stack), 10)

    def test_preview_can_cancel_or_apply(self):
        for answer, expected in ((False, "hello"), (True, "اثممخ")):
            engine, cfg, _ = make_engine()
            cfg["settings"]["preview"] = True
            engine.request = lambda kind, *args, a=answer: args[-1](a) if kind == "preview" else None
            win = FakeWindows("hello")
            with win.patch():
                engine._run(cfg["rules"][0])
            self.assertEqual(win.selection, expected)

    def test_own_window_gets_a_clear_message(self):
        engine, cfg, toasts = make_engine()
        win = FakeWindows("hello")
        win.ours = True
        with win.patch():
            engine._run(cfg["rules"][0])
            self.assertEqual(win.selection, "hello")
            engine.practice = True
            engine._run(cfg["rules"][0])
        self.assertEqual(win.selection, "اثممخ")
        self.assertFalse(toasts[0][1])

    def test_administrator_programs_get_a_clear_message(self):
        engine, cfg, toasts = make_engine()
        win = FakeWindows("")
        win.process = ""  # Windows hides the name of elevated programs
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(toasts, [(engine_module.tr("admin_app"), False)])

    def test_a_stuck_worker_cannot_block_forever(self):
        engine, cfg, _ = make_engine()
        engine._gate.enter()
        engine._gate._since = time.monotonic() - STALE_LOCK - 1  # stuck since long ago
        win = FakeWindows("hello")
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(win.selection, "اثممخ")

    def test_snippet_is_pasted_and_clipboard_restored(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("", clipboard="keep me")
        with win.patch():
            engine._paste_snippet(1, "me@example.com")
        self.assertEqual(win.selection, "me@example.com")
        self.assertEqual(win.clipboard, "keep me")
        self.assertEqual(len(engine.history), 0)  # snippets never go to the history

    def test_double_tap_uses_the_chosen_conversion(self):
        engine, cfg, _ = make_engine()
        cfg["settings"]["double_tap_rule"] = 1
        win = FakeWindows("اثممخ")
        with win.patch(), mock.patch("keyboardflip.engine.threading.Thread") as thread:
            engine._on_double_tap()
        self.assertIs(thread.call_args.kwargs["args"][0], cfg["rules"][1])


class GateTests(unittest.TestCase):
    def test_one_action_at_a_time(self):
        gate = Gate()
        first = gate.enter()
        self.assertTrue(first)
        self.assertIsNone(gate.enter())
        gate.leave(first)
        self.assertTrue(gate.enter())

    def test_an_abandoned_action_cannot_release_the_next_one(self):
        gate = Gate()
        stuck = gate.enter()
        gate._since -= STALE_LOCK + 1
        fresh = gate.enter()
        self.assertTrue(fresh)
        self.assertFalse(gate.holds(stuck))  # it must not paste any more
        gate.leave(stuck)                    # its late leave() changes nothing
        self.assertTrue(gate.holds(fresh))
        self.assertIsNone(gate.enter())


class KeyboardSwitch(unittest.TestCase):
    def test_the_keyboard_follows_the_conversion(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("hello")
        with win.patch():
            engine._run(cfg["rules"][0])  # English -> Arabic
        self.assertEqual(win.switched, [AR])

    def test_it_can_be_turned_off(self):
        engine, cfg, _ = make_engine()
        cfg["settings"]["switch_layout"] = False
        win = FakeWindows("hello")
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(win.switched, [])

    def test_nothing_happens_without_that_keyboard_or_when_it_is_on_already(self):
        engine, cfg, _ = make_engine()
        win = FakeWindows("hello")
        win.layouts = [EN]
        with win.patch():
            engine._run(cfg["rules"][0])
        win = FakeWindows("hello")
        win.hkl = AR
        with win.patch():
            engine._run(cfg["rules"][0])
        self.assertEqual(win.switched, [])

    def test_both_ways_switches_to_the_language_it_converted_into(self):
        engine, cfg, _ = make_engine()
        rule = dict(cfg["rules"][0], bidirectional=True)
        win = FakeWindows("اثممخ")
        win.hkl = AR
        with win.patch():
            engine._run(rule)
        self.assertEqual(win.selection, "hello")
        self.assertEqual(win.switched, [EN])


class BothWays(unittest.TestCase):
    def convert(self, src, dst, text):
        engine, _, _ = make_engine()
        return engine.convert({"src": src, "dst": dst, "bidirectional": True}, text)[0]

    def test_different_alphabets_go_by_the_letters(self):
        self.assertEqual(self.convert("en", "ar", "hello"), "اثممخ")
        self.assertEqual(self.convert("en", "ar", "اثممخ"), "hello")

    def test_same_alphabet_goes_by_the_words(self):
        # English and French keyboards share most keys; the real words decide the direction.
        self.assertEqual(self.convert("en", "fr", ";qison"), "maison")  # French typed on English
        self.assertEqual(self.convert("en", "fr", ",ilk"), "milk")      # English typed on French
        self.assertEqual(self.convert("en", "de", "sch;n"), "schön")


class ClipboardConversion(unittest.TestCase):
    def test_the_clipboard_itself_is_converted(self):
        engine, cfg, toasts = make_engine()
        win = FakeWindows("", clipboard="hello")
        with win.patch():
            engine.convert_clipboard(cfg["rules"][0])
        self.assertEqual(win.clipboard, "اثممخ")
        self.assertTrue(toasts[-1][1])
        self.assertEqual(engine.history[0]["after"], "اثممخ")
        self.assertEqual(len(engine.undo_stack), 0)  # nothing was typed: Ctrl+Z can't undo it

    def test_an_empty_clipboard_is_reported(self):
        engine, cfg, toasts = make_engine()
        win = FakeWindows("", clipboard="")
        with win.patch():
            engine.convert_clipboard(cfg["rules"][0])
        self.assertEqual(toasts, [(engine_module.tr("clipboard_empty"), False)])


class AutoFixUndo(unittest.TestCase):
    def test_undo_puts_the_word_back_and_remembers_it(self):
        engine, cfg, toasts = make_engine()
        fix = Fix("hgfdj", "البيت", "en", "ar", ["hgfdj"])
        engine.undo_stack.append({"kind": "auto", "time": time.time(), "proc": ""})
        last = {"fix": fix, "hwnd": 1, "time": time.monotonic()}
        with FakeWindows("").patch(), \
                mock.patch.object(engine.typing, "take_undo", return_value=last), \
                mock.patch.object(engine.typing, "undo") as undo, \
                mock.patch.object(engine_module, "save_config") as save:
            engine._undo()
        undo.assert_called_once_with(last)
        save.assert_called_once()
        self.assertEqual(cfg["settings"]["auto_fix_ignore"], ["hgfdj"])
        self.assertTrue(toasts[-1][1])

    def test_nothing_to_undo_after_typing_on(self):
        engine, cfg, toasts = make_engine()
        engine.undo_stack.append({"kind": "auto", "time": time.time(), "proc": ""})
        with FakeWindows("").patch(), mock.patch.object(engine.typing, "take_undo", return_value=None):
            engine._undo()
        self.assertEqual(toasts, [(engine_module.tr("nothing_to_undo"), False)])


if __name__ == "__main__":
    unittest.main()
