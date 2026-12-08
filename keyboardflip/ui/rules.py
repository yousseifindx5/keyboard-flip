"""Conversions page: the shortcuts and the languages each one converts between."""
import itertools
import tkinter as tk

import customtkinter as ctk

from .. import lexicon, widgets as W
from ..config import MAX_RULES
from ..i18n import lang_name, tr
from ..layouts import LANGUAGES
from ..winapi import normalize_hotkey


def can_go_both_ways(src, dst):
    """Different alphabets tell the direction by their letters; the same alphabet needs both word lists."""
    if LANGUAGES[src]["script"] != LANGUAGES[dst]["script"]:
        return True
    return src in lexicon.CODES and dst in lexicon.CODES


class RulesPage:
    def _page_rules(self, page):
        def right(row):
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.pack(side=W.side("right"))
            self.count_label = W.Label(box, text="", font=W.F(12), text_color=W.MUTED)
            self.count_label.pack(side=W.side("left"), padx=W.pad(0, 12))
            self.add_btn = W.button(box, tr("add_rule"), self.add_rule, "primary", width=170, height=38)
            self.add_btn.pack(side=W.side("left"))

        self._header(page, tr("tab_rules"), tr("sub_rules"), right)
        self.rules_frame = self._scroll(page)
        self.refresh_rules()

    def refresh_rules(self):
        for w in self.rules_frame.winfo_children():
            w.destroy()
        self._rule_vars = []
        rules = self.cfg["rules"]
        self.count_label.configure(text=tr("rules_count").format(n=len(rules), m=MAX_RULES))
        self.add_btn.configure(state="normal" if len(rules) < MAX_RULES else "disabled")

        if not rules:
            empty = W.card(self.rules_frame)
            empty.pack(fill="x", pady=6)
            W.Label(empty, text="⇄", font=W.F(40), text_color=W.ACCENT_TEXT).pack(pady=(34, 4))
            W.Label(empty, text=tr("no_rules_title"), font=W.F(17, "bold"), text_color=W.TEXT).pack()
            W.Label(empty, text=tr("no_rules_desc"), font=W.F(13), text_color=W.MUTED
                    ).pack(pady=(4, 34))
            return

        code_of = {lang_name(c): c for c in LANGUAGES}
        names = [lang_name(c) for c in self.cfg["languages"]]
        for idx, rule in enumerate(rules):
            c = W.card(self.rules_frame)
            c.pack(fill="x", pady=5)
            row = ctk.CTkFrame(c, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=14)

            W.button(row, "✕", lambda i=idx: self.delete_rule(i), "danger", width=34).pack(side=W.side("right"))

            if can_go_both_ways(rule["src"], rule["dst"]):
                both = tk.BooleanVar(self, value=rule["bidirectional"])
                self._rule_vars.append(both)
                ctk.CTkCheckBox(row, text=tr("both_ways"), variable=both, font=W.F(12), text_color=W.TEXT,
                                checkbox_width=20, checkbox_height=20, corner_radius=6, border_width=2,
                                fg_color=W.ACCENT, hover_color=W.ACCENT_HOVER, border_color=W.MUTED,
                                command=lambda i=idx, v=both: self.set_rule(i, bidirectional=v.get())
                                ).pack(side=W.side("right"), padx=14)
            else:
                W.Label(row, text=tr("same_alphabet"), font=W.F(12), text_color=W.MUTED
                        ).pack(side=W.side("right"), padx=14)

            on = tk.BooleanVar(self, value=rule["enabled"])
            self._rule_vars.append(on)
            W.switch(row, on, lambda i=idx, v=on: self.set_rule(i, enabled=v.get())
                     ).pack(side=W.side("left"), padx=W.pad(0, 14))

            src = W.dropdown(row, names, lambda n, i=idx: self.set_rule(i, src=code_of[n]))
            src.set(lang_name(rule["src"]))
            src.pack(side=W.side("left"))
            W.button(row, "⇄", lambda i=idx: self.swap_rule(i), "ghost", width=34, height=36
                     ).pack(side=W.side("left"), padx=8)
            dst = W.dropdown(row, names, lambda n, i=idx: self.set_rule(i, dst=code_of[n]))
            dst.set(lang_name(rule["dst"]))
            dst.pack(side=W.side("left"))

            W.keycaps(row, rule["hotkey"]).pack(side=W.side("left"), padx=W.pad(22, 8))
            W.button(row, tr("change"), lambda i=idx: self.record_hotkey(i), "ghost", width=76
                     ).pack(side=W.side("left"))

    def set_rule(self, idx, **changes):
        rule = self.cfg["rules"][idx]
        rule.update(changes)
        langs = self.cfg["languages"]
        if rule["src"] == rule["dst"]:
            if "src" in changes:
                rule["dst"] = next(c for c in langs if c != rule["src"])
            else:
                rule["src"] = next(c for c in langs if c != rule["dst"])
        if not can_go_both_ways(rule["src"], rule["dst"]):
            rule["bidirectional"] = False
        self.apply()
        if "src" in changes or "dst" in changes:
            self.after(1, self.refresh_rules)

    def swap_rule(self, idx):
        rule = self.cfg["rules"][idx]
        rule["src"], rule["dst"] = rule["dst"], rule["src"]
        self.apply()
        self.after(1, self.refresh_rules)

    def delete_rule(self, idx):
        del self.cfg["rules"][idx]
        self.apply()
        self.after(1, self.refresh_rules)

    def add_rule(self):
        rules = self.cfg["rules"]
        if len(rules) >= MAX_RULES:
            return self.flash(tr("max_rules").format(n=MAX_RULES))
        pairs = list(itertools.permutations(self.cfg["languages"], 2))
        used_pairs = {(r["src"], r["dst"]) for r in rules}
        src, dst = next((p for p in pairs if p not in used_pairs), pairs[0])
        used = self._used_hotkeys()
        hotkey = next((normalize_hotkey(h) for h in W.HOTKEY_CANDIDATES
                       if normalize_hotkey(h) not in used), "ctrl+alt+L")
        rules.append({"src": src, "dst": dst, "hotkey": hotkey, "enabled": True, "bidirectional": False})
        self.apply()
        self.refresh_rules()

    def _used_hotkeys(self, skip_rule=None, skip_key=None):
        """Shortcuts already taken by a conversion or by the undo / case / snippets keys."""
        used = {normalize_hotkey(r["hotkey"]) for i, r in enumerate(self.cfg["rules"]) if i != skip_rule}
        for name in ("undo_hotkey", "case_hotkey", "snippets_hotkey"):
            value = self.cfg["settings"].get(name, "")
            if value and name != skip_key:
                used.add(normalize_hotkey(value))
        return used

    def record_hotkey(self, idx):
        self.engine.suspend()  # otherwise Windows swallows the keys we want to record

        def done(hotkey):
            if hotkey:
                self.cfg["rules"][idx]["hotkey"] = hotkey
            self.apply()
            self.refresh_rules()

        W.HotkeyDialog(self, self._used_hotkeys(skip_rule=idx), done)
