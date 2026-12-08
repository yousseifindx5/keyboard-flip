"""The kbflip command line."""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyboardflip import cli  # noqa: E402


def run(*argv, stdin=None):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), mock.patch.object(sys, "stdin", io.StringIO(stdin or "")):
        code = cli.main(list(argv))
    return code, out.getvalue()


class CommandLine(unittest.TestCase):
    def test_convert_text_from_the_arguments(self):
        self.assertEqual(run("convert", "--from", "en", "--to", "ar", "hello", "world"), (0, "اثممخ صخقمي\n"))

    def test_convert_standard_input_keeps_its_lines(self):
        self.assertEqual(run("convert", "-f", "en", "-t", "ru", stdin="ghbdtn\nvbh\n"), (0, "привет\nмир\n"))

    def test_both_ways_finds_the_direction(self):
        self.assertEqual(run("convert", "-f", "en", "-t", "ar", "-b", "اثممخ")[1], "hello\n")
        self.assertEqual(run("convert", "-f", "en", "-t", "fr", "-b", ";qison")[1], "maison\n")

    def test_bad_input_gives_a_clear_message(self):
        with self.assertRaises(SystemExit) as e:
            run("convert", "-f", "en", "-t", "ar", "--to-layout", "ru", "x")
        self.assertIn("ar layouts", str(e.exception.code))
        with self.assertRaises(SystemExit):
            run("convert", "-f", "en", "-t", "en", "x")

    def test_layouts_and_help(self):
        code, out = run("layouts")
        self.assertEqual(code, 0)
        self.assertIn("ar-101 = Arabic (101)", out)
        self.assertIn("usage: kbflip", run()[1])


if __name__ == "__main__":
    unittest.main()
