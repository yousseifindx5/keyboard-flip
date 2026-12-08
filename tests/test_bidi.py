"""Right-to-left text for Tk (i18n.bidi). Plain text, so it runs on any OS.

Tk on Windows lays out every line left to right; these tests pin down how lines are wrapped and put
in right-to-left embeddings in the Arabic interface, and that other interfaces are left alone.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyboardflip import i18n  # noqa: E402
from keyboardflip.i18n import PDF, RLE, bidi  # noqa: E402


def measure(text):
    return 10 * len(text)  # every character 10 px wide


def embedded(*lines):
    return "\n".join(RLE + line + PDF for line in lines)


class Bidi(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.set_language, i18n.get_language())

    def test_left_to_right_interfaces_are_left_alone(self):
        for lang in ("en", "de", "ru"):
            i18n.set_language(lang)
            self.assertEqual(bidi("اضغط Ctrl + Z."), "اضغط Ctrl + Z.")
            self.assertEqual(bidi("aaaa bbbb cccc", measure, 100), "aaaa bbbb cccc")

    def test_arabic_lines_are_embedded_right_to_left(self):
        i18n.set_language("ar")
        self.assertEqual(bidi("اضغط Ctrl + Z."), embedded("اضغط Ctrl + Z."))
        self.assertEqual(bidi("0 اختصار شغّال"), embedded("0 اختصار شغّال"))  # a digit is not a letter
        self.assertEqual(bidi("سطر.\nسطر تاني."), embedded("سطر.", "سطر تاني."))
        self.assertEqual(bidi("…"), embedded("…"))  # no letter at all: the interface's direction
        self.assertEqual(bidi(""), "")

    def test_text_that_starts_in_a_latin_script_stays_left_to_right(self):
        i18n.set_language("ar")
        for text in ("hello world.", "code.exe", "Ctrl", "Привет, мир!"):
            self.assertEqual(bidi(text), text)
        # an invisible right-to-left mark makes a sentence that opens with a key name read right to left
        self.assertEqual(bidi("\u200fEnter للتطبيق"), embedded("\u200fEnter للتطبيق"))
        # each paragraph decides for itself
        self.assertEqual(bidi("me@example.com\nإيميلي"), "me@example.com\n" + embedded("إيميلي"))

    def test_wrapped_text_is_broken_here_so_every_line_is_embedded(self):
        i18n.set_language("ar")
        self.assertEqual(bidi("كلمة كلمة كلمة كلمة", measure, 100), embedded("كلمة كلمة", "كلمة كلمة"))
        self.assertEqual(bidi("كلمة كلمة", measure, 100), embedded("كلمة كلمة"))  # fits: one line
        # a word longer than the line gets a line of its own instead of being cut
        self.assertEqual(bidi("ااااااااااااااا ب", measure, 100), embedded("ااااااااااااااا", "ب"))
        # Latin text is wrapped too (Tk's own wrapping is off for the label) but not embedded
        self.assertEqual(bidi("aaaa bbbb cccc", measure, 100), "aaaa bbbb\ncccc")
        # no width: nothing is wrapped
        self.assertEqual(bidi("كلمة كلمة كلمة كلمة", measure, 0), embedded("كلمة كلمة كلمة كلمة"))


if __name__ == "__main__":
    unittest.main()
