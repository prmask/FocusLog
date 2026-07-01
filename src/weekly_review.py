"""Screen 3 — Weekly Review Window.  Screen 4 — Delete Confirmation Dialog."""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import json
import re
import threading
from datetime import date, timedelta
from pathlib import Path

import customtkinter as ctk

import db
import theme
import config as cfg
from chart_style import make_dark_figure, style_axes, embed_figure
from delete_dialog import DeleteRawDataDialog

ctk.set_appearance_mode("dark")

WINDOW_W = 1020
WINDOW_H = 700

# ACCENT at ~60% opacity blended over BG_INPUT — used for "last week" ghost bar borders
_ACCENT_GHOST = "#2d8b81"
# Callout bg (teal-tinted dark) and border
_CALLOUT_BG     = "#15302c"
_CALLOUT_BORDER = "#1e5048"


# ── Data helpers ──────────────────────────────────────────────────────────────

def _week_range(offset_weeks: int = 0):
    today = date.today()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=offset_weeks)
    return start, start + timedelta(days=6)


def _get_logs(start, end):
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT * FROM logs WHERE date(ts) >= ? AND date(ts) <= ? ORDER BY ts",
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _get_raw_counts(start, end):
    iso_week = start.isocalendar()[1]
    conn = db.get_conn()
    n_logs   = conn.execute(
        "SELECT COUNT(*) FROM logs WHERE date(ts) >= ? AND date(ts) <= ?",
        (start.isoformat(), end.isoformat()),
    ).fetchone()[0]
    n_shots  = conn.execute(
        "SELECT COUNT(*) FROM screenshots WHERE week=?", (iso_week,)
    ).fetchone()[0]
    n_titles = conn.execute(
        "SELECT COUNT(*) FROM window_titles WHERE week=?", (iso_week,)
    ).fetchone()[0]
    conn.close()
    return n_logs, n_shots, n_titles


def _aggregate(logs):
    cat_min  = {}
    proj_min = {}
    total    = 0
    late     = 0
    for log in logs:
        dur  = log.get("duration", 0)
        cat  = log.get("category", "Unknown")
        proj = log.get("project") or ""
        cat_min[cat]  = cat_min.get(cat, 0)  + dur
        if proj:
            proj_min[proj] = proj_min.get(proj, 0) + dur
        total += dur
        if log.get("batch_late", 0):
            late += 1
    honesty = max(0.0, 1.0 - (late / len(logs) * 0.5 if logs else 0))
    return cat_min, proj_min, total, honesty


# ── WeeklyReviewWindow ────────────────────────────────────────────────────────

class WeeklyReviewWindow(ctk.CTkToplevel):

    def __init__(self, master=None):
        super().__init__(master)
        self.title("FocusLog — Weekly Review")
        self.configure(fg_color=theme.BG_APP)
        self.resizable(True, True)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(
            f"{WINDOW_W}x{WINDOW_H}+{(sw - WINDOW_W)//2}+{(sh - WINDOW_H)//2}"
        )
        self.minsize(WINDOW_W, WINDOW_H)

        # ── Data ──────────────────────────────────────────────────────────
        self._wk_start, self._wk_end     = _week_range(0)
        self._lw_start, self._lw_end     = _week_range(1)
        self._iso_week = self._wk_start.isocalendar()[1]
        self._year     = self._wk_start.year

        self._logs      = _get_logs(self._wk_start, self._wk_end)
        self._last_logs = _get_logs(self._lw_start, self._lw_end)
        self._raw_counts = _get_raw_counts(self._wk_start, self._wk_end)
        self._config = cfg.load()

        (self._cat_min, self._proj_min,
         self._total_min, self._honesty) = _aggregate(self._logs)
        (self._lcat_min, self._lproj_min,
         self._ltotal_min, _) = _aggregate(self._last_logs)

        # Report state (populated after Claude returns)
        self._report_md      = ""   # set by _render_report when API call completes
        self._honesty_pct    = int(self._honesty * 100)
        self._cat_table      = []
        self._proj_table     = []
        self._observations   = []
        self._recommendation = ""
        self._saved          = False

        # ── Build UI ──────────────────────────────────────────────────────
        self._build_header()
        ctk.CTkFrame(self, fg_color=theme.BORDER, height=1,
                     corner_radius=0).pack(fill="x")
        self._build_body()
        ctk.CTkFrame(self, fg_color=theme.BORDER, height=1,
                     corner_radius=0).pack(fill="x")
        self._build_bottom_bar()

        # Populate right panel immediately (uses our aggregated data, not Claude)
        self._build_right_panel()
        self.after(150, self._draw_donut)

        # Spinner in left panel; kick off API call
        self._show_spinner()
        threading.Thread(target=self._call_claude, daemon=True).start()

    # ── Header ────────────────────────────────────────────────────────────

    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color=theme.BG_PANEL,
                           corner_radius=0, height=52)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        inner = ctk.CTkFrame(hdr, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22)

        ctk.CTkLabel(
            inner,
            text=f"Weekly Review — Week {self._iso_week}",
            font=(theme.FONT_UI, 17, "bold"),
            text_color=theme.TEXT,
        ).pack(side="left", anchor="center")

        wk_txt = (
            f"{self._wk_start.strftime('%b')} {self._wk_start.day}"
            f"–{self._wk_end.day}"
        )
        ctk.CTkLabel(
            inner, text=wk_txt,
            font=(theme.FONT_MONO, 12),
            text_color=theme.TEXT_FAINT,
        ).pack(side="right", anchor="center")

    # ── Body (two columns) ────────────────────────────────────────────────

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color=theme.BG_APP)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(2, minsize=390, weight=0)
        body.grid_rowconfigure(0, weight=1)

        # Left: scrollable report panel
        left = ctk.CTkFrame(body, fg_color=theme.BG_APP)
        left.grid(row=0, column=0, sticky="nsew")
        self._report_scroll = ctk.CTkScrollableFrame(
            left, fg_color="transparent"
        )
        self._report_scroll.pack(fill="both", expand=True, padx=22, pady=18)

        # 1px vertical separator
        ctk.CTkFrame(body, fg_color=theme.BORDER, width=1,
                     corner_radius=0).grid(row=0, column=1, sticky="ns")

        # Right: charts panel
        self._charts_outer = ctk.CTkFrame(body, fg_color=theme.BG_APP)
        self._charts_outer.grid(row=0, column=2, sticky="nsew")

    # ── Left panel: spinner then report ───────────────────────────────────

    def _show_spinner(self):
        for w in self._report_scroll.winfo_children():
            w.destroy()

        ctk.CTkLabel(
            self._report_scroll,
            text="Generating your weekly review…",
            font=(theme.FONT_UI, 14),
            text_color=theme.TEXT_DIM,
        ).pack(pady=(60, 16))

        pb = ctk.CTkProgressBar(
            self._report_scroll,
            width=280,
            fg_color=theme.BG_INPUT,
            progress_color=theme.ACCENT,
            mode="indeterminate",
        )
        pb.pack()
        pb.start()
        self._spinner_pb = pb

    def _section_header(self, parent, text):
        ctk.CTkLabel(
            parent, text=text,
            font=(theme.FONT_UI, 14, "bold"),
            text_color=theme.TEXT,
            anchor="w",
        ).pack(anchor="w", pady=(0, 4))
        ctk.CTkFrame(parent, fg_color=theme.BORDER, height=1,
                     corner_radius=0).pack(fill="x", pady=(0, 10))

    def _render_report(self, report_md: str):
        self._report_md = report_md
        self._parse_report(report_md)
        self._save_summary()
        for w in self._report_scroll.winfo_children():
            w.destroy()
        p = self._report_scroll

        # ── Honesty bar ───────────────────────────────────────────────────
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", pady=(0, 22))

        ctk.CTkLabel(row, text="Honesty Score",
                     font=(theme.FONT_UI, 13),
                     text_color=theme.TEXT_DIM).pack(side="left")

        pb = ctk.CTkProgressBar(row, height=8, corner_radius=4,
                                 fg_color=theme.BG_INPUT,
                                 progress_color=theme.ACCENT)
        pb.set(self._honesty_pct / 100)
        pb.pack(side="left", fill="x", expand=True, padx=12)

        ctk.CTkLabel(row, text=f"{self._honesty_pct}%",
                     font=(theme.FONT_MONO, 15, "bold"),
                     text_color=theme.ACCENT).pack(side="right")

        # ── Time by Category ──────────────────────────────────────────────
        self._section_header(p, "Time by Category")
        cat_frame = ctk.CTkFrame(p, fg_color="transparent")
        cat_frame.pack(fill="x", pady=(0, 22))

        for row_data in self._cat_table:
            color = theme.CAT.get(row_data["name"], theme.TEXT_GHOST)
            r = ctk.CTkFrame(cat_frame, fg_color="transparent")
            r.pack(fill="x", pady=(0, 6))

            dot = ctk.CTkFrame(r, fg_color=color, width=9, height=9,
                               corner_radius=2)
            dot.pack(side="left", padx=(0, 8))
            dot.pack_propagate(False)

            ctk.CTkLabel(r, text=row_data["name"],
                         font=(theme.FONT_UI, 13),
                         text_color=theme.TEXT_DIM,
                         anchor="w").pack(side="left")

            ctk.CTkLabel(
                r,
                text=f"{row_data['hours']:.1f}h · {row_data['pct']:.0f}%",
                font=(theme.FONT_MONO, 13),
                text_color=theme.TEXT_FAINT,
            ).pack(side="right")

        # ── Time by Project ───────────────────────────────────────────────
        self._section_header(p, "Time by Project")
        proj_frame = ctk.CTkFrame(p, fg_color="transparent")
        proj_frame.pack(fill="x", pady=(0, 22))

        for row_data in self._proj_table:
            r = ctk.CTkFrame(proj_frame, fg_color="transparent")
            r.pack(fill="x", pady=(0, 6))
            ctk.CTkLabel(r, text=row_data["name"],
                         font=(theme.FONT_UI, 13),
                         text_color=theme.TEXT_DIM,
                         anchor="w").pack(side="left")
            ctk.CTkLabel(r, text=f"{row_data['hours']:.1f}h",
                         font=(theme.FONT_MONO, 13),
                         text_color=theme.TEXT_FAINT).pack(side="right")

        # ── AI Observations ───────────────────────────────────────────────
        self._section_header(p, "AI Observations")
        obs_frame = ctk.CTkFrame(p, fg_color="transparent")
        obs_frame.pack(fill="x", pady=(0, 22))

        for obs in self._observations:
            r = ctk.CTkFrame(obs_frame, fg_color="transparent")
            r.pack(fill="x", anchor="w", pady=(0, 9))
            ctk.CTkLabel(r, text="›",
                         font=(theme.FONT_UI, 15),
                         text_color=theme.ACCENT).pack(
                             side="left", anchor="n", padx=(0, 9))
            ctk.CTkLabel(r, text=obs,
                         font=(theme.FONT_UI, 13),
                         text_color=theme.TEXT_DIM,
                         wraplength=330, justify="left",
                         anchor="nw").pack(side="left", fill="x", expand=True)

        # ── One Recommendation ────────────────────────────────────────────
        self._section_header(p, "One Recommendation")
        callout = ctk.CTkFrame(p, fg_color=_CALLOUT_BG,
                               border_color=_CALLOUT_BORDER,
                               border_width=1, corner_radius=10)
        callout.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(callout, text=self._recommendation,
                     font=(theme.FONT_UI, 13),
                     text_color=theme.ACCENT_SOFT,
                     wraplength=340, justify="left",
                     anchor="nw").pack(padx=16, pady=14, anchor="w")

    # ── Right panel: donut + project comparison ───────────────────────────

    def _build_right_panel(self):
        scroll = ctk.CTkScrollableFrame(
            self._charts_outer, fg_color="transparent"
        )
        scroll.pack(fill="both", expand=True, padx=22, pady=18)

        # ── Donut section ─────────────────────────────────────────────────
        ctk.CTkLabel(scroll, text="TIME BY CATEGORY",
                     font=(theme.FONT_MONO, 11),
                     text_color=theme.TEXT_FAINT).pack(anchor="w", pady=(0, 14))

        donut_row = ctk.CTkFrame(scroll, fg_color="transparent")
        donut_row.pack(fill="x", pady=(0, 28))

        self._donut_host = ctk.CTkFrame(donut_row, fg_color=theme.BG_PANEL,
                                        corner_radius=0, width=158, height=158)
        self._donut_host.pack(side="left")
        self._donut_host.pack_propagate(False)

        legend = ctk.CTkFrame(donut_row, fg_color="transparent")
        legend.pack(side="left", fill="y", padx=(18, 0))

        total_h = self._total_min / 60 or 1
        for cat in ("Deep Work", "Admin", "Distraction", "Break", "Unlogged"):
            pct = self._cat_min.get(cat, 0) / (self._total_min or 1) * 100
            color = theme.CAT.get(cat, theme.TEXT_GHOST)
            r = ctk.CTkFrame(legend, fg_color="transparent")
            r.pack(anchor="w", pady=3)
            dot = ctk.CTkFrame(r, fg_color=color, width=9, height=9,
                               corner_radius=2)
            dot.pack(side="left", padx=(0, 6))
            dot.pack_propagate(False)
            ctk.CTkLabel(r, text=cat,
                         font=(theme.FONT_UI, 12),
                         text_color=theme.TEXT_DIM).pack(side="left")
            ctk.CTkLabel(r, text=f"  {pct:.0f}%",
                         font=(theme.FONT_MONO, 12),
                         text_color=theme.TEXT_FAINT).pack(side="left")

        # ── Project comparison ────────────────────────────────────────────
        ctk.CTkLabel(scroll, text="HOURS BY PROJECT · THIS VS LAST WEEK",
                     font=(theme.FONT_MONO, 11),
                     text_color=theme.TEXT_FAINT).pack(anchor="w", pady=(0, 14))

        projects = sorted(self._proj_min.items(), key=lambda x: x[1],
                          reverse=True)[:7]

        if not projects:
            ctk.CTkLabel(scroll, text="No project data this week.",
                         font=(theme.FONT_UI, 13),
                         text_color=theme.TEXT_GHOST).pack(pady=20)
            return

        all_vals = [v for _, v in projects] + [
            self._lproj_min.get(p, 0) for p, _ in projects
        ]
        max_min = max(all_vals) or 1

        proj_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        proj_frame.pack(fill="x")

        for proj, this_min in projects:
            last_min   = self._lproj_min.get(proj, 0)
            this_frac  = this_min / max_min
            last_frac  = last_min / max_min

            p_row = ctk.CTkFrame(proj_frame, fg_color="transparent")
            p_row.pack(fill="x", pady=(0, 14))

            hdr = ctk.CTkFrame(p_row, fg_color="transparent")
            hdr.pack(fill="x", pady=(0, 4))
            ctk.CTkLabel(hdr, text=proj, font=(theme.FONT_UI, 11),
                         text_color=theme.TEXT_DIM).pack(side="left")
            ctk.CTkLabel(hdr, text=f"{this_min/60:.1f}h",
                         font=(theme.FONT_MONO, 11),
                         text_color=theme.TEXT_FAINT).pack(side="right")

            # This week — solid teal fill
            tk1 = ctk.CTkFrame(p_row, fg_color=theme.BG_INPUT,
                               corner_radius=3, height=9)
            tk1.pack(fill="x", pady=(0, 3))
            tk1.pack_propagate(False)
            ctk.CTkFrame(tk1, fg_color=theme.ACCENT, corner_radius=3,
                         height=9).place(
                relx=0, rely=0,
                relwidth=max(this_frac, 0.015), relheight=1
            )

            # Last week — ghost outline
            tk2 = ctk.CTkFrame(p_row, fg_color=theme.BG_INPUT,
                               corner_radius=3, height=9)
            tk2.pack(fill="x")
            tk2.pack_propagate(False)
            if last_frac > 0.01:
                ctk.CTkFrame(
                    tk2,
                    fg_color="transparent",
                    border_color=_ACCENT_GHOST,
                    border_width=1,
                    corner_radius=3,
                ).place(
                    relx=0, rely=0,
                    relwidth=max(last_frac, 0.015), relheight=1
                )

        # Legend
        leg = ctk.CTkFrame(proj_frame, fg_color="transparent")
        leg.pack(anchor="w", pady=(4, 0))
        for label, fill, border in [
            ("This week", theme.ACCENT, theme.ACCENT),
            ("Last week", "transparent", _ACCENT_GHOST),
        ]:
            item = ctk.CTkFrame(leg, fg_color="transparent")
            item.pack(side="left", padx=(0, 16))
            sw = ctk.CTkFrame(item, fg_color=fill,
                              border_color=border, border_width=1,
                              width=14, height=8, corner_radius=2)
            sw.pack(side="left", padx=(0, 6))
            sw.pack_propagate(False)
            ctk.CTkLabel(item, text=label, font=(theme.FONT_UI, 11),
                         text_color=theme.TEXT_FAINT).pack(side="left")

    # ── Donut chart (matplotlib) ──────────────────────────────────────────

    def _draw_donut(self):
        host = self._donut_host
        host.update_idletasks()

        total_h = self._total_min / 60

        cats   = ["Deep Work", "Admin", "Distraction", "Break", "Unlogged"]
        sizes  = [self._cat_min.get(c, 0) / 60 for c in cats]
        colors = [theme.CAT[c] for c in cats]

        pairs = [(s, c) for s, c in zip(sizes, colors) if s > 0]
        if not pairs:
            pairs = [(1, theme.TEXT_GHOST)]
        sz, col = zip(*pairs)

        fig = make_dark_figure(1.58, 1.58, dpi=100)
        ax  = fig.add_subplot(111)
        style_axes(ax)

        ax.pie(
            list(sz), colors=list(col),
            wedgeprops=dict(width=0.32, edgecolor=theme.BG_PANEL, linewidth=1.5),
            startangle=90, counterclock=False,
        )
        ax.text(0,  0.16, f"{total_h:.1f}",
                ha="center", va="center",
                color=theme.TEXT, fontsize=13, fontweight="bold",
                fontfamily=theme.FONT_MONO)
        ax.text(0, -0.18, "hrs logged",
                ha="center", va="center",
                color=theme.TEXT_FAINT, fontsize=7,
                fontfamily=theme.FONT_MONO)
        ax.set_aspect("equal")

        embed_figure(fig, host, fill="both", expand=True)

    # ── Bottom bar ────────────────────────────────────────────────────────

    def _build_bottom_bar(self):
        bar = ctk.CTkFrame(self, fg_color=theme.BG_PANEL,
                           corner_radius=0, height=54)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)

        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22)

        n_logs, n_shots, n_titles = self._raw_counts

        # Left: saved status (updated after save)
        self._saved_label = ctk.CTkLabel(
            inner, text="—",
            font=(theme.FONT_UI, 12),
            text_color=theme.TEXT_FAINT,
        )
        self._saved_label.pack(side="left")

        # Center: deletion counts
        ctk.CTkLabel(
            inner,
            text=f"{n_logs} logs · {n_shots} screenshots · {n_titles} captures",
            font=(theme.FONT_MONO, 11),
            text_color=theme.TEXT_GHOST,
        ).pack(side="left", expand=True)

        # Right: action buttons
        btn = ctk.CTkFrame(inner, fg_color="transparent")
        btn.pack(side="right")

        ctk.CTkButton(
            btn, text="Yes, Delete Raw Data",
            height=34, corner_radius=8,
            fg_color=theme.DANGER, hover_color="#c44230",
            text_color=theme.TEXT,
            font=(theme.FONT_UI, 13, "bold"),
            command=self._open_delete_dialog,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn, text="Keep Raw Data",
            height=34, corner_radius=8,
            fg_color="transparent",
            border_color=theme.BORDER, border_width=1,
            text_color=theme.TEXT_DIM,
            hover_color=theme.BG_INPUT,
            font=(theme.FONT_UI, 13),
            command=self.destroy,
        ).pack(side="left")

    # ── Claude API call ───────────────────────────────────────────────────

    def _call_claude(self):
        cfg = self._config
        try:
            import anthropic

            week_json = {
                "week": self._iso_week,
                "year": self._year,
                "date_range": f"{self._wk_start} to {self._wk_end}",
                "cat_minutes": self._cat_min,
                "proj_minutes": self._proj_min,
                "total_minutes": self._total_min,
                "honesty_indicators": {
                    "batch_late_count": sum(
                        1 for l in self._logs if l.get("batch_late")
                    ),
                    "total_logs": len(self._logs),
                },
                "log_sample": [
                    {"ts": l["ts"], "task": l["task"],
                     "category": l["category"], "project": l.get("project"),
                     "duration": l["duration"]}
                    for l in self._logs[:40]
                ],
            }

            prompt = (
                "You are analyzing one week of personal time-tracking logs.\n"
                "Categories: Deep Work, Admin, Distraction, Break, Unknown.\n"
                f"Data (JSON): {json.dumps(week_json, default=str)}\n\n"
                "Return markdown with EXACTLY these sections:\n"
                "**Honesty Score: NN%** (first line, before any section)\n"
                "## Time by Category   (pipe table: category | hours | %)\n"
                "## Time by Project    (pipe table: project | hours)\n"
                "## AI Observations    (3-4 bullet points, specific, "
                "reference days/projects by name)\n"
                "## One Recommendation (single concrete actionable paragraph)\n"
                "Be direct and concise. No preamble."
            )

            api_key = cfg.get("anthropic_api_key", "")
            if api_key.startswith("env:"):
                api_key = os.environ.get(api_key[4:], "")

            client = anthropic.Anthropic(api_key=api_key if api_key else None)
            msg = client.messages.create(
                model=cfg.get("model", "claude-sonnet-4-6"),
                max_tokens=1500,
                messages=[{"role": "user", "content": prompt}],
            )
            report_md = msg.content[0].text
            try:
                self.after(0, lambda: self._render_report(report_md))
            except RuntimeError:
                pass

        except Exception as e:
            err = str(e)
            try:
                self.after(0, lambda: self._show_error(err))
            except RuntimeError:
                pass

    def _show_error(self, msg: str):
        for w in self._report_scroll.winfo_children():
            w.destroy()
        ctk.CTkLabel(
            self._report_scroll,
            text=f"Error generating report:\n{msg}",
            font=(theme.FONT_UI, 13),
            text_color=theme.DANGER,
            wraplength=380, justify="left",
        ).pack(pady=(40, 16), padx=10)

        def _retry():
            self._show_spinner()
            threading.Thread(target=self._call_claude, daemon=True).start()

        ctk.CTkButton(
            self._report_scroll,
            text="Retry",
            height=34, corner_radius=8, width=120,
            fg_color=theme.BG_INPUT,
            border_color=theme.BORDER, border_width=1,
            text_color=theme.TEXT_DIM,
            hover_color=theme.BG_ROW_ODD,
            font=(theme.FONT_UI, 13),
            command=_retry,
        ).pack()

    # ── Markdown parser ───────────────────────────────────────────────────

    def _parse_report(self, report_md: str):
        md = report_md

        # Honesty score
        m = re.search(r"\*\*Honesty Score[:\s]+(\d+)%\*\*", md, re.I)
        if not m:
            m = re.search(r"Honesty Score[:\s]+(\d+)%", md, re.I)
        self._honesty_pct = int(m.group(1)) if m else int(self._honesty * 100)

        # Time by Category
        self._cat_table = []
        sec = re.search(r"## Time by Category(.+?)(?=##|\Z)", md, re.S)
        if sec:
            for line in sec.group(1).splitlines():
                m = re.match(
                    r"\|?\s*([^|]+?)\s*\|\s*(\d+\.?\d*)\s*h?\s*\|\s*(\d+\.?\d*)%?\s*\|?",
                    line,
                )
                if m and "Category" not in m.group(1) and "---" not in line:
                    self._cat_table.append({
                        "name":  m.group(1).strip(),
                        "hours": float(m.group(2)),
                        "pct":   float(m.group(3)),
                    })

        # Time by Project
        self._proj_table = []
        sec = re.search(r"## Time by Project(.+?)(?=##|\Z)", md, re.S)
        if sec:
            for line in sec.group(1).splitlines():
                m = re.match(
                    r"\|?\s*([^|]+?)\s*\|\s*(\d+\.?\d*)\s*h?\s*\|?", line
                )
                if (m and "Project" not in m.group(1)
                        and "---" not in line and m.group(2)):
                    self._proj_table.append({
                        "name":  m.group(1).strip(),
                        "hours": float(m.group(2)),
                    })

        # AI Observations
        self._observations = []
        sec = re.search(r"## AI Observations(.+?)(?=##|\Z)", md, re.S)
        if sec:
            for line in sec.group(1).splitlines():
                line = line.strip()
                if line.startswith(("-", "•", "*", "›")):
                    self._observations.append(line.lstrip("-•*› ").strip())
                elif line and not line.startswith("#"):
                    self._observations.append(line)

        # One Recommendation
        self._recommendation = ""
        sec = re.search(r"## One Recommendation(.+?)(?=##|\Z)", md, re.S)
        if sec:
            text = sec.group(1).strip()
            text = re.sub(r"^[-•*]\s+", "", text, flags=re.M)
            self._recommendation = text.strip()

    # ── Save summary + Obsidian copy ──────────────────────────────────────

    def _save_summary(self):
        cat_h  = {c: m / 60 for c, m in self._cat_min.items()}
        proj_h = {p: m / 60 for p, m in self._proj_min.items()}

        conn = db.get_conn()
        conn.execute(
            """INSERT OR REPLACE INTO week_summaries
               (week, year, cat_hours, proj_hours, honesty, report_md, created)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                self._iso_week, self._year,
                json.dumps(cat_h), json.dumps(proj_h),
                self._honesty_pct / 100,
                self._report_md,
                date.today().isoformat(),
            ),
        )
        conn.commit()
        conn.close()

        vault = self._config.get("obsidian_vault", "")
        copied = False
        if vault:
            try:
                vp = Path(vault)
                vp.mkdir(parents=True, exist_ok=True)
                fn = vp / f"Week_{self._iso_week}_{self._year}.md"
                fn.write_text(
                    f"# Weekly Review — Week {self._iso_week}\n\n"
                    + self._report_md,
                    encoding="utf-8",
                )
                copied = True
            except Exception:
                pass

        self._saved = True
        status = "Report saved"
        if copied:
            status += " · Copied to Obsidian ✓"
        if hasattr(self, "_saved_label"):
            self._saved_label.configure(text=status,
                                        text_color=theme.ACCENT)

    # ── Screen 4 ──────────────────────────────────────────────────────────

    def _open_delete_dialog(self):
        n_logs, n_shots, n_titles = self._raw_counts
        DeleteRawDataDialog(
            self,
            week=self._iso_week,
            counts={"logs": n_logs, "screenshots": n_shots, "captures": n_titles},
            on_confirm=self._on_delete_confirmed,
            wk_start=self._wk_start,
            wk_end=self._wk_end,
        )

    def _on_delete_confirmed(self):
        # Raw data is gone — close the review window
        self.destroy()


# ── Standalone runner ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    db.init_db()
    root = ctk.CTk()
    root.withdraw()
    win = WeeklyReviewWindow(master=root)
    win.protocol("WM_DELETE_WINDOW", root.quit)
    win.bind("<Destroy>", lambda e: root.quit() if e.widget is win else None)
    root.mainloop()
