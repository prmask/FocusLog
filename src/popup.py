"""Screen 1 — Popup Window. Can be run standalone for testing."""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import customtkinter as ctk
from datetime import datetime, timedelta
from typing import Optional, Callable

import theme
import db

ctk.set_appearance_mode("dark")

INTERVALS = [15, 30, 60, 90]

ACTIVE_BTN   = {"fg_color": "#23423d", "text_color": "#8fe6d6",
                 "border_color": theme.ACCENT, "border_width": 1}
INACTIVE_BTN = {"fg_color": "transparent", "text_color": theme.TEXT_DIM,
                 "border_color": theme.BORDER, "border_width": 1}


def _fires_at(minutes: int) -> str:
    return (datetime.now() + timedelta(minutes=minutes)).strftime("%H:%M")


class PopupWindow(ctk.CTkToplevel):
    """
    Periodic check-in popup.
    on_log(task, category, project, duration) called on confirm.
    on_snooze() called on dismiss / ESC.
    """

    def __init__(
        self,
        master=None,
        default_interval: int = 30,
        on_log: Optional[Callable] = None,
        on_snooze: Optional[Callable] = None,
    ):
        super().__init__(master)
        self._on_log    = on_log
        self._on_snooze = on_snooze
        self._selected_interval = ctk.IntVar(value=default_interval)

        self.title("FocusLog")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.configure(fg_color=theme.BG_APP)
        self.overrideredirect(True)

        self._build_ui()
        self._center()
        self.bind("<Escape>", lambda e: self._snooze())
        self.after(50, self._focus_entry)

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build_ui(self):
        outer = ctk.CTkFrame(
            self,
            fg_color=theme.BG_PANEL,
            border_color=theme.BORDER,
            border_width=1,
            corner_radius=14,
        )
        outer.pack(fill="both", expand=True)

        pad = {"padx": 22}

        # ── Title row ─────────────────────────────────────────────────────────
        title_row = ctk.CTkFrame(outer, fg_color="transparent", height=1)
        title_row.pack(fill="x", pady=(20, 0), **pad)

        ctk.CTkLabel(
            title_row,
            text="What are you working on?",
            font=(theme.FONT_UI, 17, "bold"),
            text_color=theme.TEXT,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            title_row,
            text="×",
            width=26, height=26,
            corner_radius=6,
            fg_color="transparent",
            border_color=theme.BORDER,
            border_width=1,
            text_color=theme.TEXT_GHOST,
            hover_color=theme.BG_INPUT,
            font=(theme.FONT_UI, 14),
            command=self._snooze,
        ).pack(side="right")

        # ── Task entry (single-line) ───────────────────────────────────────────
        self._entry = ctk.CTkEntry(
            outer,
            placeholder_text="Describe your task...",
            placeholder_text_color=theme.TEXT_GHOST,
            font=(theme.FONT_UI, 15),
            fg_color=theme.BG_INPUT,
            border_color=theme.BORDER,
            border_width=1,
            text_color=theme.TEXT,
            corner_radius=9,
            height=52,
        )
        self._entry.pack(fill="x", pady=(16, 0), **pad)
        self._entry.bind("<Return>", lambda e: self._log())

        # ── Category + Project dropdowns ───────────────────────────────────────
        dropdowns = ctk.CTkFrame(outer, fg_color="transparent", height=1)
        dropdowns.pack(fill="x", pady=(16, 0), **pad)
        dropdowns.grid_columnconfigure((0, 1), weight=1, uniform="col")

        self._build_labeled_menu(dropdowns, col=0, label="CATEGORY",
                                  values=theme.CATEGORIES, attr="_cat_var")
        self._build_labeled_menu(dropdowns, col=1, label="PROJECT",
                                  values=db.get_active_projects() or theme.PROJECTS,
                                  attr="_proj_var")

        # ── Next check-in label row ────────────────────────────────────────────
        checkin_row = ctk.CTkFrame(outer, fg_color="transparent", height=1)
        checkin_row.pack(fill="x", pady=(18, 0), **pad)

        ctk.CTkLabel(
            checkin_row,
            text="NEXT CHECK-IN",
            font=(theme.FONT_MONO, 10),
            text_color=theme.TEXT_FAINT,
        ).pack(side="left")

        self._fires_label = ctk.CTkLabel(
            checkin_row,
            text=f"fires at {_fires_at(self._selected_interval.get())}",
            font=(theme.FONT_MONO, 11),
            text_color=theme.ACCENT,
        )
        self._fires_label.pack(side="right")

        # ── Interval buttons (equal-width grid) ───────────────────────────────
        btn_row = ctk.CTkFrame(outer, fg_color="transparent", height=1)
        btn_row.pack(fill="x", pady=(8, 0), **pad)
        btn_row.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self._interval_buttons: dict[int, ctk.CTkButton] = {}
        for i, minutes in enumerate(INTERVALS):
            btn = ctk.CTkButton(
                btn_row,
                text=f"{minutes}m",
                height=38,
                corner_radius=9,
                font=(theme.FONT_MONO, 12, "bold"),
                command=lambda m=minutes: self._select_interval(m),
                **INACTIVE_BTN,
            )
            btn.grid(row=0, column=i, padx=(0, 7) if i < 3 else 0, sticky="ew")
            self._interval_buttons[minutes] = btn

        self._select_interval(self._selected_interval.get(), init=True)

        # ── Log It ────────────────────────────────────────────────────────────
        ctk.CTkButton(
            outer,
            text="Log It",
            height=46,
            corner_radius=9,
            fg_color=theme.ACCENT,
            text_color=theme.ACCENT_INK,
            hover_color="#2ec0ae",
            font=(theme.FONT_UI, 15, "bold"),
            command=self._log,
        ).pack(fill="x", pady=(20, 0), **pad)

        # ── Same as Last ──────────────────────────────────────────────────────
        ctk.CTkButton(
            outer,
            text="Same as Last",
            height=44,
            corner_radius=9,
            fg_color="transparent",
            border_color=theme.BORDER,
            border_width=1,
            text_color=theme.TEXT_DIM,
            hover_color=theme.BG_INPUT,
            font=(theme.FONT_UI, 14),
            command=self._same_as_last,
        ).pack(fill="x", pady=(9, 0), **pad)

        # ── Divider + footer ──────────────────────────────────────────────────
        div = ctk.CTkFrame(outer, fg_color=theme.BORDER_SOFT, height=1, corner_radius=0)
        div.pack(fill="x", padx=22, pady=(18, 0))
        div.pack_propagate(False)

        self._build_footer(outer)

    def _build_labeled_menu(self, parent, col, label, values, attr):
        frame = ctk.CTkFrame(parent, fg_color="transparent", height=1)
        frame.grid(row=0, column=col, sticky="ew",
                   padx=(0, 10) if col == 0 else (0, 0))

        ctk.CTkLabel(
            frame,
            text=label,
            font=(theme.FONT_MONO, 10),
            text_color=theme.TEXT_FAINT,
            anchor="w",
        ).pack(anchor="w", pady=(0, 5))

        border = ctk.CTkFrame(frame, fg_color=theme.BORDER, corner_radius=9)
        border.pack(fill="x")

        var = ctk.StringVar(value=values[0])
        menu = ctk.CTkOptionMenu(
            border,
            values=values,
            variable=var,
            fg_color=theme.BG_INPUT,
            button_color=theme.BG_INPUT,
            button_hover_color=theme.BORDER,
            dropdown_fg_color=theme.BG_PANEL,
            dropdown_hover_color=theme.BG_INPUT,
            text_color=theme.TEXT,
            dropdown_text_color=theme.TEXT,
            font=(theme.FONT_UI, 13),
            corner_radius=8,
            dynamic_resizing=False,
        )
        menu.pack(fill="x", padx=1, pady=1)
        setattr(self, attr, var)

    def _build_footer(self, parent):
        last = db.get_last_log()
        footer = ctk.CTkFrame(parent, fg_color="transparent", height=1)
        footer.pack(fill="x", padx=22, pady=(10, 20))

        if last:
            ts_str   = datetime.fromisoformat(last["ts"]).strftime("%I:%M%p").lower()
            proj_str = last["project"] or "—"
            task_str = (last["task"] or "")[:36]

            ctk.CTkLabel(footer, text="Last: ",
                         font=(theme.FONT_UI, 12),
                         text_color=theme.TEXT_FAINT).pack(side="left")
            ctk.CTkLabel(footer, text=task_str,
                         font=(theme.FONT_UI, 12, "bold"),
                         text_color=theme.TEXT_DIM).pack(side="left")
            ctk.CTkLabel(footer, text=f"  ·  {proj_str}  ·  {ts_str}",
                         font=(theme.FONT_UI, 12),
                         text_color=theme.TEXT_FAINT).pack(side="left")
        else:
            ctk.CTkLabel(footer, text="No previous log yet",
                         font=(theme.FONT_UI, 12),
                         text_color=theme.TEXT_FAINT).pack(side="left")

    # ── Interactions ──────────────────────────────────────────────────────────

    def _select_interval(self, minutes: int, init=False):
        self._selected_interval.set(minutes)
        for m, btn in self._interval_buttons.items():
            btn.configure(**(ACTIVE_BTN if m == minutes else INACTIVE_BTN))
        if not init:
            self._fires_label.configure(text=f"fires at {_fires_at(minutes)}")

    def _log(self):
        task = self._entry.get().strip()
        if not task:
            self._entry.configure(border_color=theme.DANGER)
            self.after(600, lambda: self._entry.configure(border_color=theme.BORDER))
            return
        self._commit(task, self._cat_var.get(), self._proj_var.get())

    def _same_as_last(self):
        last = db.get_last_log()
        if last:
            self._commit(last["task"], last["category"], last["project"] or "")
        else:
            self._log()

    def _commit(self, task, category, project):
        duration = self._selected_interval.get()
        ts = datetime.now().isoformat(timespec="seconds")
        db.insert_log(ts, task, category, project, duration, was_prompt=1)
        db.set_meta("last_task", f"{task}|{category}|{project}|{ts}")
        if self._on_log:
            self._on_log(task, category, project, duration)
        self.destroy()

    def _snooze(self):
        if self._on_snooze:
            self._on_snooze()
        self.destroy()

    def _focus_entry(self):
        self._entry.focus_set()

    def _center(self):
        self.update_idletasks()
        w, h = 420, 490
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")


# ── Standalone runner ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    db.init_db()
    root = ctk.CTk()
    root.withdraw()
    popup = PopupWindow(master=root, default_interval=30)
    popup.protocol("WM_DELETE_WINDOW", root.quit)
    popup.bind("<Destroy>", lambda e: root.quit() if e.widget is popup else None)
    root.mainloop()
