"""The desktop app: tray icon, main window, single instance."""
import queue
import sys
import threading


def run(argv=None):
    argv = sys.argv if argv is None else argv
    if sys.platform != "win32":
        print("Keyboard Flip runs on Windows only. The converter itself works anywhere: kbflip --help")
        return

    import ctypes
    try:  # own identity, so the taskbar shows our logo and not python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KeyboardFlip.App")
    except Exception:
        pass

    from . import winapi
    mutex, already_running = winapi.acquire_single_instance()  # noqa: F841 (kept open while we run)
    if already_running:
        winapi.signal_existing()  # ask the running copy to show its window
        return
    show_event = winapi.create_show_event()

    import pystray

    from .assets import tray_icon_image
    from .config import APP_NAME, delete_history_file, load_config
    from .engine import Engine
    from .i18n import lang_name, set_language, tr
    from .ui import MainWindow

    delete_history_file()  # a history file left behind by a version before 1.2
    cfg = load_config()
    set_language(cfg["settings"]["ui_language"])
    events = queue.Queue()
    engine = Engine(cfg, lambda text, ok=True, where=None: events.put(("toast", text, ok, where)))
    engine.request = lambda *args: events.put(args)  # preview box, snippets menu, history refresh

    def send(*event):
        return lambda icon, item: events.put(event)

    def build_menu():
        rules = [pystray.MenuItem("%s → %s" % (lang_name(r["src"]), lang_name(r["dst"])), send("clip", i))
                 for i, r in enumerate(cfg["rules"])]
        items = [
            pystray.MenuItem(tr("tray_open"), send("show"), default=True),
            pystray.MenuItem(tr("tray_enabled"), send("toggle"), checked=lambda item: cfg["settings"]["enabled"]),
            pystray.MenuItem(tr("tray_autofix"), send("autofix"), checked=lambda item: cfg["settings"]["auto_fix"]),
        ]
        if rules:
            items.append(pystray.MenuItem(tr("tray_convert_clipboard"), pystray.Menu(*rules)))
        items += [pystray.Menu.SEPARATOR, pystray.MenuItem(tr("tray_quit"), send("quit"))]
        return pystray.Menu(*items)

    icon = pystray.Icon("KeyboardFlip", tray_icon_image(), APP_NAME, build_menu())

    def refresh_tray():
        icon.menu = build_menu()
        try:
            icon.update_menu()
        except Exception:
            pass

    window = MainWindow(cfg, engine, events, refresh_tray, icon.stop,
                        start_hidden="--minimized" in argv)
    icon.run_detached()

    stop = threading.Event()

    def watch_show_event():
        while not stop.is_set():
            if winapi.wait_event(show_event, 400):
                events.put(("show",))

    threading.Thread(target=watch_show_event, daemon=True).start()

    engine.reload()
    window.refresh_status()
    window.mainloop()
    stop.set()
    engine.stop()
    delete_history_file()


def main():
    try:
        run()
    except Exception:
        # The windowed exe has no console, so write the error to a file and tell the user.
        from .log import LOG_FILE, log_error
        log_error()
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0, "Keyboard Flip could not start.\n\nDetails were saved to:\n" + LOG_FILE, "Keyboard Flip", 0x10)
        except Exception:
            pass
