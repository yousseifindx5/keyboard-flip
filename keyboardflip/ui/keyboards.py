"""Keyboards page: which languages are switched on, and the keyboard layout of each."""
import tkinter as tk

import customtkinter as ctk

from .. import widgets as W, winapi
from ..i18n import lang_name, tr
from ..layouts import LANGUAGES, LAYOUT_INFO, layout_available


class KeyboardsPage:
    def _page_keyboards(self, page):
        self._header(page, tr("tab_keyboards"), tr("sub_keyboards"))
        grid = self._scroll(page)
        grid.grid_columnconfigure((0, 1), weight=1, uniform="cols")
        in_windows = {winapi.hkl_language(h) for h in winapi.installed_layouts()}
        for i, code in enumerate(LANGUAGES):
            c = W.card(grid)
            c.grid(row=i // 2, column=(1 - i % 2) if W.rtl() else i % 2, sticky="nsew", padx=6, pady=6)
            top = ctk.CTkFrame(c, fg_color="transparent")
            top.pack(fill="x", padx=18, pady=(18, 10))
            W.Label(top, text=code.upper(), font=W.F(14, "bold"), text_color="white",
                    fg_color=W.BADGE[code], corner_radius=12, width=46, height=46).pack(side=W.side("left"))
            W.Label(top, text=lang_name(code), font=W.F(16, "bold"), text_color=W.TEXT
                    ).pack(side=W.side("left"), padx=W.pad(14, 8))
            if code in in_windows:  # its keyboard is installed in Windows (used for auto-fix and switching)
                W.Label(top, text=tr("installed_badge"), font=W.F(11, "bold"), text_color=W.ACCENT_TEXT,
                        fg_color=W.ACCENT_SOFT, corner_radius=8, height=22).pack(side=W.side("left"))
            var = tk.BooleanVar(self, value=code in self.cfg["languages"])
            self._keep.append(var)
            W.switch(top, var, lambda c=code, v=var: self.toggle_language(c, v)).pack(side=W.side("right"))

            bottom = ctk.CTkFrame(c, fg_color="transparent")
            bottom.pack(fill="x", padx=18, pady=(0, 18))
            W.Label(bottom, text=tr("layout"), font=W.F(12), text_color=W.MUTED, width=56,
                    anchor=W.anchor("w")).pack(side=W.side("left"))
            ids = LANGUAGES[code]["layouts"]
            menu = W.dropdown(bottom, [LAYOUT_INFO[i][0] for i in ids], None, width=250)
            menu.configure(command=lambda n, c=code, m=menu: self.set_layout(c, n, m))
            menu.set(LAYOUT_INFO[self.cfg["layouts"][code]][0])
            if len(ids) == 1:
                menu.configure(state="disabled")
            menu.pack(side=W.side("left"), fill="x", expand=True)

    def toggle_language(self, code, var):
        chosen = {c for c in LANGUAGES if c in self.cfg["languages"]}
        if var.get():
            chosen.add(code)
        else:
            chosen.discard(code)
        if len(chosen) < 2:
            var.set(True)
            return self.flash(tr("need_two_langs"))
        self.cfg["languages"] = [c for c in LANGUAGES if c in chosen]
        for rule in self.cfg["rules"]:
            if code not in self.cfg["languages"] and code in (rule["src"], rule["dst"]):
                rule["enabled"] = False
        self.apply()
        self.refresh_rules()

    def set_layout(self, code, display_name, menu):
        layout_id = next(i for i in LANGUAGES[code]["layouts"] if LAYOUT_INFO[i][0] == display_name)
        if not layout_available(layout_id):
            menu.set(LAYOUT_INFO[self.cfg["layouts"][code]][0])
            return self.flash(tr("layout_unavailable"))
        self.cfg["layouts"][code] = layout_id
        self.apply()
