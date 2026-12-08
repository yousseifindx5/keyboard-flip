"""Builds the main window (hidden) in every interface language and opens every page.

Needs Windows and the app's packages (pip install -r requirements.txt); skipped otherwise.
"""
import copy
import os
import queue
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyboardflip import config, i18n  # noqa: E402

try:
    import customtkinter  # noqa: F401
    import pystray  # noqa: F401
    HAVE_UI = sys.platform == "win32"
except Exception:
    HAVE_UI = False

PAGES = ("rules", "keyboards", "snippets", "history", "settings", "about")


def setup(lang):
    from keyboardflip.engine import Engine

    i18n.set_language(lang)
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["settings"].update(ui_language=lang, onboarded=True, auto_fix=True, auto_fix_ignore=["hgfdj"])
    cfg["snippets"] = [{"title": "Email", "text": "me@example.com"}]
    engine = Engine(cfg, lambda *args, **kwargs: None)
    engine.history.appendleft({"time": 0, "message": "en → ar", "before": "hello", "after": "اثممخ"})
    return cfg, engine


def labels(widget):
    from keyboardflip.widgets import Label

    for child in widget.winfo_children():
        if isinstance(child, Label):
            yield child
        yield from labels(child)


@unittest.skipUnless(HAVE_UI, "needs Windows and the app's packages (requirements.txt)")
class Window(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_arabic_text_is_laid_out_right_to_left(self):
        from keyboardflip.i18n import PDF, RLE
        from keyboardflip.ui import MainWindow

        for lang in ("ar", "en"):
            cfg, engine = setup(lang)
            with mock.patch("keyboardflip.ui.window.save_config", return_value=True):
                window = MainWindow(cfg, engine, queue.Queue(), lambda: None, lambda: None, start_hidden=True)
                try:
                    checked = wrapped = 0
                    for page in PAGES:
                        window.open_page(page)
                        window.update()
                        for label in labels(window):
                            text, shown = label.cget("text"), label._label.cget("text")
                            if not text:
                                continue
                            checked += 1
                            if lang == "en":
                                if not str(label._label.cget("textvariable")):  # Tk shows the variable
                                    self.assertEqual(shown, text)
                                continue
                            # Tk must not wrap (a wrapped line would lose its embedding) ...
                            self.assertEqual(int(label._label.cget("wraplength")), 0, text)
                            # ... and the text is all there, every Arabic line in its own embedding
                            self.assertEqual(" ".join(shown.replace(RLE, "").replace(PDF, "").split()),
                                             " ".join(text.split()), text)
                            for line in shown.split("\n"):
                                if line and not i18n.starts_ltr(line):
                                    self.assertTrue(line.startswith(RLE) and line.endswith(PDF), line)
                            wrapped += label.cget("wraplength") > 0 and "\n" in shown
                    self.assertGreater(checked, 60)
                    if lang == "ar":
                        self.assertGreater(wrapped, 0)  # long descriptions were wrapped into several lines
                        # the sidebar status follows its variable
                        window.status_text.set("3 اختصار شغّال")
                        status = [lab for lab in labels(window) if lab._bidi_var is window.status_text]
                        self.assertEqual(len(status), 1)
                        self.assertEqual(status[0]._label.cget("text"), RLE + "3 اختصار شغّال" + PDF)
                finally:
                    window.destroy()
            window.status_text.set("after the window is gone")  # no error from a stale trace

    def test_wrapped_text_fits_beside_the_buttons(self):
        """On screen, a description wraps at the room its row really has (never under the buttons), and
        the fitting settles at once instead of narrowing the text a little more on every round."""
        from keyboardflip.ui import MainWindow
        from keyboardflip.widgets import Label

        real_configure = Label.configure
        for lang in ("ar", "en"):
            cfg, engine = setup(lang)
            changes = []

            def counting(label, require_redraw=False, changes=changes, **kwargs):
                if "wraplength" in kwargs:
                    changes.append(kwargs["wraplength"])
                return real_configure(label, require_redraw=require_redraw, **kwargs)

            with mock.patch("keyboardflip.ui.window.save_config", return_value=True), \
                    mock.patch.object(Label, "configure", counting):
                window = MainWindow(cfg, engine, queue.Queue(), lambda: None, lambda: None)  # shown
                try:
                    window.update()
                    window.open_page("settings")
                    window.update()
                    seen = set()
                    for y in (0.0, 0.5, 1.0):
                        window.settings_scroll._parent_canvas.yview_moveto(y)
                        window.update()
                        for label in labels(window):
                            if label.cget("wraplength") and label.winfo_viewable():
                                seen.add(label)
                                self.assertLessEqual(label.winfo_reqwidth(), label.master.winfo_width(),
                                                     label.cget("text"))
                    self.assertGreater(len(seen), 10)
                    self.assertLess(len(changes), 30, lang)
                finally:
                    window.destroy()

    def test_every_page_builds_in_every_language(self):
        from keyboardflip.ui import MainWindow

        for lang in i18n.UI_LANGUAGES:
            cfg, engine = setup(lang)
            with mock.patch("keyboardflip.ui.window.log_error") as logged, \
                    mock.patch("keyboardflip.ui.window.save_config", return_value=True):
                window = MainWindow(cfg, engine, queue.Queue(), lambda: None, lambda: None, start_hidden=True)
                try:
                    for page in PAGES:
                        window.open_page(page)
                        window.update()
                    window.edit_snippet(0)       # the snippet form
                    window.update()
                    window.flash("…")
                    window.save()
                finally:
                    window.destroy()
            self.assertEqual(logged.call_args_list, [], lang)  # nothing went wrong while building


if __name__ == "__main__":
    unittest.main()
