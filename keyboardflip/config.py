import copy
import json
import os
import sys

from . import __version__
from .layouts import DEFAULT_LANGUAGES, DEFAULT_LAYOUTS, LANGUAGES

APP_NAME = "Keyboard Flip"
VERSION = __version__
REPO = "yousseifindx5/keyboard-flip"
RELEASES_URL = "https://github.com/%s/releases/latest" % REPO
ISSUES_URL = "https://github.com/%s/issues" % REPO
MAX_RULES = 10
MAX_SNIPPETS = 30
SNIPPET_TITLE_MAX = 60
SNIPPET_TEXT_MAX = 5000
MAX_IGNORED_WORDS = 500   # words the auto-fix was told to leave alone (by undoing it)
IGNORED_WORD_MAX = 64
CONFIG_VERSION = 2

# The portable version (a zip) keeps its settings next to the program instead of in
# %APPDATA%: it is recognised by this file sitting next to KeyboardFlip.exe.
PORTABLE_MARKER = "portable.txt"


def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


PORTABLE = getattr(sys, "frozen", False) and os.path.exists(os.path.join(_app_dir(), PORTABLE_MARKER))
CONFIG_DIR = (os.path.join(_app_dir(), "data") if PORTABLE else
              os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "KeyboardFlip"))
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
LANG_CODES = tuple(LANGUAGES)
# Versions before 1.2 kept the history in this file while running. It is now kept in memory
# only; the file is still deleted at start and at quit in case an old version left it behind.
HISTORY_FILE = os.path.join(CONFIG_DIR, "history.json")

THEMES = ("System", "Light", "Dark", "Midnight", "Sand")
ACCENTS = ("Blue", "Green", "Purple", "Orange", "Rose", "Teal")
DOUBLE_TAP_KEYS = ("off", "shift", "ctrl")

DEFAULT_CONFIG = {
    "version": CONFIG_VERSION,
    "languages": list(DEFAULT_LANGUAGES),
    "layouts": dict(DEFAULT_LAYOUTS),
    "rules": [
        {"src": "en", "dst": "ar", "hotkey": "ctrl+alt+L", "enabled": True, "bidirectional": False},
        {"src": "ar", "dst": "en", "hotkey": "ctrl+alt+K", "enabled": True, "bidirectional": False},
    ],
    # Text you paste from the snippets menu: [{"title": "Email", "text": "me@example.com"}]
    "snippets": [],
    "settings": {
        "enabled": True,
        "autostart": False,
        "notify": True,
        "convert_last_word": True,
        "switch_layout": True,
        "auto_fix": False,
        "auto_fix_ignore": [],
        "undo_hotkey": "ctrl+alt+Z",
        "case_hotkey": "ctrl+alt+U",
        "case_reselect": True,
        "snippets_hotkey": "ctrl+alt+S",
        "preview": False,
        "history": True,
        "double_tap_key": "off",
        "double_tap_rule": 0,
        "excluded_apps": ["cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe"],
        "ui_language": "en",
        "theme": "System",
        "accent": "Blue",
        "check_updates": False,
        "last_update_check": 0.0,
        "onboarded": False,
    },
}


def _clean_snippets(items):
    clean = []
    if not isinstance(items, list):
        return clean
    for item in items[:MAX_SNIPPETS]:
        if not isinstance(item, dict):
            continue
        title, text = item.get("title"), item.get("text")
        if isinstance(title, str) and isinstance(text, str) and title.strip() and text:
            clean.append({"title": title.strip()[:SNIPPET_TITLE_MAX], "text": text[:SNIPPET_TEXT_MAX]})
    return clean


def _clean_words(items):
    """The auto-fix exceptions: short, unique, lower-case words."""
    clean, seen = [], set()
    for word in items if isinstance(items, list) else []:
        if isinstance(word, str):
            word = word.strip().lower()[:IGNORED_WORD_MAX]
            if word and word not in seen:
                seen.add(word)
                clean.append(word)
    return clean[-MAX_IGNORED_WORDS:]


def clean_config(data):
    """Merge settings read from a file into a fresh default config, keeping only valid values."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if not isinstance(data, dict):
        return cfg

    langs = data.get("languages")
    if isinstance(langs, list) and data.get("version", 1) >= CONFIG_VERSION:
        langs = [c for c in LANG_CODES if c in langs]
        if len(langs) >= 2:
            cfg["languages"] = langs

    layouts = data.get("layouts")
    if isinstance(layouts, dict):
        for code, layout_id in layouts.items():
            if code in cfg["layouts"] and layout_id in LANGUAGES[code]["layouts"]:
                cfg["layouts"][code] = layout_id

    rules = data.get("rules")
    if isinstance(rules, list):
        clean = []
        for r in rules[:MAX_RULES]:
            if (isinstance(r, dict) and r.get("src") in LANG_CODES and r.get("dst") in LANG_CODES
                    and isinstance(r.get("hotkey"), str)):
                clean.append({
                    "src": r["src"], "dst": r["dst"], "hotkey": r["hotkey"],
                    "enabled": bool(r.get("enabled", True)),
                    "bidirectional": bool(r.get("bidirectional", False)),
                })
        cfg["rules"] = clean

    cfg["snippets"] = _clean_snippets(data.get("snippets"))

    settings = data.get("settings")
    if isinstance(settings, dict):
        for key, value in settings.items():
            if key in cfg["settings"] and type(value) is type(cfg["settings"][key]):
                cfg["settings"][key] = value
        st = cfg["settings"]
        apps = st["excluded_apps"]
        st["excluded_apps"] = [a.strip().lower() for a in apps if isinstance(a, str) and a.strip()]
        st["auto_fix_ignore"] = _clean_words(st["auto_fix_ignore"])
        if st["theme"] not in THEMES:
            st["theme"] = "System"
        if st["accent"] not in ACCENTS:
            st["accent"] = "Blue"
        if st["double_tap_key"] not in DOUBLE_TAP_KEYS:
            st["double_tap_key"] = "off"
    return cfg


def load_config(path=None):
    try:
        with open(path or CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return copy.deepcopy(DEFAULT_CONFIG)
    return clean_config(data)


def save_config(cfg, path=None):
    """Write the settings atomically. Returns False (and logs why) if that failed."""
    target = path or CONFIG_FILE
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = target + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
        return True
    except Exception:
        from .log import log_error  # imported here: log.py itself imports this module
        log_error()
        return False


def import_config(path, current):
    """Settings from a backup file, cleaned like a normal load. Keeps this PC's own values
    (start with Windows, first-run tour, last update check) from `current`."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "settings" not in data:
        raise ValueError("not a Keyboard Flip settings file")
    cfg = clean_config(data)
    for key in ("autostart", "onboarded", "last_update_check"):
        cfg["settings"][key] = current["settings"][key]
    return cfg


def delete_history_file():
    """Remove a history file left behind by a version before 1.2 (the history now lives in memory only)."""
    try:
        os.remove(HISTORY_FILE)
    except OSError:
        pass
