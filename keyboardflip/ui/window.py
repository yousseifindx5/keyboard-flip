"""Main window (CustomTkinter): sidebar navigation, the pages, and the glue to the engine and popups."""
import os
import queue
import threading
import tkinter as tk
import traceback

import customtkinter as ctk

from .. import popups, widgets as W, winapi
from ..assets import ico_path, make_icon
from ..config import APP_NAME, CONFIG_DIR, save_config
from ..i18n import tr
from ..icons import nav_icon
from ..log import log_error
from .about import AboutPage
from .history import HistoryPage
from .keyboards import KeyboardsPage
from .rules import RulesPage
from .settings import SettingsPage
from .snippets import SnippetsPage

NAV = [("rules", "tab_rules"), ("keyboards", "tab_keyboards"), ("snippets", "tab_snippets"),
       ("history", "tab_history"), ("settings", "tab_settings"), ("about", "tab_about")]
POLL_MS = 40
WATCHDOG_TICKS = 100  # every 100 polls (4 s): restart the keyboard watchers if Windows dropped them


class MainWindow(RulesPage, KeyboardsPage, SnippetsPage, HistoryPage, SettingsPage, AboutPage, ctk.CTk):
    def __init__(self, cfg, engine, events, tray_refresh, tray_stop, start_hidden=False):
        st = cfg["settings"]
        self._appearance = W.apply_palette(st["theme"], st["accent"])
        ctk.set_appearance_mode(self._appearance)
        ctk.set_default_color_theme("blue")
        super().__init__(fg_color=W.BG)
        if start_hidden:
            self.withdraw()
        self.cfg, self.engine, self.events = cfg, engine, events
        self.tray_refresh, self.tray_stop = tray_refresh, tray_stop
        self._keep, self._images, self._rule_vars = [], [], []
        self._warned_hide = False
        self._ticks = 0
        self.settings_scroll = None
        self._editing = None        # snippet being edited (its index), -1 = a new one, None = none
        self.update_info = None     # (version, url) once a newer release is known
        self.update_status = ""
        self.current_page = "rules"
        self.status_text = tk.StringVar(self)
        self.enabled_var = tk.BooleanVar(self, value=st["enabled"])

        self.geometry("1120x720")
        self.minsize(1040, 640)
        self.protocol("WM_DELETE_WINDOW", self.hide_window)
        self._set_icon()
        self.build()
        self.after(POLL_MS, self._poll)
        if not st["onboarded"] and not start_hidden:
            self.after(700, self.show_tour)
        self.after(3000, self.auto_check_updates)

    def report_callback_exception(self, exc, val, tb):
        log_error("".join(traceback.format_exception(exc, val, tb)))  # Tk callbacks must never crash the app

    # ------------------------------------------------------------- window ops
    def _set_icon(self):
        try:
            path = ico_path()
            if not path:
                os.makedirs(CONFIG_DIR, exist_ok=True)
                path = os.path.join(CONFIG_DIR, "icon.ico")
                make_icon(256).save(path, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])

            def apply():
                try:
                    self.iconbitmap(path)
                    self.iconbitmap(default=path)  # popups and re-created windows use it too
                    winapi.set_window_icon(self, path)  # exact sizes: sharp in the title bar and taskbar
                except Exception:
                    pass
            for ms in (250, 800, 2000):  # CustomTkinter resets the icon after theme changes; set it again
                self.after(ms, apply)
            self._apply_icon = apply
        except Exception:
            pass

    def _windows_set_titlebar_color(self, color_mode):
        """CustomTkinter refreshes the title bar on theme changes and that resets the icon to a feather."""
        super()._windows_set_titlebar_color(color_mode)
        apply = getattr(self, "_apply_icon", None)
        if apply:
            apply()
            for ms in (1, 30, 120, 400):
                self.after(ms, apply)

    def show_window(self):
        self.deiconify()
        self.after(100, getattr(self, "_apply_icon", lambda: None))
        self.lift()
        self.attributes("-topmost", True)
        self.after(250, lambda: self.attributes("-topmost", False))
        self.focus_force()

    def hide_window(self):
        self.withdraw()
        if not self._warned_hide:
            self._warned_hide = True
            W.show_toast(self, tr("still_running"), True)

    def quit_app(self):
        try:
            self.tray_stop()
        except Exception:
            pass
        self.engine.stop()
        self.destroy()

    # ---------------------------------------------------------------- events
    def _poll(self):
        self._ticks += 1
        if self._ticks % WATCHDOG_TICKS == 0:
            try:
                self.engine.ensure_alive()
            except Exception:
                pass
        try:
            while True:
                kind, *args = self.events.get_nowait()
                if kind == "quit":
                    return self.quit_app()
                try:
                    self._handle(kind, args)
                except Exception:
                    log_error()
        except queue.Empty:
            pass
        self.after(POLL_MS, self._poll)

    def _handle(self, kind, args):
        if kind == "toast":
            if self.cfg["settings"]["notify"]:
                W.show_toast(self, *args)
        elif kind == "show":
            self.show_window()
        elif kind == "toggle":
            self.set_enabled(not self.cfg["settings"]["enabled"])
        elif kind == "autofix":
            self.set_auto_fix(not self.cfg["settings"]["auto_fix"], rebuild=True)
        elif kind == "clip":
            self.convert_clipboard(*args)
        elif kind == "history":
            if self.current_page == "history":
                self.refresh_history()
        elif kind == "preview":
            self._open_preview(*args)
        elif kind == "snippets":
            self._open_snippet_menu(*args)
        elif kind == "update":
            self._on_update(*args)

    def convert_clipboard(self, index):
        """Tray menu: convert the text on the clipboard with one of the conversions."""
        rules = self.cfg["rules"]
        if 0 <= index < len(rules):
            threading.Thread(target=self.engine.convert_clipboard, args=(rules[index],), daemon=True).start()

    # ----------------------------------------------------------------- layout
    def build(self, page=None):
        y = self._settings_y()
        for w in self.winfo_children():
            w.destroy()
        self._keep, self._images = [], []
        self.title(APP_NAME)
        rtl = W.rtl()
        side_col, main_col = (1, 0) if rtl else (0, 1)
        self.grid_columnconfigure(side_col, weight=0)
        self.grid_columnconfigure(main_col, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar(side_col)

        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=0, column=main_col, sticky="nsew")
        builders = {"rules": self._page_rules, "keyboards": self._page_keyboards,
                    "snippets": self._page_snippets, "history": self._page_history,
                    "settings": self._page_settings, "about": self._page_about}
        self.pages = {}
        for key, fn in builders.items():
            frame = ctk.CTkFrame(self.content, fg_color="transparent")
            fn(frame)
            self.pages[key] = frame
        self.show_page(page or self.current_page)
        self.refresh_status()
        if (page or self.current_page) == "settings":
            self._restore_y(y)
        self.after(50, getattr(self, "_apply_icon", lambda: None))

    def _build_sidebar(self, col=0):
        sb = ctk.CTkFrame(self, fg_color=W.SIDEBAR, corner_radius=0, width=236)
        sb.grid(row=0, column=col, sticky="nsew")
        sb.pack_propagate(False)
        ctk.CTkFrame(sb, width=1, fg_color=W.BORDER, corner_radius=0).pack(side=W.side("right"), fill="y")

        img = make_icon(96)
        logo = ctk.CTkImage(light_image=img, dark_image=img, size=(38, 38))
        self._images.append(logo)
        brand = ctk.CTkFrame(sb, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(26, 22))
        W.Label(brand, image=logo, text="").pack(side=W.side("left"))
        W.Label(brand, text="Keyboard\nFlip", font=W.F(15, "bold"), text_color=W.TEXT,
                justify=W.justify("left"), anchor=W.anchor("w")).pack(side=W.side("left"), padx=12)

        self.nav_buttons, self.nav_images = {}, {}
        for key, label in NAV:
            normal = ctk.CTkImage(light_image=nav_icon(key, (31, 41, 55, 255)),
                                  dark_image=nav_icon(key, (209, 213, 219, 255)), size=(20, 20))
            active = ctk.CTkImage(light_image=nav_icon(key, W.rgba(W.ACCENT_TEXT[0])),
                                  dark_image=nav_icon(key, W.rgba(W.ACCENT_TEXT[1])), size=(20, 20))
            self.nav_images[key] = (normal, active)
            b = W.button(sb, "  " + tr(label), lambda k=key: self.open_page(k), kind="nav", height=44)
            b.configure(anchor=W.anchor("w"), font=W.F(14, "bold"), image=normal, compound=W.side("left"))
            b.pack(fill="x", padx=14, pady=2)
            self.nav_buttons[key] = b

        status = W.card(sb)
        status.pack(side="bottom", fill="x", padx=14, pady=18)
        top = ctk.CTkFrame(status, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(14, 4))
        self.status_dot = W.Label(top, text="●", font=W.F(14), text_color=W.GREEN, width=16)
        self.status_dot.pack(side=W.side("left"))
        W.Label(top, text=tr("status_on"), font=W.F(13, "bold"), text_color=W.TEXT
                ).pack(side=W.side("left"), padx=W.pad(4, 0))
        W.switch(top, self.enabled_var, lambda: self.set_enabled(self.enabled_var.get())
                 ).pack(side=W.side("right"))
        W.Label(status, textvariable=self.status_text, font=W.F(12), text_color=W.MUTED,
                wraplength=170, justify=W.justify("left"), anchor=W.anchor("w")
                ).pack(fill="x", padx=16, pady=(0, 14))

    def show_page(self, key):
        self.current_page = key
        for frame in self.pages.values():
            frame.pack_forget()
        self.pages[key].pack(fill="both", expand=True, padx=32, pady=(28, 18))
        for k, b in self.nav_buttons.items():
            active = k == key
            b.configure(fg_color=W.ACCENT_SOFT if active else "transparent",
                        text_color=W.ACCENT_TEXT if active else W.TEXT,
                        image=self.nav_images[k][1 if active else 0])

    def open_page(self, key):
        """Show a page, rebuilding the ones whose content depends on other pages."""
        if key == "settings":
            for w in self.pages["settings"].winfo_children():
                w.destroy()
            self._page_settings(self.pages["settings"])
        elif key == "history":
            self.refresh_history()
        self.show_page(key)

    def _header(self, page, title, subtitle, right=None):
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x", pady=(0, 18))
        texts = ctk.CTkFrame(row, fg_color="transparent")
        texts.pack(side=W.side("left"), fill="x", expand=True)
        W.Label(texts, text=title, font=W.F(28, "bold"), text_color=W.TEXT, anchor=W.anchor("w")
                ).pack(anchor=W.anchor("w"))
        if subtitle:
            W.Label(texts, text=subtitle, font=W.F(13), text_color=W.MUTED, anchor=W.anchor("w"),
                    justify=W.justify("left"), wraplength=560).pack(anchor=W.anchor("w"), pady=(4, 0))
        if right:
            right(row)

    def _scroll(self, page):
        frame = W.ScrollFrame(page, fg_color="transparent", scrollbar_button_color=W.KEYCAP,
                              scrollbar_button_hover_color=W.KEYCAP_HOVER)
        frame.pack(fill="both", expand=True)
        return frame

    # ----------------------------------------------------------------- status
    def refresh_status(self):
        st = self.cfg["settings"]
        if not st["enabled"]:
            text, color = tr("st_paused"), W.AMBER
        elif self.engine.failed:
            text = tr("st_failed").format(keys=", ".join(W.pretty_hotkey(k) for k in self.engine.failed))
            color = W.DANGER
        else:
            text, color = tr("st_active").format(n=self.engine.active), W.GREEN
        self.status_text.set(text)
        try:
            self.status_dot.configure(text_color=color)
        except Exception:
            pass

    def flash(self, text):
        self.status_text.set(text)
        self.after(3000, self.refresh_status)

    def save(self):
        """Save the settings, and say so if that failed (disk full, no permission...)."""
        if save_config(self.cfg):
            return True
        self.flash(tr("save_failed"))
        return False

    def apply(self):
        self.engine.reload()
        self.refresh_status()
        self.tray_refresh()
        self.save()

    def set_enabled(self, value):
        self.cfg["settings"]["enabled"] = value
        self.enabled_var.set(value)
        self.apply()

    # ---------------------------------------------------------------- popups
    def _open_snippet_menu(self, hwnd):
        popups.SnippetMenu(self, self.cfg["snippets"], lambda text: self.engine.paste_snippet(hwnd, text))

    def _open_preview(self, message, result, decide):
        try:
            popups.PreviewPopup(self, message, result, decide)
        except Exception:
            log_error()
            decide(True)  # never block a conversion because the box failed

    def show_tour(self):
        rules = [r for r in self.cfg["rules"] if r.get("enabled", True)]
        key = rules[0]["hotkey"] if rules else "ctrl+alt+L"
        undo = self.cfg["settings"].get("undo_hotkey") or "ctrl+alt+Z"
        self.show_window()
        self.engine.practice = True
        popups.Tour(self, key, undo, self._tour_done)

    def _tour_done(self):
        self.engine.practice = False
        self.cfg["settings"]["onboarded"] = True
        self.save()
