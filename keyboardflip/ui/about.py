"""About page, plus the optional update check."""
import os
import threading
import time
import webbrowser

import customtkinter as ctk

from .. import updates, widgets as W
from ..assets import make_icon
from ..config import APP_NAME, CONFIG_DIR, ISSUES_URL, PORTABLE, RELEASES_URL, VERSION
from ..i18n import tr

DAY = 86400


class AboutPage:
    def _page_about(self, page):
        self._header(page, tr("tab_about"), "")
        c = W.card(page)
        c.pack(fill="x")
        img = make_icon(192)
        big = ctk.CTkImage(light_image=img, dark_image=img, size=(96, 96))
        self._images.append(big)
        W.Label(c, image=big, text="").pack(pady=(34, 10))
        W.Label(c, text=APP_NAME, font=W.F(26, "bold"), text_color=W.TEXT).pack()
        W.Label(c, text="v" + VERSION, font=W.F(13), text_color=W.MUTED).pack(pady=(2, 14))
        W.Label(c, text=tr("about_text"), font=W.F(14), text_color=W.TEXT, justify="center").pack()
        if PORTABLE:
            W.Label(c, text=tr("portable_note"), font=W.F(12), text_color=W.MUTED).pack(pady=(8, 0))
        self.update_label = W.Label(c, text=self.update_status, font=W.F(13, "bold"),
                                    text_color=W.ACCENT_TEXT, wraplength=520)
        self.update_label.pack(pady=(16, 0))

        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(pady=(14, 6))
        if self.update_info:
            W.button(row, tr("download"), lambda: webbrowser.open(self.update_info[1] or RELEASES_URL),
                     "primary", width=130, height=38).pack(side=W.side("left"), padx=4)
        W.button(row, tr("check_now"), lambda: self.check_updates(manual=True), "ghost", width=130,
                 height=38).pack(side=W.side("left"), padx=4)
        W.button(row, tr("tour_again"), self.show_tour, "ghost", width=190, height=38
                 ).pack(side=W.side("left"), padx=4)
        row2 = ctk.CTkFrame(c, fg_color="transparent")
        row2.pack(pady=(0, 34))
        W.button(row2, tr("open_folder"), self.open_folder, "ghost", width=190, height=38
                 ).pack(side=W.side("left"), padx=4)
        W.button(row2, tr("report_problem"), lambda: webbrowser.open(ISSUES_URL), "ghost", width=190,
                 height=38).pack(side=W.side("left"), padx=4)

    def open_folder(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            os.startfile(CONFIG_DIR)
        except Exception:
            pass

    # ---------------------------------------------------------------- updates
    def auto_check_updates(self):
        st = self.cfg["settings"]
        if st["check_updates"] and time.time() - st["last_update_check"] > DAY:
            self.check_updates()

    def check_updates(self, manual=False):
        self.update_status = tr("update_checking")
        self._show_update_status()
        threading.Thread(target=lambda: self.events.put(("update", updates.check_latest(), manual)),
                         daemon=True).start()

    def _show_update_status(self):
        try:
            self.update_label.configure(text=self.update_status)
        except Exception:
            pass

    def _on_update(self, info, manual):
        self.cfg["settings"]["last_update_check"] = time.time()
        self.save()
        if info is None:
            self.update_status = tr("update_failed") if manual else ""
        elif updates.is_newer(info[0]):
            self.update_info = info
            self.update_status = tr("update_available").format(v=info[0])
            W.show_toast(self, self.update_status, True)
            self.after(1, lambda: self.build(self.current_page))
        else:
            ahead = updates.is_newer(VERSION, info[0])
            self.update_status = (tr("update_ahead") if ahead else tr("update_latest")) if manual else ""
        self._show_update_status()
