"""Thin Windows API layer built on ctypes.

The module can be imported on any OS (so the pure-Python parts can be tested),
but the functions only do real work on Windows.
"""
import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes

IS_WIN = sys.platform == "win32"

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY, WM_QUIT, WM_USER = 0x0312, 0x0012, 0x0400
WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
WM_INPUTLANGCHANGEREQUEST = 0x0050
CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002

VK_BACK, VK_SPACE = 0x08, 0x20
VK_SHIFT, VK_CONTROL, VK_MENU, VK_CAPITAL = 0x10, 0x11, 0x12, 0x14
VK_LWIN, VK_RWIN = 0x5B, 0x5C
VK_LSHIFT, VK_LCTRL = 0xA0, 0xA2
VK_C, VK_V, VK_Z = 0x43, 0x56, 0x5A
VK_LEFT, VK_RIGHT = 0x25, 0x27
MODIFIER_VKS = (0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C)
MENU_TRIGGER_VKS = (0xA4, 0xA5, 0x5B, 0x5C)  # Alt / Win tap would open a menu
EXTENDED_VKS = {0x25, 0x26, 0x27, 0x28, 0x21, 0x22, 0x23, 0x24, 0x2D, 0x2E,
                0x5B, 0x5C, 0xA3, 0xA5}
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0001, 0x0002, 0x0004
LLKHF_EXTENDED, LLKHF_INJECTED = 0x01, 0x10

# Every key Keyboard Flip sends carries this mark (in dwExtraInfo), so its own typing
# watcher can tell those keys apart from what you type.
KF_TAG = 0x4B464C50

# --------------------------------------------------------------------------
# Hotkey names <-> virtual-key codes  (pure Python)
# --------------------------------------------------------------------------
_NAMED = {
    "space": 0x20, "tab": 0x09, "enter": 0x0D, "backspace": 0x08,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
}
_OEM = {0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/",
        0xC0: "`", 0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'"}
_OEM_REV = {v: k for k, v in _OEM.items()}
_NAMED_REV = {v: k for k, v in _NAMED.items()}


def name_to_vk(name):
    name = name.strip()
    if len(name) == 1:
        c = name.upper()
        if "A" <= c <= "Z" or "0" <= c <= "9":
            return ord(c)
        return _OEM_REV.get(name)
    low = name.lower()
    if low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 24:
        return 0x70 + int(low[1:]) - 1
    return _NAMED.get(low)


def vk_to_name(vk):
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return "F%d" % (vk - 0x70 + 1)
    if vk in _NAMED_REV:
        return _NAMED_REV[vk]
    return _OEM.get(vk)


def parse_hotkey(text):
    """'ctrl+alt+L' -> (modifier_mask, vk) or None."""
    mods, vk = 0, None
    for part in (p.strip() for p in text.split("+")):
        low = part.lower()
        if not part:
            continue
        if low in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        elif low in ("win", "windows", "super"):
            mods |= MOD_WIN
        else:
            if vk is not None:
                return None
            vk = name_to_vk(part)
            if vk is None:
                return None
    if vk is None:
        return None
    return mods, vk


def normalize_hotkey(text):
    """Canonical form, so duplicates can be detected. '' if invalid."""
    parsed = parse_hotkey(text)
    if not parsed:
        return ""
    mods, vk = parsed
    parts = []
    if mods & MOD_CONTROL:
        parts.append("ctrl")
    if mods & MOD_ALT:
        parts.append("alt")
    if mods & MOD_SHIFT:
        parts.append("shift")
    if mods & MOD_WIN:
        parts.append("win")
    parts.append(vk_to_name(vk))
    return "+".join(parts)


def combo_vks(text):
    """'ctrl+shift+C' -> [VK_LCTRL, VK_LSHIFT, VK_C] (the keys to press together), or None."""
    parsed = parse_hotkey(text) if isinstance(text, str) else None
    if not parsed:
        return None
    mods, vk = parsed
    keys = []
    if mods & MOD_CONTROL:
        keys.append(VK_LCTRL)
    if mods & MOD_SHIFT:
        keys.append(VK_LSHIFT)
    if mods & MOD_ALT:
        keys.append(0xA4)  # left Alt
    if mods & MOD_WIN:
        keys.append(0x5B)  # left Windows key
    keys.append(vk)
    return keys


# --------------------------------------------------------------------------
# Keyboard languages (pure Python part)
# --------------------------------------------------------------------------
# Primary language id (the low 10 bits of a Windows LANGID) -> Keyboard Flip language code
PRIMARY_LANGUAGES = {0x09: "en", 0x01: "ar", 0x19: "ru", 0x07: "de", 0x0C: "fr", 0x0A: "es",
                     0x1F: "tr", 0x22: "uk", 0x29: "fa", 0x39: "hi", 0x20: "ur", 0x10: "it",
                     0x16: "pt", 0x08: "el"}


def hkl_language(hkl):
    """Language code of a keyboard layout handle (HKL), e.g. 0x04010401 -> 'ar'. None if unknown."""
    if not hkl:
        return None
    return PRIMARY_LANGUAGES.get(int(hkl) & 0x3FF)


# --------------------------------------------------------------------------
# ctypes structures
# --------------------------------------------------------------------------
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_void_p)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                ("rcCaret", wintypes.RECT)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


if IS_WIN:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _P = ctypes.c_void_p
    U, D, B = wintypes.UINT, wintypes.DWORD, wintypes.BOOL
    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

    def _sig(fn, argtypes, restype):
        fn.argtypes = argtypes
        fn.restype = restype

    _sig(user32.LoadKeyboardLayoutW, [wintypes.LPCWSTR, U], _P)
    _sig(user32.UnloadKeyboardLayout, [_P], B)
    _sig(user32.GetKeyboardLayout, [D], _P)
    _sig(user32.GetKeyboardLayoutList, [ctypes.c_int, ctypes.POINTER(_P)], ctypes.c_int)
    _sig(user32.MapVirtualKeyExW, [U, U, _P], U)
    _sig(user32.MapVirtualKeyW, [U, U], U)
    _sig(user32.ToUnicodeEx, [U, U, ctypes.POINTER(ctypes.c_ubyte), wintypes.LPWSTR,
                              ctypes.c_int, U, _P], ctypes.c_int)
    _sig(user32.RegisterHotKey, [_P, ctypes.c_int, U, U], B)
    _sig(user32.UnregisterHotKey, [_P, ctypes.c_int], B)
    _sig(user32.GetMessageW, [ctypes.POINTER(wintypes.MSG), _P, U, U], ctypes.c_int)
    _sig(user32.PeekMessageW, [ctypes.POINTER(wintypes.MSG), _P, U, U, U], B)
    _sig(user32.PostThreadMessageW, [D, U, wintypes.WPARAM, wintypes.LPARAM], B)
    _sig(user32.PostMessageW, [_P, U, wintypes.WPARAM, wintypes.LPARAM], B)
    _sig(user32.OpenClipboard, [_P], B)
    _sig(user32.CloseClipboard, [], B)
    _sig(user32.EmptyClipboard, [], B)
    _sig(user32.GetClipboardData, [U], _P)
    _sig(user32.SetClipboardData, [U, _P], _P)
    _sig(user32.EnumClipboardFormats, [U], U)
    _sig(user32.GetClipboardFormatNameW, [U, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
    _sig(user32.RegisterClipboardFormatW, [wintypes.LPCWSTR], U)
    _sig(user32.GetClipboardSequenceNumber, [], D)
    _sig(user32.SendInput, [U, ctypes.POINTER(INPUT), ctypes.c_int], U)
    _sig(user32.GetAsyncKeyState, [ctypes.c_int], ctypes.c_short)
    _sig(user32.GetKeyState, [ctypes.c_int], ctypes.c_short)
    _sig(user32.GetForegroundWindow, [], _P)
    _sig(user32.SetForegroundWindow, [_P], B)
    _sig(user32.IsIconic, [_P], B)
    _sig(user32.ShowWindow, [_P, ctypes.c_int], B)
    _sig(user32.GetWindowThreadProcessId, [_P, ctypes.POINTER(D)], D)
    _sig(user32.GetGUIThreadInfo, [D, ctypes.POINTER(GUITHREADINFO)], B)
    _sig(user32.ClientToScreen, [_P, ctypes.POINTER(wintypes.POINT)], B)
    _sig(user32.GetClassNameW, [_P, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
    _sig(user32.GetParent, [_P], _P)
    _sig(user32.GetWindowLongW, [_P, ctypes.c_int], ctypes.c_long)
    _sig(user32.SetWindowLongW, [_P, ctypes.c_int, ctypes.c_long], ctypes.c_long)
    _sig(user32.GetLastInputInfo, [ctypes.POINTER(LASTINPUTINFO)], B)
    _sig(user32.SetWindowsHookExW, [ctypes.c_int, HOOKPROC, _P, D], _P)
    _sig(user32.CallNextHookEx, [_P, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t)
    _sig(user32.UnhookWindowsHookEx, [_P], B)

    _sig(kernel32.GlobalAlloc, [U, ctypes.c_size_t], _P)
    _sig(kernel32.GlobalLock, [_P], _P)
    _sig(kernel32.GlobalUnlock, [_P], B)
    _sig(kernel32.GlobalFree, [_P], _P)
    _sig(kernel32.GlobalSize, [_P], ctypes.c_size_t)
    _sig(kernel32.GetCurrentThreadId, [], D)
    _sig(kernel32.GetModuleHandleW, [wintypes.LPCWSTR], _P)
    _sig(kernel32.GetTickCount, [], D)
    _sig(kernel32.OpenProcess, [D, B, D], _P)
    _sig(kernel32.QueryFullProcessImageNameW, [_P, D, wintypes.LPWSTR, ctypes.POINTER(D)], B)
    _sig(kernel32.CloseHandle, [_P], B)
    _sig(kernel32.CreateMutexW, [_P, B, wintypes.LPCWSTR], _P)
    _sig(kernel32.CreateEventW, [_P, B, B, wintypes.LPCWSTR], _P)
    _sig(kernel32.OpenEventW, [D, B, wintypes.LPCWSTR], _P)
    _sig(kernel32.SetEvent, [_P], B)
    _sig(kernel32.WaitForSingleObject, [_P, D], D)


# --------------------------------------------------------------------------
# Keyboard layouts installed in Windows
# --------------------------------------------------------------------------
# Scan codes in the same order as layouts.py: row0, row1(+backslash), row2, row3, ISO key
SCANCODES = (
    [0x29] + list(range(0x02, 0x0E)) +
    list(range(0x10, 0x1C)) + [0x2B] +
    list(range(0x1E, 0x29)) +
    list(range(0x2C, 0x36)) + [0x56]
)


def installed_layouts():
    """Handles (HKL, as ints) of the keyboard layouts in the Windows language list."""
    if not IS_WIN:
        return []
    try:
        count = user32.GetKeyboardLayoutList(0, None)
        if count <= 0:
            return []
        handles = (_P * count)()
        count = user32.GetKeyboardLayoutList(count, handles)
        return [h for h in handles[:count] if h]
    except Exception:
        return []


_KLID_CACHE = {}


def hkl_klid(hkl):
    """The layout id ("KLID", like '00010401') behind a layout handle, or None."""
    hkl = int(hkl) & 0xFFFFFFFF
    if hkl in _KLID_CACHE:
        return _KLID_CACHE[hkl]
    high = (hkl >> 16) & 0xFFFF
    klid = None
    if high & 0xF000 == 0xF000:
        # A variant layout (e.g. Arabic 102): Windows only gives its "Layout Id"; find it in the registry.
        wanted = "%04x" % (high & 0x0FFF)
        try:
            import winreg
            root = r"SYSTEM\CurrentControlSet\Control\Keyboard Layouts"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as key:
                for i in range(winreg.QueryInfoKey(key)[0]):
                    name = winreg.EnumKey(key, i)
                    try:
                        with winreg.OpenKey(key, name) as sub:
                            value = winreg.QueryValueEx(sub, "Layout Id")[0]
                    except OSError:
                        continue
                    if str(value).lower() == wanted:
                        klid = name.upper()
                        break
        except Exception:
            klid = None
    elif high:
        klid = "0000%04X" % high
    _KLID_CACHE[hkl] = klid
    return klid


def read_layout(klid):
    """Return (normal, shift) token lists for a Windows KLID, or None."""
    if not IS_WIN:
        return None
    before = {int(h) & 0xFFFFFFFF for h in installed_layouts()}
    hkl = user32.LoadKeyboardLayoutW(klid, 0x80)  # KLF_NOTELLSHELL, not activated
    if not hkl:
        return None
    try:
        layers = []
        for shifted in (False, True):
            state = (ctypes.c_ubyte * 256)()
            if shifted:
                state[0x10] = 0x80
                state[0xA0] = 0x80
            tokens = []
            for sc in SCANCODES:
                vk = user32.MapVirtualKeyExW(sc, 3, hkl)  # MAPVK_VSC_TO_VK_EX
                token = ""
                if vk:
                    buf = ctypes.create_unicode_buffer(8)
                    n = user32.ToUnicodeEx(vk, sc, state, buf, 8, 4, hkl)
                    if n > 0 and buf.value[:n] >= " ":
                        token = buf.value[:n]
                tokens.append(token)
            layers.append(tokens)
        return layers[0], layers[1]
    except Exception:
        return None
    finally:
        # Only unload a layout we loaded ourselves: unloading one the user has installed
        # would take it out of their language list.
        if (int(hkl) & 0xFFFFFFFF) not in before:
            try:
                user32.UnloadKeyboardLayout(hkl)
            except Exception:
                pass


def window_layout(hwnd=None):
    """Keyboard layout handle used by a window (the foreground window by default), or 0."""
    if not IS_WIN:
        return 0
    try:
        hwnd = hwnd or user32.GetForegroundWindow()
        if not hwnd:
            return 0
        return user32.GetKeyboardLayout(user32.GetWindowThreadProcessId(hwnd, None)) or 0
    except Exception:
        return 0


def _focus_window_of(hwnd):
    info = gui_thread_info(hwnd)
    return (info.hwndFocus if info and info.hwndFocus else None) or hwnd


def switch_layout(hwnd, hkl):
    """Ask a window to switch its keyboard language (like pressing Alt+Shift there)."""
    if not IS_WIN or not hwnd or not hkl:
        return False
    lparam = int(hkl) & 0xFFFFFFFFFFFFFFFF  # handles come back unsigned; LPARAM is signed
    if lparam >= 1 << 63:
        lparam -= 1 << 64
    try:
        return bool(user32.PostMessageW(_focus_window_of(hwnd), WM_INPUTLANGCHANGEREQUEST, 0, lparam))
    except Exception:
        return False


# --------------------------------------------------------------------------
# Global hotkeys (RegisterHotKey + message loop thread)
# --------------------------------------------------------------------------
class HotkeyListener:
    def __init__(self, on_hotkey):
        self.on_hotkey = on_hotkey
        self.failed = []
        self._thread = None
        self._tid = None

    def start(self, bindings):
        """bindings: list of (id, 'ctrl+alt+L')."""
        self.stop()
        self.failed = []
        if not IS_WIN or not bindings:
            return
        ready = threading.Event()

        def run():
            self._tid = kernel32.GetCurrentThreadId()
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, 0)  # create queue
            registered = []
            for hid, text in bindings:
                parsed = parse_hotkey(text)
                if parsed and user32.RegisterHotKey(None, hid, parsed[0] | MOD_NOREPEAT, parsed[1]):
                    registered.append(hid)
                else:
                    self.failed.append(text)
            ready.set()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    try:
                        self.on_hotkey(int(msg.wParam))
                    except Exception:
                        pass
            for hid in registered:
                user32.UnregisterHotKey(None, hid)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        ready.wait(2)

    def stop(self):
        if self._thread and self._thread.is_alive() and IS_WIN:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            self._thread.join(1)
        self._thread = None


# --------------------------------------------------------------------------
# Clipboard
# --------------------------------------------------------------------------
def _open_clipboard(retries=15):
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.005)
    return False


def clipboard_seq():
    return user32.GetClipboardSequenceNumber()


def get_clipboard_text():
    """Text on the clipboard, '' if there is none, None if it couldn't be opened."""
    if not _open_clipboard():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _put(fmt, data):
    """SetClipboardData with a copy of `data` (bytes). The clipboard must be open."""
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        return False
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):
        kernel32.GlobalFree(handle)
        return False
    return True


# Placing these formats keeps the content out of Windows' clipboard history (Win+V), out of
# the cloud clipboard and out of clipboard managers that follow the convention (Ditto...).
_PRIVATE_FORMATS = (("ExcludeClipboardContentFromMonitorProcessing", b"\0\0\0\0"),
                    ("CanIncludeInClipboardHistory", b"\0\0\0\0"),
                    ("CanUploadToCloudClipboard", b"\0\0\0\0"))


def _mark_private():
    for name, data in _PRIVATE_FORMATS:
        fmt = user32.RegisterClipboardFormatW(name)
        if fmt:
            _put(fmt, data)


def set_clipboard_text(text, private=True):
    """Put text on the clipboard. private=True keeps it out of the clipboard history (it is temporary)."""
    data = (text + "\0").encode("utf-16-le")
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        ok = _put(CF_UNICODETEXT, data)
        if ok and private:
            _mark_private()
        return ok
    finally:
        user32.CloseClipboard()


# GDI handles and owner-drawn formats are not memory blocks and can't be copied byte by byte.
_GDI_FORMATS = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}  # BITMAP METAFILEPICT PALETTE ENHMETAFILE, DSP*
_TEXT_FORMATS = {13, 1, 7}   # CF_UNICODETEXT, CF_TEXT, CF_OEMTEXT: Windows makes the others from the first
_DIB_FORMATS = {8, 17}       # CF_DIB, CF_DIBV5: same
_OLE_INTERNAL = {"DataObject", "Ole Private Data"}  # point into the program that copied; meaningless later
SNAPSHOT_MAX_BYTES = 64 * 1024 * 1024


def _format_name(fmt):
    buf = ctypes.create_unicode_buffer(128)
    n = user32.GetClipboardFormatNameW(fmt, buf, 128)
    return buf.value[:n] if n > 0 else ""


def clipboard_snapshot():
    """Everything on the clipboard (text, images, copied files, formatting...) as [(format, bytes)].

    [] means the clipboard is empty; None means it couldn't be opened.
    """
    if not IS_WIN or not _open_clipboard(40):
        return None
    try:
        items, total, seen_text, seen_dib, fmt = [], 0, False, False, 0
        while True:
            fmt = user32.EnumClipboardFormats(fmt)
            if not fmt:
                break
            if fmt in _GDI_FORMATS or 0x200 <= fmt <= 0x3FF:  # + private and GDI-object ranges
                continue
            if fmt in _TEXT_FORMATS:
                if seen_text:
                    continue
                seen_text = True
            if fmt in _DIB_FORMATS:
                if seen_dib:
                    continue
                seen_dib = True
            if fmt >= 0xC000 and _format_name(fmt) in _OLE_INTERNAL:
                continue
            handle = user32.GetClipboardData(fmt)
            if not handle:
                continue
            size = kernel32.GlobalSize(handle)
            if not size or total + size > SNAPSHOT_MAX_BYTES:
                continue
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                continue
            try:
                items.append((fmt, ctypes.string_at(ptr, size)))
                total += size
            finally:
                kernel32.GlobalUnlock(handle)
        return items
    finally:
        user32.CloseClipboard()


def clipboard_restore(items):
    """Put a snapshot back exactly. It is kept out of the clipboard history: it is already there."""
    if not IS_WIN or items is None or not _open_clipboard(40):
        return False
    try:
        user32.EmptyClipboard()
        ok = all([_put(fmt, data) for fmt, data in items])
        if items:
            _mark_private()
        return ok
    finally:
        user32.CloseClipboard()


def wait_clipboard_change(seq, timeout):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if clipboard_seq() != seq:
            return True
        time.sleep(0.003)
    return clipboard_seq() != seq


# --------------------------------------------------------------------------
# Sending keys
# --------------------------------------------------------------------------
def _send(inputs):
    """inputs: list of (vk, scan, flags). Sent as one uninterrupted batch, marked with KF_TAG."""
    n = len(inputs)
    if not n:
        return 0
    arr = (INPUT * n)()
    for i, (vk, scan, flags) in enumerate(inputs):
        arr[i].type = 1  # INPUT_KEYBOARD
        arr[i].u.ki.wVk = vk
        arr[i].u.ki.wScan = scan
        arr[i].u.ki.dwFlags = flags
        arr[i].u.ki.dwExtraInfo = KF_TAG
    return user32.SendInput(n, arr, ctypes.sizeof(INPUT))


def _key(vk, down):
    flags = 0 if down else KEYEVENTF_KEYUP
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    return vk, user32.MapVirtualKeyW(vk, 0), flags


def send_keys(events):
    """events: list of (vk, is_down) sent as one uninterrupted batch."""
    return _send([_key(vk, down) for vk, down in events])


def send_combo(*vks):
    send_keys([(v, True) for v in vks] + [(v, False) for v in reversed(vks)])


def type_text(text, backspaces=0, then_space=False):
    """Delete `backspaces` characters before the caret, then type `text` (any language,
    whatever the active keyboard layout) and optionally a space. One batch, so keys you
    press meanwhile can't land in the middle."""
    inputs = []
    for _ in range(backspaces):
        inputs += [_key(VK_BACK, True), _key(VK_BACK, False)]
    data = text.encode("utf-16-le")
    for i in range(0, len(data), 2):
        unit = int.from_bytes(data[i:i + 2], "little")
        inputs += [(0, unit, KEYEVENTF_UNICODE), (0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    if then_space:
        inputs += [_key(VK_SPACE, True), _key(VK_SPACE, False)]
    return _send(inputs) == len(inputs)


def release_modifiers():
    """Lift any modifier the user is still holding (they just pressed the hotkey)."""
    held = [vk for vk in MODIFIER_VKS if user32.GetAsyncKeyState(vk) & 0x8000]
    if not held:
        return
    if any(vk in MENU_TRIGGER_VKS for vk in held):
        send_keys([(0xE8, True), (0xE8, False)])  # mask key: stops Alt/Win opening a menu
    send_keys([(vk, False) for vk in held])


def key_down(vk):
    """Is the key held down right now?"""
    return bool(IS_WIN and user32.GetAsyncKeyState(vk) & 0x8000)


def caps_lock_on():
    return bool(IS_WIN and user32.GetKeyState(VK_CAPITAL) & 1)


# --------------------------------------------------------------------------
# Misc helpers
# --------------------------------------------------------------------------
def window_pid(hwnd):
    if not IS_WIN or not hwnd:
        return 0
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def foreground_is_ours():
    """True when the active window belongs to Keyboard Flip itself."""
    if not IS_WIN:
        return False
    return window_pid(user32.GetForegroundWindow()) == os.getpid()


def process_name(hwnd):
    pid = window_pid(hwnd)
    if not pid:
        return ""
    handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = wintypes.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(handle)
    return ""


def foreground_process_name():
    """Program name of the active window ('' if Windows won't tell: e.g. it runs as Administrator)."""
    if not IS_WIN:
        return ""
    hwnd = user32.GetForegroundWindow()
    return process_name(hwnd) if hwnd else ""


def foreground_window():
    """Handle (an int) of the window that has the keyboard focus right now, 0 if none."""
    if not IS_WIN:
        return 0
    return user32.GetForegroundWindow() or 0


def focus_window(hwnd):
    """Give the keyboard focus back to a window (used after one of our popups closes)."""
    if not IS_WIN or not hwnd:
        return
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def gui_thread_info(hwnd=None):
    """Focus / caret information of the thread that owns a window (foreground by default)."""
    if not IS_WIN:
        return None
    try:
        hwnd = hwnd or user32.GetForegroundWindow()
        if not hwnd:
            return None
        info = GUITHREADINFO()
        info.cbSize = ctypes.sizeof(GUITHREADINFO)
        if user32.GetGUIThreadInfo(user32.GetWindowThreadProcessId(hwnd, None), ctypes.byref(info)):
            return info
    except Exception:
        pass
    return None


def caret_position():
    """Screen position just below the text cursor of the active program, or None if it doesn't say.

    Classic programs (Notepad, Word, most editors) tell Windows where the cursor is; browsers
    and many modern apps don't, and then None is returned.
    """
    info = gui_thread_info()
    if not info or not info.hwndCaret:
        return None
    rc = info.rcCaret
    if rc.left == rc.right == rc.top == rc.bottom == 0:
        return None
    point = wintypes.POINT(rc.left, rc.bottom)
    if not user32.ClientToScreen(info.hwndCaret, ctypes.byref(point)):
        return None
    return point.x, point.y


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


def work_area(x, y):
    """(left, top, right, bottom) of the usable part of the screen a point is on, or None."""
    if not IS_WIN:
        return None
    try:
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.MonitorFromPoint.restype = ctypes.c_void_p
        user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        monitor = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            r = info.rcWork
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return None


def focus_is_password():
    """True when the keyboard focus is in a classic password box."""
    info = gui_thread_info()
    if not info or not info.hwndFocus:
        return False
    try:
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(info.hwndFocus, buf, 64)
        style = user32.GetWindowLongW(info.hwndFocus, -16)  # GWL_STYLE
        return "edit" in buf.value.lower() and bool(style & 0x20)  # ES_PASSWORD
    except Exception:
        return False


def input_idle_seconds():
    """Seconds since the last keyboard or mouse input anywhere in this session (None if unknown)."""
    if not IS_WIN:
        return None
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    return ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0


# --------------------------------------------------------------------------
# Watching typing (for the optional auto-fix)
# --------------------------------------------------------------------------
_MOUSE_DOWNS = (0x0201, 0x0204, 0x0207, 0x020B)  # left, right, middle, X button pressed


class InputHook:
    """Low-level keyboard + mouse-click hooks on a thread of their own.

    on_key(vk, scan, flags, down, extra) runs for every key event and on_click() for every
    mouse button press. They can't block or change anything: every event is passed on.
    Windows quietly removes a hook that answers too slowly; stalled() notices that, so the
    caller can start it again.
    """

    def __init__(self, on_key, on_click):
        self.on_key, self.on_click = on_key, on_click
        self._thread, self._tid = None, None
        self.running = False
        self.last_seen = 0.0

    def start(self):
        self.stop()
        if not IS_WIN:
            return False
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self._thread.start()
        ready.wait(2)
        return self.running

    def stop(self):
        thread = self._thread
        if thread and thread.is_alive() and self._tid and IS_WIN:
            try:
                user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            except Exception:
                pass
            thread.join(1)
        self._thread = None
        self.running = False

    def stalled(self):
        """True when input happened that the hooks never saw (Windows removed them)."""
        if not self.running:
            return False
        idle = input_idle_seconds()
        return idle is not None and (time.monotonic() - self.last_seen) - idle > 3.0

    def _run(self, ready):
        handles = []
        msg = wintypes.MSG()
        try:
            def key_proc(code, wparam, lparam):
                if code >= 0:
                    self.last_seen = time.monotonic()
                    try:
                        info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                        self.on_key(info.vkCode, info.scanCode, info.flags,
                                    wparam in (WM_KEYDOWN, WM_SYSKEYDOWN), info.dwExtraInfo)
                    except Exception:
                        pass
                return user32.CallNextHookEx(None, code, wparam, lparam)

            def mouse_proc(code, wparam, lparam):
                if code >= 0:
                    self.last_seen = time.monotonic()
                    if wparam in _MOUSE_DOWNS:
                        try:
                            self.on_click()
                        except Exception:
                            pass
                return user32.CallNextHookEx(None, code, wparam, lparam)

            procs = (HOOKPROC(key_proc), HOOKPROC(mouse_proc))  # referenced until the loop ends
            self._tid = kernel32.GetCurrentThreadId()
            user32.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, 0)  # create the message queue
            module = kernel32.GetModuleHandleW(None)
            for kind, proc in zip((13, 14), procs, strict=True):  # WH_KEYBOARD_LL, WH_MOUSE_LL
                handle = user32.SetWindowsHookExW(kind, proc, module, 0)
                if handle:
                    handles.append(handle)
            self.running = len(handles) == 2
            self.last_seen = time.monotonic()
        except Exception:
            self.running = False
        finally:
            ready.set()
        try:
            while self.running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            for handle in handles:
                user32.UnhookWindowsHookEx(handle)
            self.running = False


# --------------------------------------------------------------------------
# Double-tap Shift / Ctrl
# --------------------------------------------------------------------------
class TapTracker:
    """Pure logic: tells when Shift (or Ctrl) was tapped twice quickly with no other key in between.

    key(vk, down, now) is fed every key press/release. Nothing is stored except two timestamps.
    """
    MAX_HOLD = 0.35   # a tap is shorter than this (seconds)
    MAX_GAP = 0.60    # both taps must finish within this time

    def __init__(self, own, callback):
        self.own, self.callback = frozenset(own), callback
        self.down_since, self.dirty, self.last_tap = None, False, 0.0

    def key(self, vk, down, now):
        if vk in self.own:
            if down:
                if self.down_since is None:
                    self.down_since, self.dirty = now, False
                return
            if self.down_since is None:
                return
            tap = not self.dirty and now - self.down_since <= self.MAX_HOLD
            self.down_since = None
            if tap and self.last_tap and now - self.last_tap <= self.MAX_GAP:
                self.last_tap = 0.0
                self.callback()
            else:
                self.last_tap = now if tap else 0.0
        elif down:  # some other key: this is typing or a shortcut, not a double tap
            self.dirty, self.last_tap = True, 0.0


class DoubleTapListener:
    """Calls `callback` when Shift (or Ctrl) is tapped twice quickly with nothing else pressed.

    It watches only the *timing* of Shift / Ctrl presses (through a Windows keyboard notification,
    the same mechanism AutoHotkey uses). Typed keys are never read, stored or sent anywhere.
    If Windows refuses that, it falls back to asking "is the key down?" a hundred times a second.
    """
    KEYS = {"shift": (0x10, (0x10, 0xA0, 0xA1)), "ctrl": (0x11, (0x11, 0xA2, 0xA3))}
    MAX_HOLD = TapTracker.MAX_HOLD
    MAX_GAP = TapTracker.MAX_GAP

    def __init__(self, callback):
        self.callback = callback
        self._thread = None
        self._tid = None
        self._stop = threading.Event()
        self._name = "off"
        self.mode = ""   # "hook" or "poll" once started

    def start(self, name):
        self.stop()
        self._name = name
        if not IS_WIN or name not in self.KEYS:
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop, name), daemon=True)
        self._thread.start()

    def stop(self):
        self._name = "off"
        self._stop.set()
        if self._thread and self._thread.is_alive():
            if self._tid and IS_WIN:
                try:
                    user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
                except Exception:
                    pass
            self._thread.join(1)
        self._thread = None

    def ensure_alive(self):
        """Start the watcher again if its thread ever died."""
        if self._name in self.KEYS and not (self._thread and self._thread.is_alive()):
            self.start(self._name)

    # -------------------------------------------------------------- keyboard hook
    def _run(self, stop, name):
        vk, own = self.KEYS[name]
        if self._run_hook(stop, own):
            return
        self.mode = "poll"
        self._run_poll(stop, vk, own)

    def _fire(self):
        threading.Thread(target=self.callback, daemon=True).start()

    def _run_hook(self, stop, own):
        try:
            tracker = TapTracker(own, self._fire)

            def proc(code, wparam, lparam):
                try:
                    if code >= 0:
                        info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                        if not info.flags & LLKHF_INJECTED:  # ignore keys that programs (us included) inject
                            if wparam in (0x100, 0x104):
                                tracker.key(info.vkCode, True, time.perf_counter())
                            elif wparam in (0x101, 0x105):
                                tracker.key(info.vkCode, False, time.perf_counter())
                except Exception:
                    pass
                return user32.CallNextHookEx(None, code, wparam, lparam)

            callback = HOOKPROC(proc)  # keep a reference, or Windows calls freed memory
            self._tid = kernel32.GetCurrentThreadId()
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, 0)  # create the message queue
            handle = user32.SetWindowsHookExW(13, callback, kernel32.GetModuleHandleW(None), 0)  # WH_KEYBOARD_LL
            if not handle:
                return False
        except Exception:
            return False
        self.mode = "hook"
        try:
            while not stop.is_set() and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            user32.UnhookWindowsHookEx(handle)
        return True

    # ------------------------------------------------------------------ fallback
    @staticmethod
    def _down(vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def _other_down(self, own):
        return any(self._down(vk) for vk in range(8, 0xE0) if vk not in own)  # keyboard keys only (no mouse)

    def _run_poll(self, stop, _vk, own):
        down_since, dirty, last_tap = None, False, 0.0
        while not stop.wait(0.01):
            try:
                now = time.perf_counter()
                if self._down(_vk):
                    if down_since is None:
                        down_since, dirty = now, self._other_down(own)
                    elif not dirty and self._other_down(own):
                        dirty = True
                elif down_since is not None:
                    tap = not dirty and now - down_since <= self.MAX_HOLD
                    down_since = None
                    if tap and last_tap and now - last_tap <= self.MAX_GAP:
                        last_tap = 0.0
                        self.callback()
                    else:
                        last_tap = now if tap else 0.0
                elif last_tap:
                    if now - last_tap > self.MAX_GAP or self._other_down(own):
                        last_tap = 0.0
            except Exception:
                pass


def set_window_icon(tk_window, path):
    """Give the window (title bar and taskbar) the icon at the exact size Windows asks for, so it stays sharp."""
    if not IS_WIN:
        return
    try:
        user32.LoadImageW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int,
                                      ctypes.c_int, wintypes.UINT]
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        wid = tk_window.winfo_id()
        hwnd = user32.GetParent(wid) or wid
        for kind, metric in ((1, 11), (0, 49)):  # ICON_BIG / SM_CXICON, ICON_SMALL / SM_CXSMICON
            size = user32.GetSystemMetrics(metric)
            handle = user32.LoadImageW(None, path, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            if handle:
                user32.SendMessageW(hwnd, 0x0080, kind, handle)  # WM_SETICON
    except Exception:
        pass


def set_no_activate(tk_window):
    """Make a Tk window show without stealing keyboard focus."""
    if not IS_WIN:
        return
    try:
        wid = tk_window.winfo_id()
        hwnd = user32.GetParent(wid) or wid
        style = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
        user32.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x00000080)  # NOACTIVATE | TOOLWINDOW
    except Exception:
        pass


def round_corners(tk_window):
    """Rounded corners on Windows 11 (ignored on Windows 10)."""
    if not IS_WIN:
        return
    try:
        wid = tk_window.winfo_id()
        hwnd = user32.GetParent(wid) or wid
        value = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 33, ctypes.byref(value),
                                                   ctypes.sizeof(value))
    except Exception:
        pass


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "KeyboardFlip"


def autostart_command():
    if getattr(sys, "frozen", False):
        return '"%s" --minimized' % sys.executable
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return '"%s" "%s" --minimized' % (pyw, os.path.abspath(sys.argv[0]))


def is_autostart():
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled):
    if not IS_WIN:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass


# Single instance: a named mutex, plus a named event the 2nd copy uses to
# tell the 1st copy "show your window".
def acquire_single_instance():
    if not IS_WIN:
        return None, False
    handle = kernel32.CreateMutexW(None, False, "Local\\KeyboardFlipMutex")
    return handle, ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def create_show_event():
    return kernel32.CreateEventW(None, False, False, "Local\\KeyboardFlipShow") if IS_WIN else None


def signal_existing():
    if not IS_WIN:
        return
    ev = kernel32.OpenEventW(0x0002, False, "Local\\KeyboardFlipShow")  # EVENT_MODIFY_STATE
    if ev:
        kernel32.SetEvent(ev)
        kernel32.CloseHandle(ev)


def wait_event(handle, timeout_ms):
    return bool(handle) and kernel32.WaitForSingleObject(handle, timeout_ms) == 0
