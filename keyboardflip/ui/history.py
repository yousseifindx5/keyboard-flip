"""History page: your recent conversions (kept in memory only, never written to disk)."""
import time
import tkinter as tk

import customtkinter as ctk

from .. import widgets as W
from ..i18n import starts_ltr, tr


def short(text, n=140):
    text = text.replace("\r", " ").replace("\n", " ")
    return text if len(text) <= n else text[:n] + "…"


class HistoryPage:
    def _page_history(self, page):
        def right(row):
            W.button(row, tr("history_clear"), self.clear_history, "ghost", width=90, height=38
                     ).pack(side=W.side("right"))

        self._header(page, tr("tab_history"), tr("sub_history"), right)
        W.Label(page, text="🔒  " + tr("history_note"), font=W.F(12), text_color=W.MUTED,
                anchor=W.anchor("w")).pack(fill="x", pady=(0, 10))
        self.hist_frame = self._scroll(page)
        self.refresh_history()

    def refresh_history(self):
        for w in self.hist_frame.winfo_children():
            w.destroy()
        if not self.cfg["settings"]["history"]:
            W.Label(self.hist_frame, text=tr("history_off"), font=W.F(13), text_color=W.MUTED
                    ).pack(pady=40)
            return
        items = list(self.engine.history)
        if not items:
            empty = W.card(self.hist_frame)
            empty.pack(fill="x", pady=6)
            W.Label(empty, text="🕘", font=W.F(40), text_color=W.ACCENT_TEXT).pack(pady=(34, 4))
            W.Label(empty, text=tr("history_empty"), font=W.F(17, "bold"), text_color=W.TEXT).pack()
            W.Label(empty, text=tr("history_empty_d"), font=W.F(13), text_color=W.MUTED
                    ).pack(pady=(4, 34))
            return
        for item in items:
            c = W.card(self.hist_frame)
            c.pack(fill="x", pady=5)
            row = ctk.CTkFrame(c, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=12)
            buttons = ctk.CTkFrame(row, fg_color="transparent")
            buttons.pack(side=W.side("right"))
            W.button(buttons, tr("history_copy"), lambda t=item["after"]: self.copy_text(t), "ghost",
                     width=120, height=30).pack(side=W.side("left"))
            W.button(buttons, tr("history_copy_before"), lambda t=item["before"]: self.copy_text(t), "ghost",
                     width=120, height=30).pack(side=W.side("left"), padx=W.pad(6, 0))
            texts = ctk.CTkFrame(row, fg_color="transparent")
            texts.pack(side=W.side("left"), fill="x", expand=True)
            stamp = time.strftime("%d/%m/%Y  %I:%M:%S %p", time.localtime(item["time"]))  # 05/11/2026  12:02:11 AM
            W.Label(texts, text="%s   ·   %s" % (stamp, item["message"]), font=W.F(12, "bold"),
                    text_color=W.ACCENT_TEXT, anchor=W.anchor("w")).pack(anchor=W.anchor("w"))
            W.wrap_to(texts, W.Label(texts, text=short(item["before"]), font=W.F(13), text_color=W.MUTED,
                                     anchor=W.anchor("w"), justify=W.justify("left"), wraplength=480), 480
                      ).pack(anchor=W.anchor("w"))
            after = short(item["after"])
            # the arrow points into the text: a right-to-left line starts on the right
            arrow = "←" if W.rtl() and not starts_ltr(after) else "→"
            W.wrap_to(texts, W.Label(texts, text=arrow + "  " + after, font=W.F(14), text_color=W.TEXT,
                                     anchor=W.anchor("w"), justify=W.justify("left"), wraplength=480), 480
                      ).pack(anchor=W.anchor("w"))

    def clear_history(self):
        self.engine.clear_history()
        self.refresh_history()

    def copy_text(self, text):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update()
        except tk.TclError:
            return
        self.flash(tr("history_copied"))
