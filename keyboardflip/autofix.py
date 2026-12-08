"""Auto-fix while typing (optional, off by default).

When the word you just finished with Space is gibberish in the keyboard language you are
typing with, but a real word in another keyboard language installed in Windows, it is
retyped in that language and the keyboard is switched for you:

    English keyboard on, you type  "lk hgfdj "  ->  "من البيت "  and the keyboard is now Arabic.

Privacy: only the keys of the word being typed (and the two words before it) are kept, in
memory, and only while auto-fix is on. Nothing is written to disk or sent anywhere.

The decision logic (render / judge / plan) is pure Python and tested on any OS; Watcher
connects it to the keyboard hook in winapi.py.
"""
import threading
import time
from dataclasses import dataclass, field

from . import lexicon, winapi
from .layouts import KLID_LAYOUTS, LANGUAGES, get_layout

MIN_KEYS = 2             # a word needs at least this many keys to be fixed on its own...
MIN_LETTERS = 3          # ...and this many letters: "uk" or "dj" are English, not Arabic or Russian
MAX_WORD = 40            # longer "words" (pasted keys, held keys) are never fixed
STAT_MIN_LETTERS = 4     # words not in the word list are only fixed from this length on...
STAT_TYPED_MAX = -4.3    # ...when what was typed looks this unlikely in its language,
STAT_ALT_MIN = -3.2      # ...the other reading looks this likely,
STAT_MARGIN = 1.8        # ...and is clearly better. Tuned for zero false fixes on the test sets.
RETRO_WORDS = 2          # short words right before a fixed one are fixed with it
UNDO_SECONDS = 30
INSTALLED_REFRESH = 10.0  # seconds between re-reading the keyboards installed in Windows
SPACE_SCAN, BACKSPACE_SCAN, CAPS_VK = 0x39, 0x0E, 0x14
SCAN_SLOTS = {sc: i for i, sc in enumerate(winapi.SCANCODES)}
MODIFIER_VKS = frozenset((0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C))
DEAD_KEY_CHARS = frozenset("^´`¨~˜")  # accent keys of some layouts combine with the next key
# Code editors and terminals: names there look like gibberish on purpose.
SKIP_APPS = frozenset({
    "code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "zed.exe", "devenv.exe", "idea64.exe",
    "pycharm64.exe", "webstorm64.exe", "clion64.exe", "rider64.exe", "goland64.exe", "phpstorm64.exe",
    "rubymine64.exe", "datagrip64.exe", "studio64.exe", "sublime_text.exe", "notepad++.exe", "atom.exe",
    "eclipse.exe", "netbeans64.exe", "vim.exe", "gvim.exe", "nvim-qt.exe", "emacs.exe", "spyder.exe",
    "windowsterminal.exe", "wt.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe", "mintty.exe",
    "putty.exe", "kitty.exe", "alacritty.exe", "wezterm-gui.exe", "keepass.exe", "keepassxc.exe",
    "1password.exe", "bitwarden.exe",
})


@dataclass
class Fix:
    before: str          # what is on screen now (without the space just typed)
    after: str           # what it becomes
    src: str             # language it was typed in
    dst: str             # language it is fixed to
    typed: list = field(default_factory=list)  # the typed words, remembered if the fix is undone


def render(keys, layout):
    """[(slot, shift), ...] -> the text those keys type on `layout`, None if a key types nothing."""
    out = []
    for slot, shift in keys:
        ch = layout["shift" if shift else "normal"][slot]
        if not ch:
            return None
        out.append(ch)
    return "".join(out)


def judge(typed, alt, src_model, dst_model, ignore=(), retro=False):
    """Should the word `typed` (in the source language) become `alt` (the same keys in the target)?"""
    ct, ca = lexicon.core(typed), lexicon.core(alt)
    if not ca or any(ch.isdigit() for ch in typed) or any(ch in DEAD_KEY_CHARS for ch in typed):
        return False
    if not dst_model.letters_ok(ca):
        return False
    if ct:
        if src_model.is_word(ct) or lexicon.normalize(src_model.code, ct) in ignore:
            return False
    if dst_model.is_word(ca, loose=False):
        # Short words are only fixed with the longer one after them ("lk hgfdj" -> "من البيت"):
        # on their own they too often are abbreviations of the language they were typed in.
        return len(ca) >= (1 if retro else MIN_LETTERS)
    if retro or len(ca) < STAT_MIN_LETTERS:
        return False
    s_typed = src_model.score(ct) if ct else lexicon.UNKNOWN
    s_alt = dst_model.score(ca)
    return s_typed < STAT_TYPED_MAX and s_alt > STAT_ALT_MIN and s_alt - s_typed > STAT_MARGIN


def plan(words, src, targets, layout_of, ignore=()):
    """words: key lists of the words typed since the last pause, the one just finished last.
    targets: languages it may have been meant in. Returns a Fix, or None to leave it alone."""
    src_model = lexicon.model(src)
    last = words[-1]
    if src_model is None or not MIN_KEYS <= len(last) <= MAX_WORD:
        return None
    src_layout = get_layout(layout_of(src))
    typed = render(last, src_layout)
    if typed is None:
        return None
    best = None
    for dst in targets:
        dst_model = lexicon.model(dst)
        if dst_model is None or dst == src:
            continue
        dst_layout = get_layout(layout_of(dst))
        alt = render(last, dst_layout)
        if alt is None or not judge(typed, alt, src_model, dst_model, ignore):
            continue
        ca = lexicon.core(alt)
        rank = (dst_model.is_word(ca, loose=False), dst_model.score(ca))
        if best is None or rank > best[0]:
            best = (rank, dst, dst_model, dst_layout, alt)
    if best is None:
        return None
    _, dst, dst_model, dst_layout, alt = best
    befores, afters = [typed], [alt]
    for keys in reversed(words[:-1][-RETRO_WORDS:]):  # "b hgfdj" -> "لا البيت": fix the short word too
        t, a = render(keys, src_layout), render(keys, dst_layout)
        if t is None or a is None or not judge(t, a, src_model, dst_model, ignore, retro=True):
            break
        befores.insert(0, t)
        afters.insert(0, a)
    typed_words = [lexicon.normalize(src, lexicon.core(t)) for t in befores if lexicon.core(t)]
    return Fix(" ".join(befores), " ".join(afters), src, dst, typed_words)


class Watcher:
    """Follows what you type (through winapi.InputHook) and fixes words typed in the wrong layout."""

    def __init__(self, engine):
        self.engine = engine
        self.hook = winapi.InputHook(self.on_key, self.on_click)
        self.lock = threading.RLock()
        self.keys, self.run = [], []
        self.hwnd, self.hkl = None, None
        self.last_fix = None
        self.undo_key = None
        self.caps, self.caps_down = False, False
        self._installed, self._installed_at = {}, 0.0
        self._apps = {}

    # ------------------------------------------------------------- start / stop
    def start(self, undo_hotkey=""):
        parsed = winapi.parse_hotkey(undo_hotkey) if undo_hotkey else None
        self.undo_key = parsed
        self.caps = winapi.caps_lock_on()
        self.reset(drop_fix=True)
        if self.hook.running:
            return True
        started = self.hook.start()
        if started:
            threading.Thread(target=self._warm_up, daemon=True).start()
        return started

    def stop(self):
        self.hook.stop()
        self.reset(drop_fix=True)

    @property
    def running(self):
        return self.hook.running

    def ensure_alive(self):
        """Start the hook again if Windows dropped it (it does that to slow hooks without telling)."""
        if self.hook.stalled():
            self.hook.start()

    def _warm_up(self):
        """Load the layout tables now, not in the middle of your typing."""
        try:
            for code, (_, layout_id) in self.installed().items():
                if lexicon.model(code):
                    get_layout(layout_id)
        except Exception:
            pass

    def reset(self, drop_fix=False):
        with self.lock:
            self.keys, self.run = [], []
            if drop_fix:
                self.last_fix = None

    # ------------------------------------------------------------------ input
    def on_click(self):
        self.reset(drop_fix=True)  # the cursor may have moved

    def on_key(self, vk, scan, flags, down, extra):
        with self.lock:
            if flags & winapi.LLKHF_INJECTED:
                if extra != winapi.KF_TAG:  # another program typed something
                    self.keys, self.run, self.last_fix = [], [], None
                return
            if vk == CAPS_VK:
                if down and not self.caps_down:
                    self.caps = not self.caps
                self.caps_down = down
                self.keys, self.run = [], []
                return
            if not down or vk in MODIFIER_VKS:
                return
            mods = ((winapi.MOD_CONTROL if winapi.key_down(winapi.VK_CONTROL) else 0)
                    | (winapi.MOD_ALT if winapi.key_down(winapi.VK_MENU) else 0)
                    | (winapi.MOD_WIN if winapi.key_down(winapi.VK_LWIN) or winapi.key_down(winapi.VK_RWIN) else 0))
            if mods:  # a shortcut (or an AltGr character): the text may change in ways we can't follow
                shift = winapi.MOD_SHIFT if winapi.key_down(winapi.VK_SHIFT) else 0
                if self.undo_key == (mods | shift, vk):
                    self.keys, self.run = [], []  # our own undo shortcut: keep the fix it undoes
                else:
                    self.keys, self.run, self.last_fix = [], [], None
                return
            hwnd = winapi.foreground_window()
            if hwnd != self.hwnd:
                self.hwnd, self.keys, self.run, self.last_fix = hwnd, [], [], None
            extended = flags & winapi.LLKHF_EXTENDED
            if scan == SPACE_SCAN and not extended:
                self._word_end(hwnd)
                return
            self.last_fix = None
            if scan == BACKSPACE_SCAN and not extended:
                if self.keys:
                    self.keys.pop()
                else:
                    self.run = []
                return
            slot = None if extended else SCAN_SLOTS.get(scan)
            if slot is None or self.caps:
                self.keys, self.run = [], []
                return
            hkl = winapi.window_layout(hwnd)
            if hkl != self.hkl:
                self.hkl, self.keys, self.run = hkl, [], []
            if len(self.keys) <= MAX_WORD:
                self.keys.append((slot, winapi.key_down(winapi.VK_SHIFT)))

    # ------------------------------------------------------------- the fixing
    def installed(self):
        """{language: (layout handle, our layout id)} for the keyboards installed in Windows."""
        now = time.monotonic()
        if now - self._installed_at > INSTALLED_REFRESH:
            found = {}
            layouts = self.engine.cfg["layouts"]
            for hkl in winapi.installed_layouts():
                code = winapi.hkl_language(hkl)
                if not code or code in found:
                    continue
                layout_id = KLID_LAYOUTS.get(winapi.hkl_klid(hkl) or "")
                if layout_id not in LANGUAGES[code]["layouts"]:
                    layout_id = layouts.get(code) or LANGUAGES[code]["layouts"][0]
                found[code] = (hkl, layout_id)
            self._installed, self._installed_at = found, now
        return self._installed

    def _app_ok(self, hwnd):
        name = self._apps.get(hwnd)
        if name is None:
            name = winapi.process_name(hwnd)
            if len(self._apps) > 64:
                self._apps.clear()
            self._apps[hwnd] = name
        settings = self.engine.cfg["settings"]
        excluded = {x.strip().lower() for x in settings.get("excluded_apps", [])}
        # '' = Windows hides the name: a program running as Administrator, which our keys can't reach.
        return bool(name) and name not in excluded and name not in SKIP_APPS and not winapi.foreground_is_ours()

    def _word_end(self, hwnd):
        keys, self.keys = self.keys, []
        self.last_fix = None
        if not keys:
            self.run = []  # two spaces in a row: start over
            return
        fix = None
        try:
            settings = self.engine.cfg["settings"]
            if settings.get("enabled", True) and settings.get("auto_fix") and self._app_ok(hwnd) \
                    and not winapi.focus_is_password():
                installed = self.installed()
                src = winapi.hkl_language(self.hkl)
                enabled = set(self.engine.cfg["languages"])
                if src in installed and src in enabled:
                    script = LANGUAGES[src]["script"]
                    targets = [c for c in installed if c in enabled and c != src
                               and LANGUAGES[c]["script"] != script]
                    if targets:
                        ignore = set(settings.get("auto_fix_ignore", []))
                        fix = plan(self.run + [keys], src, targets,
                                   lambda code: installed[code][1], ignore)
        except Exception:
            fix = None
        if not fix:
            self.run = (self.run + [keys])[-RETRO_WORDS:]
            return
        self.run = []
        # The space you just typed reaches the program right after this; the keys below follow it.
        if winapi.type_text(fix.after, backspaces=len(fix.before) + 1, then_space=True):
            winapi.switch_layout(hwnd, self.installed()[fix.dst][0])
            self.last_fix = {"fix": fix, "hwnd": hwnd, "time": time.monotonic()}
            try:
                self.engine.on_auto_fix(fix)
            except Exception:
                pass

    # ------------------------------------------------------------------- undo
    def take_undo(self):
        """The last fix, if it can still be undone (nothing typed or clicked since)."""
        with self.lock:
            last, self.last_fix = self.last_fix, None
        if not last or time.monotonic() - last["time"] > UNDO_SECONDS:
            return None
        if winapi.foreground_window() != last["hwnd"]:
            return None
        return last

    def undo(self, last):
        fix = last["fix"]
        winapi.release_modifiers()
        winapi.type_text(fix.before, backspaces=len(fix.after) + 1, then_space=True)
        installed = self.installed()
        if fix.src in installed:
            winapi.switch_layout(last["hwnd"], installed[fix.src][0])
        self.reset()
