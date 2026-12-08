"""The engine: hotkey -> copy selection -> change text -> paste."""
import re
import threading
import time
from collections import deque

from . import lexicon, winapi
from .autofix import Watcher
from .config import MAX_IGNORED_WORDS, save_config
from .i18n import lang_name, tr
from .layouts import DEFAULT_LAYOUTS, KLID_LAYOUTS, LANGUAGES, RTL_SCRIPTS, convert_between, script_counts
from .log import log_error as _log_error
from .textcase import cycle_case

UNDO_ID, CASE_ID, SNIPPETS_ID = 1000, 1001, 1002
SPECIAL_HOTKEYS = ((UNDO_ID, "undo_hotkey"), (CASE_ID, "case_hotkey"), (SNIPPETS_ID, "snippets_hotkey"))
UNDO_WINDOW = 30     # seconds after a change during which Undo is allowed
UNDO_DEPTH = 10      # how many changes in a row can be undone
HISTORY_MAX = 50
PREVIEW_TIMEOUT = 12  # seconds the preview waits for Enter / Esc
RESELECT_MAX = 3000   # longest text that is selected again after a case change
STALE_LOCK = 20       # seconds after which a stuck worker is abandoned


def pick_direction(src, dst, text, layout_of):
    """For a "both ways" conversion: was `text` typed with src's keyboard (-> (src, dst))
    or with dst's (-> (dst, src))? layout_of(code) gives the layout id used for a language."""
    s_script, d_script = LANGUAGES[src]["script"], LANGUAGES[dst]["script"]
    if s_script != d_script:
        counts = script_counts(text)
        return (dst, src) if counts[d_script] > counts[s_script] else (src, dst)
    # Same alphabet (English <-> German...): read the text both ways and keep the one
    # that looks more like a real language.
    forward = lexicon.plausibility(dst, convert_between(text, layout_of(src), layout_of(dst)))
    backward = lexicon.plausibility(src, convert_between(text, layout_of(dst), layout_of(src)))
    if forward is None or backward is None:
        return src, dst
    return (dst, src) if backward > forward else (src, dst)


class Gate:
    """Lets one action run at a time.

    An action stuck for STALE_LOCK seconds is abandoned, so it can never block everything.
    Each action gets its own token: an abandoned one can see it no longer holds the gate
    (and must not paste), and its late leave() can't release the gate of the next action.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._token, self._since = None, 0.0

    def enter(self):
        with self._lock:
            now = time.monotonic()
            if self._token is not None and now - self._since < STALE_LOCK:
                return None
            self._token, self._since = object(), now
            return self._token

    def holds(self, token):
        return self._token is token

    def leave(self, token):
        with self._lock:
            if self._token is token:
                self._token = None


class Engine:
    def __init__(self, cfg, notify):
        """notify(text, ok, where) is called from worker threads and must be thread-safe.
        `where` is a screen point next to the text cursor, or None when it isn't known."""
        self.cfg = cfg
        self.notify = notify
        # request(kind, *args) asks the window to do something (preview, snippets menu,
        # refresh the history). Set by the app; it must be thread-safe too.
        self.request = None
        self.listener = winapi.HotkeyListener(self._on_hotkey)
        self.double_tap = winapi.DoubleTapListener(self._on_double_tap)
        self.typing = Watcher(self)
        self.bindings = {}
        self.failed = []
        self.active = 0
        self.history = deque(maxlen=HISTORY_MAX)  # newest first; in memory only, never written to disk
        self.undo_stack = deque(maxlen=UNDO_DEPTH)
        self._last_case = None
        self.practice = False  # True while the welcome tour is open (it converts inside our own window)
        self._gate = Gate()
        self._where = None     # where the text cursor was when the current action started

    def _toast(self, text, ok=True):
        self.notify(text, ok, self._where)

    # ------------------------------------------------------------------ setup
    def _valid_rules(self):
        langs = set(self.cfg["languages"])
        seen, out = set(), []
        for rule in self.cfg["rules"]:
            if not rule.get("enabled", True):
                continue
            if rule["src"] not in langs or rule["dst"] not in langs or rule["src"] == rule["dst"]:
                continue
            key = winapi.normalize_hotkey(rule["hotkey"])
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(rule)
        return out

    def reload(self):
        """(Re)register all shortcuts. Returns the list of shortcuts Windows refused."""
        self.listener.stop()
        self.double_tap.stop()
        self.bindings, self.failed, self.active = {}, [], 0
        settings = self.cfg["settings"]
        if not settings.get("enabled", True):
            self.typing.stop()
            return []
        items = []
        for n, rule in enumerate(self._valid_rules(), start=1):
            self.bindings[n] = rule
            items.append((n, rule["hotkey"]))
        taken = {winapi.normalize_hotkey(hk) for _, hk in items}
        all_items = list(items)
        for hid, name in SPECIAL_HOTKEYS:
            hotkey = settings.get(name, "")
            key = winapi.normalize_hotkey(hotkey) if hotkey else ""
            if key and key not in taken:
                taken.add(key)
                all_items.append((hid, hotkey))
        self.listener.start(all_items)
        self.failed = list(self.listener.failed)
        self.active = sum(1 for _, hk in items if hk not in self.failed)
        self.double_tap.start(settings.get("double_tap_key", "off"))
        if settings.get("auto_fix"):
            self.typing.start(settings.get("undo_hotkey", ""))
        else:
            self.typing.stop()
        return self.failed

    def suspend(self):
        self.listener.stop()
        self.double_tap.stop()

    def stop(self):
        self.listener.stop()
        self.double_tap.stop()
        self.typing.stop()

    def ensure_alive(self):
        """Called every few seconds: restart the keyboard watchers if Windows dropped them."""
        self.double_tap.ensure_alive()
        settings = self.cfg["settings"]
        if settings.get("enabled", True) and settings.get("auto_fix"):
            self.typing.ensure_alive()

    # ------------------------------------------------------------- conversion
    def _layout(self, code):
        return self.cfg["layouts"].get(code, DEFAULT_LAYOUTS[code])

    def convert(self, rule, text):
        src, dst = rule["src"], rule["dst"]
        if rule.get("bidirectional"):
            src, dst = pick_direction(src, dst, text, self._layout)
        return convert_between(text, self._layout(src), self._layout(dst)), src, dst

    def convert_clipboard(self, rule):
        """Convert the text on the clipboard itself, for places where keys can't be sent."""
        self._where = None
        text = winapi.get_clipboard_text()
        if not text:
            return self._toast(tr("clipboard_empty"), False)
        try:
            result, src, dst = self.convert(rule, text)
        except Exception:
            return self._toast(tr("layout_missing"), False)
        if result == text:
            return self._toast(tr("unchanged"), False)
        winapi.set_clipboard_text(result, private=False)
        message = tr("converted").format(a=lang_name(src), b=lang_name(dst))
        self._remember(message, text, result, undo=False)
        self._toast(tr("clipboard_converted").format(m=message), True)

    # ---------------------------------------------------------------- hotkeys
    def _on_hotkey(self, hid):
        if hid == UNDO_ID:
            target = self._undo
        elif hid == CASE_ID:
            target = self._change_case
        elif hid == SNIPPETS_ID:
            target = self._open_snippets
        else:
            rule = self.bindings.get(hid)
            if not rule:
                return
            threading.Thread(target=self._run, args=(rule,), daemon=True).start()
            return
        threading.Thread(target=target, daemon=True).start()

    def _on_double_tap(self):
        """Double-tapped Shift/Ctrl: run the conversion chosen in Settings."""
        rules = self._valid_rules()
        if not rules:
            return
        index = self.cfg["settings"].get("double_tap_rule", 0)
        chosen = self.cfg["rules"][index] if 0 <= index < len(self.cfg["rules"]) else None
        rule = chosen if any(chosen is r for r in rules) else rules[0]
        threading.Thread(target=self._run, args=(rule, tr("dtap_title")), daemon=True).start()

    def _run(self, rule, prefix=""):
        used = {}

        def change(text):
            result, src, dst = self.convert(rule, text)
            used["dst"] = dst
            message = tr("converted").format(a=lang_name(src), b=lang_name(dst))
            return result, (prefix + " | " + message) if prefix else message

        self._process(change, rtl_first=LANGUAGES[rule["src"]]["script"] in RTL_SCRIPTS,
                      switch_to=lambda: used.get("dst"))

    def _change_case(self):
        def change(text):
            last = self._last_case
            forced = False
            # Some programs (Chrome's address bar) rewrite the case of what they copy, e.g. a link.
            # If the copied text is the one we produced a moment ago, continue from our own copy.
            if last and time.time() - last["time"] < 120 and text != last["text"] \
                    and text.lower() == last["text"].lower():
                text, forced = last["text"], True
            result, state = cycle_case(text)
            self._last_case = {"text": result, "time": time.time()}
            return result, tr("case_" + state), forced

        self._process(change, reselect=True)

    # ------------------------------------------------------- keys we send
    def _copy_keys(self):
        return [winapi.VK_LCTRL, winapi.VK_C]

    def _paste_keys(self):
        return [winapi.VK_LCTRL, winapi.VK_V]

    def _read_selection(self):
        # Some apps empty the clipboard first and fill it a moment later.
        for _ in range(25):
            text = winapi.get_clipboard_text()
            if text:
                return text
            time.sleep(0.004)
        return ""

    def _copy_once(self, timeout):
        seq = winapi.clipboard_seq()
        winapi.send_combo(*self._copy_keys())
        return winapi.wait_clipboard_change(seq, timeout)

    def _copy_selection(self, rtl_first):
        """Copy the selection; with nothing selected, select the last word and copy that."""
        copied = self._copy_once(0.30)
        if not copied and self.cfg["settings"].get("convert_last_word", True):
            # Right-to-left text (Arabic) moves the caret the other way, so try both.
            arrows = ((winapi.VK_RIGHT, winapi.VK_LEFT) if rtl_first
                      else (winapi.VK_LEFT, winapi.VK_RIGHT))
            for arrow in arrows:
                winapi.send_combo(winapi.VK_LCTRL, winapi.VK_LSHIFT, arrow)
                time.sleep(0.01)
                copied = self._copy_once(0.20)
                if copied:
                    break
        return copied

    def _blocked(self):
        return {x.strip().lower() for x in self.cfg["settings"].get("excluded_apps", [])}

    # ----------------------------------------------------------- the main flow
    def _process(self, change, rtl_first=False, reselect=False, switch_to=None):
        """change(text) -> (new_text, message[, forced]). Replaces the selection (or last word)."""
        token = self._gate.enter()
        if not token:
            return
        snapshot, seq = None, None
        self.typing.reset(drop_fix=True)
        try:
            settings = self.cfg["settings"]
            process = winapi.foreground_process_name()
            if process in self._blocked():
                return
            if winapi.foreground_is_ours() and not self.practice:
                self._where = None
                self._toast(tr("own_window"), False)  # the Keyboard Flip window itself has nothing to convert
                return
            hwnd = winapi.foreground_window()
            self._where = winapi.caret_position()

            winapi.release_modifiers()
            snapshot = winapi.clipboard_snapshot()  # everything on it: text, pictures, files...
            seq = winapi.clipboard_seq()
            copied = self._copy_selection(rtl_first)
            text = self._read_selection() if copied else ""
            if not text:
                # Windows hides the name of programs running as Administrator and
                # also blocks us from sending them keys: tell the user why.
                self._toast(tr("nothing") if process else tr("admin_app"), False)
                return

            try:
                out = change(text)
                result, message = out[0], out[1]
                forced = len(out) > 2 and out[2]
            except Exception:
                self._toast(tr("layout_missing"), False)
                return
            if result == text and not forced:
                self._toast(tr("unchanged"), False)
                return
            if settings.get("preview") and not self._confirm(hwnd, message, result):
                self._toast(tr("cancelled"), False)
                return
            if not self._gate.holds(token):
                return  # we were abandoned as stuck: never paste over a newer action

            winapi.set_clipboard_text(result)
            winapi.send_combo(*self._paste_keys())
            self._remember(message, text, result)
            self._toast(message, True)
            time.sleep(0.12)  # let the target app read the clipboard before we restore it
            if reselect:
                self._reselect(result)
            if switch_to:
                self.switch_keyboard(hwnd, switch_to())
        except Exception:
            _log_error()
        finally:
            if seq is not None and winapi.clipboard_seq() != seq:
                self._restore_clipboard(snapshot)
            self._gate.leave(token)
            self.typing.reset(drop_fix=True)

    @staticmethod
    def _restore_clipboard(snapshot):
        """Put back what was on the clipboard before. None = it couldn't be read, so leave it."""
        try:
            if snapshot is not None:
                winapi.clipboard_restore(snapshot)
        except Exception:
            _log_error()

    def _confirm(self, hwnd, message, result):
        """Show the result in a small box and wait for Enter (True) or Esc (False)."""
        if not self.request:
            return True
        done, answer = threading.Event(), {"ok": False}

        def decide(ok):
            answer["ok"] = bool(ok)
            done.set()

        self.request("preview", message, result, decide)
        if not done.wait(PREVIEW_TIMEOUT + 2) or not answer["ok"]:
            return False
        winapi.focus_window(hwnd)  # the box took the focus; give it back before pasting
        time.sleep(0.10)
        return True

    def _reselect(self, text):
        """Select the text we just pasted again, so the shortcut can be pressed once more."""
        if not self.cfg["settings"].get("case_reselect", True):
            return
        steps = len(re.sub(r"\r\n|\r|\n", "\n", text))  # a line break is one caret step
        if not 0 < steps <= RESELECT_MAX:
            return
        events = [(winapi.VK_LSHIFT, True)]
        for _ in range(steps):
            events += [(winapi.VK_LEFT, True), (winapi.VK_LEFT, False)]
        events.append((winapi.VK_LSHIFT, False))
        winapi.send_keys(events)

    def keyboard_for(self, code):
        """Layout handle of an installed Windows keyboard for a language (the configured layout first)."""
        matches = [h for h in winapi.installed_layouts() if winapi.hkl_language(h) == code]
        wanted = self._layout(code)
        for hkl in matches:
            if KLID_LAYOUTS.get(winapi.hkl_klid(hkl) or "") == wanted:
                return hkl
        return matches[0] if matches else None

    def switch_keyboard(self, hwnd, code):
        """After converting into a language, switch the window's keyboard to it (if installed)."""
        if not code or not self.cfg["settings"].get("switch_layout", True):
            return
        if winapi.hkl_language(winapi.window_layout(hwnd)) == code:
            return
        hkl = self.keyboard_for(code)
        if hkl:
            winapi.switch_layout(hwnd, hkl)

    def _remember(self, message, before, after, history=True, undo=True):
        """Keep the change for Undo, and (if switched on) for the History tab."""
        if undo:
            self.undo_stack.append({"kind": "convert", "time": time.time(),
                                    "proc": winapi.foreground_process_name()})
        if history and self.cfg["settings"].get("history", True):
            self.history.appendleft({"time": time.time(), "message": message,
                                     "before": before, "after": after})
            if self.request:
                self.request("history")

    def clear_history(self):
        self.history.clear()

    # --------------------------------------------------------------- auto-fix
    def on_auto_fix(self, fix):
        """Called by the typing watcher right after it fixed a word (from its own thread)."""
        message = tr("autofix_done").format(a=lang_name(fix.src), b=lang_name(fix.dst))
        self.undo_stack.append({"kind": "auto", "time": time.time(), "proc": ""})
        if self.cfg["settings"].get("history", True):
            self.history.appendleft({"time": time.time(), "message": message,
                                     "before": fix.before, "after": fix.after})
            if self.request:
                self.request("history")
        self.notify(message, True, winapi.caret_position())

    def _ignore_words(self, words):
        """Words whose fix was undone: never fix them again."""
        settings = self.cfg["settings"]
        ignore = [w for w in settings.get("auto_fix_ignore", []) if w not in words]
        settings["auto_fix_ignore"] = (ignore + [w for w in words if w])[-MAX_IGNORED_WORDS:]
        save_config(self.cfg)

    # --------------------------------------------------------------- snippets
    def _open_snippets(self):
        if winapi.foreground_process_name() in self._blocked() or not self.request:
            return
        self.request("snippets", winapi.foreground_window())

    def paste_snippet(self, hwnd, text):
        """Paste `text` into the window that had the focus before the menu opened."""
        threading.Thread(target=self._paste_snippet, args=(hwnd, text), daemon=True).start()

    def _paste_snippet(self, hwnd, text):
        token = self._gate.enter()
        if not token:
            return
        snapshot, seq = None, None
        self.typing.reset(drop_fix=True)
        try:
            snapshot = winapi.clipboard_snapshot()
            seq = winapi.clipboard_seq()
            winapi.focus_window(hwnd)
            time.sleep(0.12)
            winapi.set_clipboard_text(text)
            winapi.send_combo(*self._paste_keys())
            self._remember("", "", "", history=False)
            time.sleep(0.15)
        except Exception:
            _log_error()
        finally:
            if seq is not None and winapi.clipboard_seq() != seq:
                self._restore_clipboard(snapshot)
            self._gate.leave(token)

    # ------------------------------------------------------------------- undo
    def _undo(self):
        """Undo the last change. A conversion is undone with Ctrl+Z in the same program;
        an auto-fix is retyped as it was (and that word is never fixed again)."""
        token = self._gate.enter()
        if not token:
            return
        self._where = winapi.caret_position()
        try:
            stack = self.undo_stack
            if stack and time.time() - stack[-1]["time"] > UNDO_WINDOW:
                stack.clear()
            if stack and stack[-1].get("kind") == "auto":
                stack.pop()
                last = self.typing.take_undo()
                if not last:
                    self._toast(tr("nothing_to_undo"), False)
                    return
                self.typing.undo(last)
                self._ignore_words(last["fix"].typed)
                self._toast(tr("autofix_undone"), True)
                return
            if not stack or winapi.foreground_process_name() != stack[-1]["proc"]:
                self._toast(tr("nothing_to_undo"), False)
                return
            winapi.release_modifiers()
            winapi.send_combo(winapi.VK_LCTRL, winapi.VK_Z)
            stack.pop()
            self._toast(tr("undone"), True)
        except Exception:
            _log_error()
        finally:
            self._gate.leave(token)
