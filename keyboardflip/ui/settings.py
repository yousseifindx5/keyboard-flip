"""Settings page: general switches, typing (auto-fix), shortcuts, skipped programs, looks, updates, backup."""
import os
import tkinter as tk

import customtkinter as ctk

from .. import lexicon, widgets as W, winapi
from ..config import ACCENTS, DOUBLE_TAP_KEYS, THEMES, import_config, save_config
from ..i18n import UI_LANGUAGES, get_language, lang_name, set_language, tr
from ..layouts import LANGUAGES

BACKUP_NAME = "KeyboardFlip-settings.json"


class SettingsPage:
    # --------------------------------------------------------------- helpers
    def _section(self, parent, title):
        W.Label(parent, text=title.upper() if get_language() == "en" else title,
                font=W.F(11, "bold"), text_color=W.MUTED, anchor=W.anchor("w")
                ).pack(fill="x", padx=4, pady=(16, 6))
        c = W.card(parent)
        c.pack(fill="x")
        return c

    def _setting_row(self, parent, title, desc, build_right, last=False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=14)
        right = ctk.CTkFrame(row, fg_color="transparent")
        right.pack(side=W.side("right"))
        build_right(right)
        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side=W.side("left"), fill="x", expand=True)
        W.Label(left, text=title, font=W.F(14, "bold"), text_color=W.TEXT,
                anchor=W.anchor("w")).pack(anchor=W.anchor("w"))
        if desc:
            W.wrap_to(left, W.Label(left, text=desc, font=W.F(12), text_color=W.MUTED, anchor=W.anchor("w"),
                                    justify=W.justify("left"), wraplength=520), 520
                      ).pack(anchor=W.anchor("w"), pady=(2, 0))
        if not last:
            self._divider(parent)

    @staticmethod
    def _divider(parent):
        ctk.CTkFrame(parent, height=1, fg_color=W.BORDER).pack(fill="x", padx=20)

    def _note(self, parent, text, bold=False):
        return W.Label(parent, text=text, font=W.F(12, "bold" if bold else "normal"),
                       text_color=W.TEXT if bold else W.MUTED, anchor=W.anchor("w"),
                       justify=W.justify("left"), wraplength=640)

    def _settings_y(self):
        try:
            return self.settings_scroll._parent_canvas.yview()[0]
        except Exception:
            return 0.0

    def _restore_y(self, y):
        def go():
            try:
                self.settings_scroll._parent_canvas.yview_moveto(y)
            except Exception:
                pass
        self.after(30, go)
        self.after(120, go)

    def rebuild_settings(self):
        """Rebuild only the settings page and keep the scroll position (no jump to the top)."""
        y = self._settings_y()
        for w in self.pages["settings"].winfo_children():
            w.destroy()
        self._page_settings(self.pages["settings"])
        self._restore_y(y)

    # ------------------------------------------------------------------ page
    def _page_settings(self, page):
        self._header(page, tr("tab_settings"), tr("sub_settings"))
        scroll = self._scroll(page)
        self.settings_scroll = scroll
        st = self.cfg["settings"]

        def toggle_row(parent, title, desc, var, command, last=False):
            self._setting_row(parent, title, desc, lambda r: W.switch(r, var, command).pack(), last)

        def saver(key, var, after=None):
            def cb():
                st[key] = var.get()
                self.save()
                if after:
                    after()
            return cb

        def flag(key):
            var = tk.BooleanVar(self, value=st[key])
            self._keep.append(var)
            return var

        # General
        g = self._section(scroll, tr("sec_general"))
        auto_var = tk.BooleanVar(self, value=winapi.is_autostart())
        self._keep.append(auto_var)

        def on_auto():
            try:
                winapi.set_autostart(auto_var.get())
            except Exception:
                auto_var.set(not auto_var.get())
            st["autostart"] = auto_var.get()
            self.save()

        notify_v, last_v, prev_v, hist_v = flag("notify"), flag("convert_last_word"), flag("preview"), flag("history")
        toggle_row(g, tr("settings_enabled"), tr("settings_enabled_d"), self.enabled_var,
                   lambda: self.set_enabled(self.enabled_var.get()))
        toggle_row(g, tr("settings_autostart"), tr("settings_autostart_d"), auto_var, on_auto)
        toggle_row(g, tr("settings_notify"), tr("settings_notify_d"), notify_v, saver("notify", notify_v))
        toggle_row(g, tr("settings_lastword"), tr("settings_lastword_d"), last_v,
                   saver("convert_last_word", last_v))
        toggle_row(g, tr("settings_preview"), tr("settings_preview_d"), prev_v, saver("preview", prev_v))
        toggle_row(g, tr("settings_history"), tr("settings_history_d"), hist_v,
                   saver("history", hist_v, after=lambda: self.engine.history.clear() if not st["history"] else None),
                   last=True)

        # Typing
        t = self._section(scroll, tr("sec_typing"))
        fix_v = flag("auto_fix")
        toggle_row(t, tr("settings_autofix"), tr("settings_autofix_d"), fix_v,
                   lambda: self.set_auto_fix(fix_v.get()))
        self._autofix_info(t)
        switch_v = flag("switch_layout")
        toggle_row(t, tr("settings_switch"), tr("settings_switch_d"), switch_v,
                   saver("switch_layout", switch_v), last=True)

        # Shortcuts
        s = self._section(scroll, tr("sec_shortcuts"))

        def hotkey_row(title, desc, name, last=False, clearable=True, unique=True):
            def right(r):
                W.keycaps(r, st.get(name, "")).pack(side=W.side("left"), padx=W.pad(0, 10))
                W.button(r, tr("change"), lambda: self.record_setting_hotkey(name, unique), "ghost",
                         width=76).pack(side=W.side("left"))
                if clearable and st.get(name):
                    W.button(r, "✕", lambda: self.clear_setting_hotkey(name), "danger",
                             width=34).pack(side=W.side("left"), padx=W.pad(6, 0))
            self._setting_row(s, title, desc, right, last)

        hotkey_row(tr("undo_title"), tr("undo_desc"), "undo_hotkey")
        hotkey_row(tr("case_title"), tr("case_desc"), "case_hotkey")
        reselect_v = flag("case_reselect")
        toggle_row(s, tr("settings_reselect"), tr("settings_reselect_d"), reselect_v,
                   saver("case_reselect", reselect_v))
        hotkey_row(tr("snippets_title"), tr("snippets_desc"), "snippets_hotkey")

        # double-tap: which key, and which conversion it runs
        keys = list(DOUBLE_TAP_KEYS)
        key_names = {"off": tr("dtap_off"), "shift": tr("dtap_key_shift"), "ctrl": tr("dtap_key_ctrl")}
        rule_labels = ["%d.  %s → %s" % (i + 1, lang_name(r["src"]), lang_name(r["dst"]))
                       for i, r in enumerate(self.cfg["rules"])]

        def dtap_key(display):
            st["double_tap_key"] = next(k for k in keys if key_names[k] == display)
            self.apply()

        def dtap_rule(display):
            if display in rule_labels:
                st["double_tap_rule"] = rule_labels.index(display)
                self.apply()

        def dtap_right(r):
            m1 = W.dropdown(r, [key_names[k] for k in keys], dtap_key, width=150)
            m1.set(key_names[st["double_tap_key"]])
            m1.pack(side=W.side("left"))
            m2 = W.dropdown(r, rule_labels or ["—"], dtap_rule, width=190)
            index = st["double_tap_rule"]
            m2.set(rule_labels[index] if 0 <= index < len(rule_labels) else (rule_labels or ["—"])[0])
            m2.pack(side=W.side("left"), padx=W.pad(8, 0))

        self._setting_row(s, tr("dtap_title"), tr("dtap_desc"), dtap_right, last=True)

        # Excluded programs
        x = self._section(scroll, tr("sec_excluded"))
        box = ctk.CTkFrame(x, fg_color="transparent")
        box.pack(fill="x", padx=20, pady=16)
        W.Label(box, text=tr("excluded_title"), font=W.F(14, "bold"), text_color=W.TEXT,
                anchor=W.anchor("w")).pack(anchor=W.anchor("w"))
        W.wrap_to(box, W.Label(box, text=tr("excluded_hint"), font=W.F(12), text_color=W.MUTED,
                               anchor=W.anchor("w"), justify=W.justify("left"), wraplength=640), 640
                  ).pack(anchor=W.anchor("w"), pady=(3, 12))
        self.chips = ctk.CTkFrame(box, fg_color="transparent")
        self.chips.pack(fill="x")
        self.render_excluded()
        entry_row = ctk.CTkFrame(box, fg_color="transparent")
        entry_row.pack(fill="x", pady=(12, 0))
        self.ex_entry = ctk.CTkEntry(entry_row, placeholder_text=tr("excluded_ph"), height=36,
                                     corner_radius=10, border_width=0, fg_color=W.KEYCAP,
                                     text_color=W.TEXT, font=W.F(13))
        self.ex_entry.pack(side=W.side("left"), fill="x", expand=True)
        self.ex_entry.bind("<Return>", lambda e: self.add_excluded_from_entry())
        W.button(entry_row, tr("add"), self.add_excluded_from_entry, "primary", width=80
                 ).pack(side=W.side("left"), padx=8)
        W.button(entry_row, tr("browse"), self.browse_app, "ghost", width=120).pack(side=W.side("left"))

        # Appearance
        a = self._section(scroll, tr("sec_appearance"))
        theme_names = {t: tr("theme_" + t) for t in THEMES}
        accent_names = {c: tr("accent_" + c) for c in ACCENTS}

        def lang_right(r):
            m = W.dropdown(r, list(UI_LANGUAGES.values()), self.change_ui_language, width=150)
            m.set(UI_LANGUAGES[get_language()])
            m.pack()

        def theme_right(r):
            m = W.dropdown(r, list(theme_names.values()), self.change_theme, width=150)
            m.set(theme_names[st["theme"]])
            m.pack()

        def accent_right(r):
            m = W.dropdown(r, list(accent_names.values()), self.change_accent, width=150)
            m.set(accent_names[st["accent"]])
            m.pack()

        self._setting_row(a, tr("settings_ui_lang"), None, lang_right)
        self._setting_row(a, tr("settings_theme"), None, theme_right)
        self._setting_row(a, tr("settings_accent"), None, accent_right, last=True)

        # Updates
        u = self._section(scroll, tr("sec_updates"))
        upd_v = flag("check_updates")

        def on_upd():
            st["check_updates"] = upd_v.get()
            self.save()
            if upd_v.get():
                self.check_updates()

        toggle_row(u, tr("settings_updates"), tr("settings_updates_d"), upd_v, on_upd, last=True)

        # Backup
        b = self._section(scroll, tr("sec_backup"))

        def backup_right(r):
            W.button(r, tr("backup_export"), self.export_settings, "ghost", width=110).pack(side=W.side("left"))
            W.button(r, tr("backup_import"), self.import_settings, "ghost", width=110
                     ).pack(side=W.side("left"), padx=W.pad(8, 0))

        self._setting_row(b, tr("backup_title"), tr("backup_desc"), backup_right, last=True)

    # --------------------------------------------------------------- typing
    def _autofix_languages(self):
        """Languages auto-fix works between: installed in Windows, switched on here, with a word list.
        Empty unless at least two alphabets are among them (it never swaps English and German)."""
        try:
            installed = self.engine.typing.installed()
        except Exception:
            installed = {}
        codes = [c for c in installed if c in self.cfg["languages"] and c in lexicon.CODES]
        return codes if len({LANGUAGES[c]["script"] for c in codes}) >= 2 else []

    def _autofix_info(self, parent):
        st = self.cfg["settings"]
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.pack(fill="x", padx=20, pady=(0, 14))
        codes = self._autofix_languages()
        lines = [tr("autofix_langs").format(langs=", ".join(lang_name(c) for c in codes)) if codes
                 else tr("autofix_langs_none"), "🔒  " + tr("autofix_privacy")]
        if st.get("undo_hotkey"):
            lines.append(tr("autofix_undo_hint").format(key=W.pretty_hotkey(st["undo_hotkey"])))
        for line in lines:
            W.wrap_to(box, self._note(box, line), 640).pack(anchor=W.anchor("w"), pady=1)
        ignored = st.get("auto_fix_ignore", [])
        if ignored:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", pady=(8, 0))
            self._note(row, tr("autofix_ignored").format(n=len(ignored)), bold=True).pack(side=W.side("left"))
            W.button(row, tr("autofix_clear"), self.clear_auto_fix_ignore, "ghost", width=110, height=30
                     ).pack(side=W.side("left"), padx=W.pad(12, 0))
        self._divider(parent)

    def set_auto_fix(self, value, rebuild=False):
        self.cfg["settings"]["auto_fix"] = bool(value)
        self.apply()  # starts or stops the typing watcher and updates the tray menu
        if rebuild and self.current_page == "settings":
            self.after(1, self.rebuild_settings)

    def clear_auto_fix_ignore(self):
        self.cfg["settings"]["auto_fix_ignore"] = []
        self.save()
        self.after(1, self.rebuild_settings)

    # ------------------------------------------------------ skipped programs
    def render_excluded(self):
        for w in self.chips.winfo_children():
            w.destroy()
        apps = self.cfg["settings"]["excluded_apps"]
        if not apps:
            W.Label(self.chips, text=tr("no_excluded"), font=W.F(12), text_color=W.MUTED
                    ).pack(anchor=W.anchor("w"))
            return
        self.chips.grid_columnconfigure((0, 1, 2), weight=1, uniform="chips")
        for i, name in enumerate(apps):
            chip = ctk.CTkFrame(self.chips, fg_color=W.KEYCAP, corner_radius=9)
            chip.grid(row=i // 3, column=i % 3, sticky="ew", padx=4, pady=4)
            W.Label(chip, text=name, font=W.F(12, "bold"), text_color=W.TEXT, anchor=W.anchor("w")
                    ).pack(side=W.side("left"), padx=W.pad(12, 2), pady=5, fill="x", expand=True)
            ctk.CTkButton(chip, text="✕", width=24, height=24, corner_radius=8, fg_color="transparent",
                          hover_color=W.DANGER_SOFT, text_color=W.DANGER, font=W.F(12, "bold"),
                          command=lambda n=name: self.remove_excluded(n)
                          ).pack(side=W.side("left"), padx=W.pad(0, 4))

    def add_excluded(self, name):
        name = name.strip().lower()
        if not name:
            return
        if not name.endswith(".exe"):
            name += ".exe"
        apps = self.cfg["settings"]["excluded_apps"]
        if name not in apps:
            apps.append(name)
            self.save()
        self.render_excluded()

    def add_excluded_from_entry(self):
        self.add_excluded(self.ex_entry.get())
        self.ex_entry.delete(0, "end")

    def remove_excluded(self, name):
        apps = self.cfg["settings"]["excluded_apps"]
        if name in apps:
            apps.remove(name)
            self.save()
        self.after(1, self.render_excluded)

    def browse_app(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=self, title=tr("browse_title"),
                                          filetypes=[("Programs", "*.exe"), ("*", "*.*")])
        if path:
            self.add_excluded(os.path.basename(path))

    # -------------------------------------------------------------- shortcuts
    def record_setting_hotkey(self, name, unique=True):
        self.engine.suspend()

        def done(hotkey):
            if hotkey:
                self.cfg["settings"][name] = hotkey
            self.apply()
            self.after(1, self.rebuild_settings)

        W.HotkeyDialog(self, self._used_hotkeys(skip_key=name) if unique else set(), done)

    def clear_setting_hotkey(self, name):
        self.cfg["settings"][name] = ""
        self.apply()
        self.after(1, self.rebuild_settings)

    # ------------------------------------------------------------------ looks
    def change_ui_language(self, display):
        code = next(c for c, n in UI_LANGUAGES.items() if n == display)
        self.cfg["settings"]["ui_language"] = code
        set_language(code)
        self.save()
        self.tray_refresh()
        self.after(1, lambda: self.build("settings"))

    def change_theme(self, display):
        names = {tr("theme_" + t): t for t in THEMES}
        self.cfg["settings"]["theme"] = names.get(display, "System")
        self.save()
        self.restyle("settings")

    def change_accent(self, display):
        names = {tr("accent_" + c): c for c in ACCENTS}
        self.cfg["settings"]["accent"] = names.get(display, "Blue")
        self.save()
        self.restyle("settings")

    def restyle(self, page):
        """Apply the chosen theme / accent colour: new palette, then rebuild every page."""
        st = self.cfg["settings"]
        mode = W.apply_palette(st["theme"], st["accent"])
        if mode != self._appearance:  # only a light/dark switch touches the title bar (and the icon)
            self._appearance = mode
            ctk.set_appearance_mode(mode)
        self.configure(fg_color=W.BG)
        self.after(1, lambda: self.build(page))

    # ----------------------------------------------------------------- backup
    def export_settings(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(parent=self, title=tr("backup_title"), defaultextension=".json",
                                            initialfile=BACKUP_NAME, filetypes=[("Keyboard Flip", "*.json")])
        if path:
            self.flash(tr("backup_saved") if save_config(self.cfg, path) else tr("save_failed"))

    def import_settings(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=self, title=tr("backup_title"),
                                          filetypes=[("Keyboard Flip", "*.json"), ("*", "*.*")])
        if not path:
            return
        try:
            loaded = import_config(path, self.cfg)
        except Exception:
            return self.flash(tr("backup_failed"))
        self.cfg.clear()           # in place: the engine and the tray menu share this dict
        self.cfg.update(loaded)
        set_language(self.cfg["settings"]["ui_language"])
        self.enabled_var.set(self.cfg["settings"]["enabled"])
        self.apply()
        self.restyle("settings")
        self.after(300, lambda: self.flash(tr("backup_loaded")))
