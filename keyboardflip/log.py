"""Writes unexpected errors to error.log in the settings folder (the windowed exe has no console)."""
import os
import time
import traceback

from .config import CONFIG_DIR

LOG_FILE = os.path.join(CONFIG_DIR, "error.log")
MAX_BYTES = 256 * 1024  # when the log grows past this, only its newer half is kept


def _trim(path):
    try:
        if os.path.getsize(path) <= MAX_BYTES:
            return
        with open(path, "rb") as f:
            f.seek(-MAX_BYTES // 2, os.SEEK_END)
            tail = f.read()
        cut = tail.find(b"\n")
        with open(path, "wb") as f:
            f.write(tail[cut + 1:] if cut >= 0 else tail)
    except OSError:
        pass


def log_error(text=None):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        _trim(LOG_FILE)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + (text or traceback.format_exc()) + "\n")
    except Exception:
        pass
