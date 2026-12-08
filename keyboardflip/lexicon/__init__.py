"""Tiny offline language models: is this a real word, and how word-like does a string look?

Each supported language has a list of common words in lexicon/<code>.py. From it we build
  * the set of known words, and
  * letter-pair (bigram) statistics, which score words that are not in the list.

Text typed with the wrong keyboard layout ("ghbdtn", "اثممخ") is full of letter pairs that
are rare in the language it landed in, and that is what makes it detectable. Pure Python,
no data leaves the computer.

To support a new language: add lexicon/<code>.py with a WORDS string (a few hundred common
words, including chat words) and add the code to CODES.
"""
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from importlib import import_module

CODES = ("en", "ar", "ru", "de", "fr", "es")
SMOOTHING = 0.1
UNKNOWN = math.log(1e-4)  # a character the language never uses

# ؤ and ئ are kept: they are distinct letters that never start a word, a strong clue.
_AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})
_AR_MARKS = re.compile("[ً-ٰٟـ]")  # harakat, superscript alef, tatweel

# Arabic attaches small words to the next one ("والكتاب" = "و" + "ال" + "كتاب").
AR_PREFIXES = ("وبال", "وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك", "س")
AR_PREFIXES_STRICT = ("وبال", "وال", "بال", "فال", "لل", "ال", "و")
AR_SUFFIXES = ("هما", "كما", "ها", "هم", "هن", "كم", "كن", "نا", "ني", "ات", "ون", "ين", "ان", "وا", "تم",
               "تي", "ه", "ك", "ي", "ت")
# Endings stripped to compare word stems (only used to decide that a word is *real*, never to fix one).
_ENDINGS = {
    "en": ("'s", "ies", "ied", "ing", "ers", "est", "es", "ed", "ly", "er", "s", "d"),
    "ru": ("ами", "ями", "ого", "его", "ому", "ему", "ыми", "ими", "ешь", "ишь", "ах", "ях", "ов", "ев", "ей",
           "ой", "ом", "ем", "ам", "ям", "ую", "юю", "ая", "яя", "ое", "ее", "ые", "ие", "ый", "ий", "ет", "ют",
           "ут", "ит", "ат", "ят", "ла", "ло", "ли", "а", "я", "у", "ю", "е", "и", "ы", "о", "ь", "л"),
    "de": ("ten", "en", "er", "es", "em", "st", "te", "e", "n", "s", "t"),
    "fr": ("ées", "ent", "ons", "ait", "ais", "és", "ée", "es", "ez", "er", "s", "e", "é"),
    "es": ("iendo", "ando", "ado", "ada", "os", "as", "es", "ar", "er", "ir", "s", "a", "o", "e"),
}


def normalize(code, word):
    w = word.lower().replace("’", "'")
    if code == "ar":
        w = _AR_MARKS.sub("", w).translate(_AR_FOLD)
    elif code == "ru":
        w = w.replace("ё", "е")
    return w


def is_letter(ch):
    return unicodedata.category(ch)[0] in "LM"


def core(text):
    """The word without the punctuation around it: '"hello,"' -> 'hello'."""
    i, j = 0, len(text)
    while i < j and not is_letter(text[i]):
        i += 1
    while j > i and not is_letter(text[j - 1]):
        j -= 1
    return text[i:j]


def _stem(code, word):
    for ending in _ENDINGS.get(code, ()):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            return word[:-len(ending)]
    return word


class Model:
    def __init__(self, code, text):
        self.code = code
        self.words = frozenset(normalize(code, w) for w in text.split())
        self.stems = frozenset(_stem(code, w) for w in self.words)
        pairs, totals, chars = Counter(), Counter(), set()
        for w in self.words:
            chars.update(w)
            s = "^" + w + "$"
            for a, b in zip(s, s[1:], strict=False):
                pairs[a + b] += 1
                totals[a] += 1
        self.chars = frozenset(chars)
        size = len(self.chars) + 1
        self._logp = {k: math.log((n + SMOOTHING) / (totals[k[0]] + SMOOTHING * size)) for k, n in pairs.items()}
        self._unseen = {a: math.log(SMOOTHING / (n + SMOOTHING * size)) for a, n in totals.items()}

    def letters_ok(self, word):
        """Every character of `word` is a letter this language uses."""
        w = normalize(self.code, word)
        return bool(w) and all(c in self.chars for c in w)

    def score(self, word):
        """Average log-probability per letter pair: around -2 for real words, -4 and below for gibberish."""
        w = normalize(self.code, word)
        if not w:
            return UNKNOWN
        s = "^" + w + "$"
        total = 0.0
        for a, b in zip(s, s[1:], strict=False):
            p = self._logp.get(a + b)
            if p is None:
                p = self._unseen.get(a, UNKNOWN) if (b == "$" or b in self.chars) else UNKNOWN
            total += p
        return total / (len(s) - 1)

    def is_word(self, word, loose=True):
        """Is it a known word? loose=True also accepts inflected forms (used to protect real words);
        loose=False only accepts the listed words (used before changing what you typed)."""
        w = normalize(self.code, word)
        if not w:
            return False
        if w in self.words:
            return True
        if self.code == "ar":
            return self._arabic(w, loose)
        return loose and _stem(self.code, w) in self.stems

    def _arabic(self, w, loose):
        candidates = {w}
        for prefix in AR_PREFIXES if loose else AR_PREFIXES_STRICT:
            if w.startswith(prefix) and len(w) - len(prefix) >= 2:
                candidates.add(w[len(prefix):])
        if candidates & self.words:
            return True
        if not loose:
            return False
        for c in candidates:
            for suffix in AR_SUFFIXES:
                if c.endswith(suffix) and len(c) - len(suffix) >= 2 and c[:-len(suffix)] in self.words:
                    return True
        return False


@lru_cache(maxsize=None)
def model(code):
    """The model for a language code, or None if there is no word list for it."""
    if code not in CODES:
        return None
    return Model(code, import_module("%s.%s" % (__name__, code)).WORDS)


def plausibility(code, text):
    """How much `text` looks like the language (higher = more). None if it can't be judged."""
    m = model(code)
    if m is None:
        return None
    words = [w for w in (core(piece) for piece in text.split()) if w]
    if not words:
        return None
    return sum(0.0 if m.is_word(w) else m.score(w) for w in words) / len(words)
