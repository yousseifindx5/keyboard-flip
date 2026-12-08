"""Auto-fix while typing: the decisions, and the watcher fed with fake key presses."""
import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyboardflip import autofix, config, lexicon, winapi  # noqa: E402
from keyboardflip.engine import Engine  # noqa: E402
from keyboardflip.layouts import get_layout  # noqa: E402

EN, AR, RU = 0x04090409, 0x04010401, 0x04190419
KLIDS = {EN: "00000409", AR: "00000401", RU: "00000419"}
LAYOUT_OF = {"en": "en-US", "ar": "ar-101", "ru": "ru"}.get


def keys_for(text, layout_id):
    """The keys (slot, shift) that type `text` on a layout."""
    layout = get_layout(layout_id)
    out = []
    for ch in text:
        if ch in layout["normal"]:
            out.append((layout["normal"].index(ch), False))
        else:
            out.append((layout["shift"].index(ch), True))
    return out


def plan(words, src="en", targets=("ar", "ru"), ignore=()):
    keys = [keys_for(w, LAYOUT_OF(src)) for w in words]
    return autofix.plan(keys, src, list(targets), LAYOUT_OF, set(ignore))


class Decisions(unittest.TestCase):
    def test_words_typed_in_the_wrong_layout_are_fixed(self):
        cases = {("en", "hgfdj"): "البيت", ("en", "ghbdtn"): "привет", ("en", "vfvf"): "мама",
                 ("ar", "اثممخ"): "hello", ("ar", "صخقمي"): "world", ("ru", "руддщ"): "hello"}
        for (src, typed), expected in cases.items():
            targets = [c for c in ("en", "ar", "ru") if c != src]
            fix = plan([typed], src, targets)
            self.assertIsNotNone(fix, typed)
            self.assertEqual(fix.after, expected)

    def test_real_words_and_everyday_typing_are_left_alone(self):
        for word in ("hello", "iphone", "lol", "ofc", "cuda", "kk", "sdfsdf", "xD", "Mohamed", "github", "ana",
                     "idk", "btw", "omg", "brb", "pls", "thx", "tbh", "imo", "asap", "wtf", "lmao", "nvm"):
            self.assertIsNone(plan([word]), word)
        self.assertIsNone(plan(["مرحبا"], "ar", ["en", "ru"]))
        self.assertIsNone(plan(["привет"], "ru", ["en", "ar"]))

    def test_franco_arabic_is_not_turned_into_arabic_letters(self):
        for words in (["ana", "msh", "fahem"], ["yalla", "bina"], ["enta", "feen"]):
            self.assertIsNone(plan(words), words)

    def test_short_words_before_a_fixed_one_are_fixed_with_it(self):
        fix = plan(["b", "hgfdj"])
        self.assertEqual((fix.before, fix.after), ("b hgfdj", "لا البيت"))
        self.assertEqual(fix.typed, ["b", "hgfdj"])

    def test_words_with_digits_or_too_short_are_skipped(self):
        self.assertIsNone(plan(["hgf2dj"]))
        self.assertIsNone(plan(["j"]))

    def test_two_letter_words_wait_for_the_next_word(self):
        for word in ("uk", "dj", "yt", "gj", "lk", "td"):  # UK, DJ, YT, gj... are English
            self.assertIsNone(plan([word]), word)
        self.assertEqual(plan(["uk", "hgfdj"]).after, "عن البيت")
        self.assertEqual(plan(["lk", "td", "hgfdj"]).after, "من في البيت")

    def test_undone_words_are_not_fixed_again(self):
        self.assertIsNone(plan(["hgfdj"], ignore={"hgfdj"}))

    def test_statistics_alone_need_a_clear_case(self):
        en, ar = lexicon.model("en"), lexicon.model("ar")
        self.assertFalse(autofix.judge("qwe", "ضصث", en, ar))      # too short to judge from letters only
        self.assertTrue(autofix.judge("fkhgdm", "بنالية", en, ar))  # gibberish in English, Arabic-looking


class FakeTyping:
    """Feeds keys to the watcher the way the Windows hook does, with a fake Windows around it."""

    def __init__(self, hkl=EN, process="notepad.exe"):
        self.hkl, self.process = hkl, process
        self.typed, self.switched = [], []
        self.held = set()
        self.password = False

    def type_text(self, text, backspaces=0, then_space=False):
        self.typed.append((text, backspaces, then_space))
        return True

    def switch_layout(self, hwnd, hkl):
        self.switched.append(hkl)
        self.hkl = hkl
        return True

    def patch(self):
        return mock.patch.multiple(
            winapi, foreground_window=lambda: 7, window_layout=lambda hwnd=None: self.hkl,
            installed_layouts=lambda: [EN, AR, RU], hkl_klid=KLIDS.get,
            key_down=lambda vk: vk in self.held, caps_lock_on=lambda: False,
            process_name=lambda hwnd: self.process, foreground_is_ours=lambda: False,
            focus_is_password=lambda: self.password, type_text=self.type_text,
            switch_layout=self.switch_layout, release_modifiers=lambda: None, caret_position=lambda: None)

    def type(self, watcher, text, layout_id="en-US"):
        layout = get_layout(layout_id)
        for ch in text:
            if ch == " ":
                scan, shift = autofix.SPACE_SCAN, False
            elif ch == "\b":
                scan, shift = autofix.BACKSPACE_SCAN, False
            else:
                shift = ch not in layout["normal"]
                scan = winapi.SCANCODES[layout["shift" if shift else "normal"].index(ch)]
            if shift:
                self.held.add(winapi.VK_SHIFT)
            watcher.on_key(0x41, scan, 0, True, 0)
            watcher.on_key(0x41, scan, 0, False, 0)
            self.held.discard(winapi.VK_SHIFT)


def make_watcher(**settings):
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["settings"]["auto_fix"] = True
    cfg["settings"].update(settings)
    toasts = []
    engine = Engine(cfg, lambda text, ok=True, where=None: toasts.append((text, ok)))
    return engine.typing, engine, toasts


class Watching(unittest.TestCase):
    def test_a_word_in_the_wrong_layout_is_retyped_and_the_keyboard_switched(self):
        watcher, engine, toasts = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgfdj ")
        self.assertEqual(fake.typed, [("البيت", 6, True)])  # 5 letters + the space
        self.assertEqual(fake.switched, [AR])
        self.assertTrue(toasts[-1][1])
        self.assertEqual(engine.history[0]["after"], "البيت")
        self.assertEqual(engine.undo_stack[-1]["kind"], "auto")

    def test_real_words_are_left_alone(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hello world ")
        self.assertEqual(fake.typed, [])

    def test_it_is_off_unless_switched_on(self):
        watcher, _, _ = make_watcher(auto_fix=False)
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgfdj ")
        self.assertEqual(fake.typed, [])

    def test_backspace_is_followed(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgfx\bdj ")
        self.assertEqual(fake.typed, [("البيت", 6, True)])

    def test_a_click_forgets_the_word(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgf")
            watcher.on_click()  # the cursor may be somewhere else now
            fake.type(watcher, "dj ")
        self.assertEqual(fake.typed, [])

    def test_other_programs_typing_resets_but_our_own_keys_do_not(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgf")
            watcher.on_key(0x41, 0x1E, winapi.LLKHF_INJECTED, True, winapi.KF_TAG)  # ours: ignored
            fake.type(watcher, "dj ")
            self.assertEqual(len(fake.typed), 1)
            fake.type(watcher, "hgf")
            watcher.on_key(0x41, 0x1E, winapi.LLKHF_INJECTED, True, 0)  # someone else's
            fake.type(watcher, "dj ")
        self.assertEqual(len(fake.typed), 1)

    def test_shortcuts_reset(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgf")
            fake.held.add(winapi.VK_CONTROL)
            watcher.on_key(0x56, 0x2F, 0, True, 0)  # Ctrl+V
            fake.held.clear()
            fake.type(watcher, "dj ")
        self.assertEqual(fake.typed, [])

    def test_code_editors_passwords_and_excluded_programs_are_skipped(self):
        for process, password, excluded in (("code.exe", False, []), ("notepad.exe", True, []),
                                            ("notepad.exe", False, ["notepad.exe"]), ("", False, [])):
            watcher, _, _ = make_watcher(excluded_apps=excluded)
            fake = FakeTyping(process=process)
            fake.password = password
            with fake.patch():
                fake.type(watcher, "hgfdj ")
            self.assertEqual(fake.typed, [], (process, password, excluded))

    def test_caps_lock_turns_it_off(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            watcher.on_key(autofix.CAPS_VK, 0x3A, 0, True, 0)
            watcher.on_key(autofix.CAPS_VK, 0x3A, 0, False, 0)
            fake.type(watcher, "hgfdj ")
        self.assertEqual(fake.typed, [])

    def test_undo_puts_back_what_was_typed(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgfdj ")
            last = watcher.take_undo()
            watcher.undo(last)
        self.assertEqual(fake.typed[-1], ("hgfdj", 6, True))
        self.assertEqual(fake.switched, [AR, EN])

    def test_typing_on_after_a_fix_means_it_was_right(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgfdj ")
            fake.type(watcher, "ك", "ar-101")
            self.assertIsNone(watcher.take_undo())

    def test_the_undo_shortcut_itself_keeps_the_fix(self):
        watcher, _, _ = make_watcher()
        fake = FakeTyping()
        with fake.patch():
            watcher.undo_key = winapi.parse_hotkey("ctrl+alt+Z")
            fake.type(watcher, "hgfdj ")
            fake.held.update({winapi.VK_CONTROL, winapi.VK_MENU})
            watcher.on_key(0x5A, 0x2C, 0, True, 0)
            fake.held.clear()
            self.assertIsNotNone(watcher.take_undo())

    def test_languages_that_are_switched_off_are_not_used(self):
        watcher, engine, _ = make_watcher()
        engine.cfg["languages"] = ["en", "de"]  # Arabic and Russian keyboards are there, but off here
        fake = FakeTyping()
        with fake.patch():
            fake.type(watcher, "hgfdj ")
        self.assertEqual(fake.typed, [])


if __name__ == "__main__":
    unittest.main()
