"""Screen 4 — Delete Raw Data confirmation dialog. Can be run standalone for testing."""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from datetime import date, timedelta
from pathlib import Path
import tkinter as tk

import customtkinter as ctk

import db
import theme

ctk.set_appearance_mode("dark")

CARD_WIDTH = 380


class DeleteRawDataDialog(ctk.CTkToplevel):
    """
    Modal confirmation for permanently purging a week's raw data
    (logs, screenshots, window-title captures). `week_summaries` is never
    touched — the permanent report/stats survive.

    master     : the window this dialog is modal over (e.g. WeeklyReviewWindow)
    week       : int  ISO week number (e.g. 26)
    counts     : dict {"logs": 42, "screenshots": 14, "captures": 38}
    on_confirm : callable() -> None, invoked AFTER a successful purge
    wk_start / wk_end : date bounds for the `logs` table delete (it has no
        `week` column). Must match the predicate the caller used to compute
        `counts["logs"]`, or the dialog will delete a different set of rows
        than it just told the user about. Defaults to the Mon–Sun range of
        `week` in the current year, for standalone testing only.
    """

    def __init__(self, master, week, counts, on_confirm,
                 wk_start=None, wk_end=None, *args, **kwargs):
        super().__init__(master, *args, **kwargs)
        self._week       = week
        self._counts     = counts
        self._on_confirm = on_confirm
        if wk_start is None or wk_end is None:
            jan4 = date(date.today().year, 1, 4)
            wk_start = jan4 + timedelta(weeks=week - 1, days=-jan4.weekday())
            wk_end   = wk_start + timedelta(days=6)
        self._wk_start = wk_start
        self._wk_end   = wk_end
        self._deleting = False
        self._err_label = None

        self.overrideredirect(True)
        self.configure(fg_color=theme.BG_PANEL)
        self.resizable(False, False)
        self.attributes("-topmost", True)

        self._build_scrim(master)
        self._build_card()

        self.update_idletasks()
        self._center(master)

        self.grab_set()
        self.bind("<Escape>", lambda e: self._cancel())
        self.after(80, lambda: self._cancel_btn.focus_set())
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    # ── Scrim (dimmed backdrop) ───────────────────────────────────────────

    def _build_scrim(self, master):
        master.update_idletasks()
        self._scrim = tk.Toplevel(master)
        self._scrim.overrideredirect(True)
        self._scrim.configure(bg="#0f1012")
        try:
            self._scrim.wm_attributes("-alpha", 0.72)
        except Exception:
            pass
        self._scrim.geometry(
            f"{master.winfo_width()}x{master.winfo_height()}"
            f"+{master.winfo_rootx()}+{master.winfo_rooty()}"
        )
        self._scrim.lift()
        self._scrim.bind("<Button-1>", lambda e: self._cancel())

    def _center(self, master):
        cw = max(self.winfo_reqwidth(), CARD_WIDTH)
        ch = max(self.winfo_reqheight(), 260)
        px, py = master.winfo_rootx(), master.winfo_rooty()
        pw, ph = master.winfo_width(), master.winfo_height()
        self.geometry(f"{cw}x{ch}+{px + (pw - cw) // 2}+{py + (ph - ch) // 2}")
        self.lift()

    # ── Card layout ────────────────────────────────────────────────────────

    def _build_card(self):
        card = ctk.CTkFrame(
            self, fg_color=theme.BG_PANEL,
            border_color=theme.BORDER, border_width=1,
            corner_radius=14,
        )
        card.pack(fill="both", expand=True)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=24)
        self._inner = inner

        # ── Header: warning tile + title/body ────────────────────────────
        header = ctk.CTkFrame(inner, fg_color="transparent")
        header.pack(fill="x", pady=(0, 16))

        tile = ctk.CTkFrame(header, fg_color=theme.AMBER_TILE_BG,
                             corner_radius=10, width=38, height=38)
        tile.pack(side="left", anchor="n", padx=(0, 14))
        tile.pack_propagate(False)
        ctk.CTkLabel(tile, text="⚠️", font=(theme.FONT_UI, 20)).place(
            relx=0.5, rely=0.5, anchor="center"
        )

        text_col = ctk.CTkFrame(header, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True, pady=(2, 0))

        ctk.CTkLabel(
            text_col, text="Delete Raw Data?",
            font=(theme.FONT_UI, 17, "bold"),
            text_color=theme.TEXT, anchor="w",
        ).pack(anchor="w", pady=(0, 8))

        n_logs  = self._counts.get("logs", 0)
        n_shots = self._counts.get("screenshots", 0)
        n_caps  = self._counts.get("captures", 0)
        body_text = (
            f"This will permanently delete {n_logs} log "
            f"{'entry' if n_logs == 1 else 'entries'}, {n_shots} "
            f"screenshot{'s' if n_shots != 1 else ''}, and {n_caps} window "
            f"title capture{'s' if n_caps != 1 else ''} for Week {self._week}. "
            "Your report and summary stats are already saved and will not be "
            "affected."
        )
        ctk.CTkLabel(
            text_col, text=body_text,
            font=(theme.FONT_UI, 13), text_color=theme.TEXT_DIM,
            wraplength=250, justify="left", anchor="nw",
        ).pack(anchor="w")

        # ── Buttons ────────────────────────────────────────────────────────
        btn_stack = ctk.CTkFrame(inner, fg_color="transparent")
        btn_stack.pack(fill="x", pady=(20, 0))

        self._confirm_btn = ctk.CTkButton(
            btn_stack, text="Yes, Delete Everything",
            height=40, corner_radius=9,
            fg_color=theme.DANGER, hover_color="#c44230",
            text_color=theme.DANGER_TEXT,
            font=(theme.FONT_UI, 14, "bold"),
            command=self._confirm,
        )
        self._confirm_btn.pack(fill="x", pady=(0, 9))

        self._cancel_btn = ctk.CTkButton(
            btn_stack, text="Cancel",
            height=38, corner_radius=9,
            fg_color="transparent",
            border_color=theme.BORDER, border_width=1,
            text_color=theme.TEXT_DIM,
            hover_color=theme.BG_INPUT,
            font=(theme.FONT_UI, 13),
            command=self._cancel,
        )
        self._cancel_btn.pack(fill="x")

        ctk.CTkLabel(
            inner, text="This cannot be undone",
            font=(theme.FONT_UI, 11), text_color=theme.TEXT_GHOST,
        ).pack(pady=(13, 0))

    # ── Actions ────────────────────────────────────────────────────────────

    def _confirm(self):
        if self._deleting:
            return
        self._deleting = True
        self._confirm_btn.configure(state="disabled", text="Deleting…")
        self._cancel_btn.configure(state="disabled")
        if self._err_label:
            self._err_label.destroy()
            self._err_label = None

        try:
            paths = db.delete_week_raw_data(
                self._week, self._wk_start, self._wk_end
            )
            for p in paths:
                if p and os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
        except Exception as exc:
            self._show_error(str(exc))
            return

        on_confirm = self._on_confirm
        self._close()
        if on_confirm:
            on_confirm()

    def _show_error(self, msg):
        self._deleting = False
        self._confirm_btn.configure(state="normal", text="Yes, Delete Everything")
        self._cancel_btn.configure(state="normal")
        self._err_label = ctk.CTkLabel(
            self._inner, text=f"Error: {msg}",
            font=(theme.FONT_UI, 11), text_color=theme.DANGER,
            wraplength=CARD_WIDTH - 48, justify="left",
        )
        self._err_label.pack(pady=(8, 0))

    def _cancel(self):
        if self._deleting:
            return
        self._close()

    def _close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self._scrim.destroy()
        except Exception:
            pass
        self.destroy()


# ── Standalone runner ──────────────────────────────────────────────────────

if __name__ == "__main__":
    db.init_db()
    root = ctk.CTk()
    root.geometry("1020x700+200+80")
    root.configure(fg_color=theme.BG_APP)
    root.title("FocusLog — standalone host")

    def _on_confirm():
        print("Purge complete — on_confirm fired.")

    def _open():
        DeleteRawDataDialog(
            root,
            week=26,
            counts={"logs": 42, "screenshots": 14, "captures": 38},
            on_confirm=_on_confirm,
        )

    root.after(200, _open)
    root.mainloop()
