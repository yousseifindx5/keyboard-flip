"""Interface strings. The texts live in keyboardflip/locales/<code>.py (one file per language)."""
import unicodedata

from .locales import ar, de, en, es, fr, ru

# code -> (name shown in the language list, module). To add a language, add one line here.
_LOCALES = {
    "en": ("English", en),
    "ar": ("العربية", ar),
    "de": ("Deutsch", de),
    "fr": ("Français", fr),
    "es": ("Español", es),
    "ru": ("Русский", ru),
}
UI_LANGUAGES = {code: name for code, (name, _) in _LOCALES.items()}

_RTL = {"ar"}  # interface languages written right to left
_lang = "en"


def set_language(code):
    global _lang
    _lang = code if code in _LOCALES else "en"


def get_language():
    return _lang


def tr(key):
    """The text for `key` in the current language (English if it is missing there)."""
    return _LOCALES[_lang][1].STRINGS.get(key) or en.STRINGS.get(key, key)


def lang_name(code):
    """Name of a keyboard language (e.g. "ar") written in the current interface language."""
    return _LOCALES[_lang][1].LANG_NAMES.get(code) or en.LANG_NAMES.get(code, code)


def is_rtl():
    """True when the interface language is written right to left (the whole window is mirrored)."""
    return _lang in _RTL


# ---------------------------------------------------------------------------
# Right-to-left text for Tk
# ---------------------------------------------------------------------------
RLE, PDF = "\u202b", "\u202c"  # Unicode "right-to-left embedding" and the mark that ends it


def starts_ltr(text):
    """True when the first letter that has a direction is written left to right (Latin, Cyrillic...)."""
    for ch in text:
        kind = unicodedata.bidirectional(ch)
        if kind in ("R", "AL"):
            return False
        if kind == "L":
            return True
    return False


def _wrap(text, measure, width):
    """Break `text` at spaces into lines at most `width` pixels wide, the way Tk wraps a label."""
    lines, line = [], ""
    for word in text.split(" "):
        longer = line + " " + word if line else word
        if line and measure(longer) > width:
            lines.append(line)
            line = word
        else:
            line = longer
    return lines + [line]


def bidi(text, measure=None, width=0):
    """`text` the way Tk needs it to show it right to left. Unchanged unless the interface is RTL.

    Tk on Windows lays out every line left to right, so an Arabic sentence with a Latin word or a
    number in it comes out in the wrong order, and its full stop ends up on the right. Each line of a
    paragraph that starts with a right-to-left letter (or has no letter at all) is therefore put in a
    right-to-left embedding. An embedding ends with the line Tk draws, so a text that wraps at `width`
    pixels (measured with `measure`) is broken into lines here, and Tk's own wrapping must be off.
    Paragraphs that start with a Latin letter, like a program name or an English snippet, stay as
    they are.
    """
    if not is_rtl() or not text:
        return text
    out = []
    for paragraph in str(text).split("\n"):
        lines = _wrap(paragraph, measure, width) if measure and width > 0 else [paragraph]
        if not starts_ltr(paragraph):
            lines = [RLE + line + PDF if line else line for line in lines]
        out.extend(lines)
    return "\n".join(out)
