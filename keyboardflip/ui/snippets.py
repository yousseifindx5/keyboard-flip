"""Snippets page: saved texts you paste from a small menu."""
import tkinter as tk

import customtkinter as ctk

from .. import widgets as W
from ..config import MAX_SNIPPETS, SNIPPET_TEXT_MAX, SNIPPET_TITLE_MAX
from ..i18n import tr


class SnippetsPage:
    def _page_snippets(self, page):
        def right(row):
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.pack(side=W.side("right"))
            self.snip_count = W.Label(box, text="", font=W.F(12), text_color=W.MUTED)
            self.snip_count.pack(side=W.side("left"), padx=W.pad(0, 12))
            self.snip_add = W.button(box, tr("add_snippet"), lambda: self.edit_snippet(-1), "primary",
                                     width=170, height=38)
            self.snip_add.pack(side=W.side("left"))

        self._header(page, tr("tab_snippets"), tr("sub_snippets"), right)
        key = W.pretty_hotkey(self.cfg["settings"].get("snippets_hotkey", ""))
        if key:
            W.Label(page, text=tr("snippets_hint").format(key=key), font=W.F(12), text_color=W.MUTED,
                    anchor=W.anchor("w")).pack(fill="x", pady=(0, 10))
        self.snip_frame = self._scroll(page)
        self.refresh_snippets()

    def refresh_snippets(self):
        for w in self.snip_frame.winfo_children():
            w.destroy()
        items = self.cfg["snippets"]
        self.snip_count.configure(text=tr("snippets_count").format(n=len(items), m=MAX_SNIPPETS))
        self.snip_add.configure(state="normal" if len(items) < MAX_SNIPPETS and self._editing is None
                                else "disabled")
        if self._editing is not None:
            self._snippet_form(self._editing)
        if not items and self._editing is None:
            empty = W.card(self.snip_frame)
            empty.pack(fill="x", pady=6)
            W.Label(empty, text="✎", font=W.F(40), text_color=W.ACCENT_TEXT).pack(pady=(34, 4))
            W.Label(empty, text=tr("no_snippets_title"), font=W.F(17, "bold"), text_color=W.TEXT).pack()
            W.Label(empty, text=tr("no_snippets_desc"), font=W.F(13), text_color=W.MUTED,
                    wraplength=520).pack(pady=(4, 34))
            return
        for i, item in enumerate(items):
            if i == self._editing:
                continue
            c = W.card(self.snip_frame)
            c.pack(fill="x", pady=5)
            row = ctk.CTkFrame(c, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=12)
            W.button(row, "✕", lambda n=i: self.delete_snippet(n), "danger", width=34).pack(side=W.side("right"))
            W.button(row, tr("snippet_edit"), lambda n=i: self.edit_snippet(n), "ghost", width=76
                     ).pack(side=W.side("right"), padx=8)
            texts = ctk.CTkFrame(row, fg_color="transparent")
            texts.pack(side=W.side("left"), fill="x", expand=True)
            W.Label(texts, text="%d   %s" % (i + 1, item["title"]) if i < 9 else item["title"],
                    font=W.F(14, "bold"), text_color=W.TEXT, anchor=W.anchor("w")).pack(anchor=W.anchor("w"))
            preview = item["text"].replace("\r", " ").replace("\n", " ")
            W.wrap_to(texts, W.Label(texts, text=preview if len(preview) <= 90 else preview[:90] + "…",
                                     font=W.F(12), text_color=W.MUTED, anchor=W.anchor("w"),
                                     justify=W.justify("left"), wraplength=560), 560).pack(anchor=W.anchor("w"))

    def _snippet_form(self, index):
        snippets = self.cfg["snippets"]
        item = snippets[index] if 0 <= index < len(snippets) else {"title": "", "text": ""}
        c = W.card(self.snip_frame)
        c.pack(fill="x", pady=5)
        box = ctk.CTkFrame(c, fg_color="transparent")
        box.pack(fill="x", padx=18, pady=16)
        W.Label(box, text=tr("snippet_title"), font=W.F(12, "bold"), text_color=W.MUTED,
                anchor=W.anchor("w")).pack(anchor=W.anchor("w"))
        title = ctk.CTkEntry(box, placeholder_text=tr("snippet_ph_title"), height=36, corner_radius=10,
                             border_width=0, fg_color=W.KEYCAP, text_color=W.TEXT, font=W.F(13))
        title.pack(fill="x", pady=(4, 12))
        if item["title"]:
            title.insert(0, item["title"])
        W.Label(box, text=tr("snippet_text"), font=W.F(12, "bold"), text_color=W.MUTED,
                anchor=W.anchor("w")).pack(anchor=W.anchor("w"))
        text = ctk.CTkTextbox(box, height=96, corner_radius=10, border_width=0, fg_color=W.KEYCAP,
                              text_color=W.TEXT, font=W.F(13))
        text.pack(fill="x", pady=(4, 6))
        text.insert("1.0", item["text"])
        msg = tk.StringVar(self)
        self._keep.append(msg)
        W.Label(box, textvariable=msg, font=W.F(12), text_color=W.AMBER,
                anchor=W.anchor("w")).pack(anchor=W.anchor("w"))
        buttons = ctk.CTkFrame(box, fg_color="transparent")
        buttons.pack(fill="x", pady=(8, 0))

        def save():
            t, body = title.get().strip(), text.get("1.0", "end-1c")
            if not t or not body.strip():
                return msg.set(tr("snippet_need"))
            entry = {"title": t[:SNIPPET_TITLE_MAX], "text": body[:SNIPPET_TEXT_MAX]}
            if 0 <= index < len(snippets):
                snippets[index] = entry
            elif len(snippets) < MAX_SNIPPETS:
                snippets.append(entry)
            else:
                return msg.set(tr("snippet_max").format(n=MAX_SNIPPETS))
            self.save()
            self._editing = None
            self.after(1, self.refresh_snippets)

        def cancel():
            self._editing = None
            self.after(1, self.refresh_snippets)

        W.button(buttons, tr("snippet_save"), save, "primary", width=100, height=36).pack(side=W.side("left"))
        W.button(buttons, tr("snippet_cancel"), cancel, "ghost", width=100, height=36
                 ).pack(side=W.side("left"), padx=8)
        title.focus_set()

    def edit_snippet(self, index):
        self._editing = index
        self.refresh_snippets()

    def delete_snippet(self, index):
        if 0 <= index < len(self.cfg["snippets"]):
            del self.cfg["snippets"][index]
            self.save()
        self._editing = None
        self.after(1, self.refresh_snippets)
