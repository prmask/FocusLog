"""Screen 2 — Dashboard Window."""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import tkinter as tk
import customtkinter as ctk
from datetime import date, datetime, timedelta

import theme
import db

ctk.set_appearance_mode("dark")

WINDOW_W    = 1100
WINDOW_H    = 700

# Teal ramp for project bars (rank 0 = brightest)
TEAL_RAMP = ["#3dd7c4", "#34b8a8", "#2c968b", "#24766e", "#1d5a54", "#17443f"]

DAY_START_H = 9
DAY_END_H   = 19
DAY_MIN     = (DAY_END_H - DAY_START_H) * 60   # 600 minutes


# ── Helpers ────────────────────────────────────────────────────────────────────

def _truncate(s: str, n: int = 28) -> str:
    """Truncate at word boundary, append ellipsis."""
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0] if " " in s[:n] else s[:n - 1]
    return cut.rstrip() + "…"


# ── Queries ───────────────────────────────────────────────────────────────────

def _cat_minutes(date_str: str) -> dict:
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT category, SUM(duration) as m FROM logs WHERE ts LIKE ? GROUP BY category",
        (f"{date_str}%",),
    ).fetchall()
    conn.close()
    return {r["category"]: r["m"] for r in rows}


def _today_logs() -> list:
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT ts, task, category, project, duration FROM logs WHERE ts LIKE ? ORDER BY ts",
        (f"{date.today().isoformat()}%",),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _today_stats() -> dict:
    today = date.today().isoformat()
    conn  = db.get_conn()
    rows  = conn.execute(
        "SELECT category, SUM(duration) as m, COUNT(*) as n FROM logs WHERE ts LIKE ? GROUP BY category",
        (f"{today}%",),
    ).fetchall()
    conn.close()
    total_min = sum(r["m"] for r in rows) if rows else 0
    focus_min = next((r["m"] for r in rows if r["category"] == "Deep Work"), 0)
    checkins  = sum(r["n"] for r in rows) if rows else 0
    avg_min   = total_min / checkins if checkins else 0
    focus_pct = focus_min / total_min * 100 if total_min else 0
    return {
        "tracked_h":   total_min / 60,
        "focus_ratio": focus_pct,
        "checkins":    checkins,
        "avg_session": avg_min,
    }


def _week_by_project() -> list:
    week_start = date.today() - timedelta(days=date.today().weekday())
    conn = db.get_conn()
    rows = conn.execute(
        """SELECT project, SUM(duration) as total_min
           FROM logs
           WHERE date(ts) >= ? AND project IS NOT NULL AND project != ''
           GROUP BY project ORDER BY total_min DESC""",
        (week_start.isoformat(),),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _recent_logs(limit: int = 15) -> list:
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT ts, task, category, project FROM logs ORDER BY ts DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _streak() -> int:
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT DISTINCT date(ts) as d FROM logs ORDER BY d DESC"
    ).fetchall()
    conn.close()
    if not rows:
        return 0
    days = [date.fromisoformat(r["d"]) for r in rows]
    count, expected = 0, date.today()
    for d in days:
        if d == expected:
            count += 1
            expected -= timedelta(days=1)
        else:
            break
    return count


def _unlogged_minutes(today_cat: dict) -> float:
    now       = datetime.now()
    day_start = now.replace(hour=DAY_START_H, minute=0, second=0, microsecond=0)
    day_end   = now.replace(hour=DAY_END_H,   minute=0, second=0, microsecond=0)
    elapsed   = max(0.0, (min(now, day_end) - day_start).total_seconds() / 60)
    return max(0.0, elapsed - sum(today_cat.values()))


def _today_session_stats() -> dict:
    today = date.today().isoformat()
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT category, COUNT(*) as n, MAX(duration) as max_m FROM logs WHERE ts LIKE ? GROUP BY category",
        (f"{today}%",),
    ).fetchall()
    conn.close()
    return {r["category"]: {"n": r["n"], "max": r["max_m"]} for r in rows}


def _today_top_project_by_cat() -> dict:
    today = date.today().isoformat()
    conn = db.get_conn()
    rows = conn.execute(
        """SELECT category, project, COUNT(*) as n
           FROM logs WHERE ts LIKE ? AND project IS NOT NULL AND project != ''
           GROUP BY category, project ORDER BY n DESC""",
        (f"{today}%",),
    ).fetchall()
    conn.close()
    seen: dict = {}
    for r in rows:
        if r["category"] not in seen:
            seen[r["category"]] = r["project"]
    return seen


# ── DashboardWindow ───────────────────────────────────────────────────────────

class DashboardWindow(ctk.CTkToplevel):

    def __init__(self, master=None, on_weekly_review=None):
        super().__init__(master)
        self._on_weekly_review = on_weekly_review
        self.title("FocusLog — Dashboard")
        self.configure(fg_color=theme.BG_APP)
        self.minsize(WINDOW_W, WINDOW_H)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{WINDOW_W}x{WINDOW_H}+{(sw - WINDOW_W)//2}+{(sh - WINDOW_H)//2}")

        self._load_data()
        self._build_topbar()
        ctk.CTkFrame(self, fg_color=theme.BORDER, height=1, corner_radius=0).pack(fill="x")
        self._build_stat_strip()
        ctk.CTkFrame(self, fg_color=theme.BORDER, height=1, corner_radius=0).pack(fill="x")
        self._build_body()
        self.after(150, self._draw_charts)

    # ── Data ──────────────────────────────────────────────────────────────────

    def _load_data(self):
        today     = date.today().isoformat()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self._today_cat       = _cat_minutes(today)
        self._yesterday_cat   = _cat_minutes(yesterday)
        self._logs            = _today_logs()
        self._stats           = _today_stats()
        self._week_proj       = _week_by_project()
        self._recent          = _recent_logs()
        self._streak_val      = _streak()
        self._unlogged        = _unlogged_minutes(self._today_cat)
        self._session_stats   = _today_session_stats()
        self._top_proj_by_cat = _today_top_project_by_cat()

    # ── Top bar ───────────────────────────────────────────────────────────────

    def _build_topbar(self):
        bar = ctk.CTkFrame(self, fg_color=theme.BG_PANEL, corner_radius=0, height=62)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        # Logo mark + wordmark
        logo = ctk.CTkFrame(bar, fg_color="transparent")
        logo.pack(side="left", padx=20)

        icon = tk.Canvas(logo, width=30, height=30,
                         bg=theme.BG_PANEL, highlightthickness=0)
        icon.pack(side="left", padx=(0, 8))

        def _rrect(x1, y1, x2, y2, r, **kw):
            pts = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r,
                   x2,y2-r, x2,y2, x2-r,y2, x1+r,y2,
                   x1,y2, x1,y2-r, x1,y1+r, x1,y1]
            icon.create_polygon(pts, smooth=True, **kw)

        _rrect(1, 1, 29, 29, 6, fill="#1a3d38", outline=theme.ACCENT, width=1.5)
        _rrect(6, 6, 24, 24, 3, fill=theme.ACCENT, outline="")

        ctk.CTkLabel(logo, text="FocusLog",
                     font=(theme.FONT_UI, 17, "bold"),
                     text_color=theme.ACCENT).pack(side="left")

        # Week label (centre)
        today    = date.today()
        wk_num   = today.isocalendar()[1]
        wk_start = today - timedelta(days=today.weekday())
        wk_end   = wk_start + timedelta(days=6)
        wk_txt   = (f"Week {wk_num}  ·  "
                    f"{wk_start.strftime('%b')} {wk_start.day}–{wk_end.day}")
        ctk.CTkLabel(bar, text=wk_txt,
                     font=(theme.FONT_MONO, 12),
                     text_color=theme.TEXT_DIM).pack(side="left", expand=True)

        # Right: streak pill + weekly review button
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=20)

        pill = ctk.CTkFrame(right, fg_color=theme.BG_INPUT, corner_radius=999)
        pill.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(pill, text="🔥",
                     font=(theme.FONT_MONO, 18),
                     text_color="#f0b54a").pack(side="left", padx=(14, 2), pady=10)
        ctk.CTkLabel(pill, text=str(self._streak_val),
                     font=(theme.FONT_MONO, 20, "bold"),
                     text_color="#f0b54a").pack(side="left", padx=(0, 6), pady=10)
        ctk.CTkLabel(pill, text="day\nstreak",
                     font=(theme.FONT_UI, 10),
                     text_color=theme.TEXT_DIM,
                     justify="left").pack(side="left", padx=(0, 14), pady=10)

        ctk.CTkButton(right, text="Run Weekly\nReview",
                      height=42, width=100, corner_radius=9,
                      fg_color=theme.ACCENT, hover_color="#2ec0ae",
                      text_color=theme.ACCENT_INK,
                      font=(theme.FONT_UI, 13, "bold"),
                      command=lambda: self._on_weekly_review and self._on_weekly_review()
                      ).pack(side="left")

    # ── Stat strip ────────────────────────────────────────────────────────────

    def _build_stat_strip(self):
        strip = ctk.CTkFrame(self, fg_color=theme.BG_PANEL, corner_radius=0, height=90)
        strip.pack(fill="x")
        strip.pack_propagate(False)

        inner = ctk.CTkFrame(strip, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=8)
        # Equal-width tiles via grid
        for i in range(4):
            inner.grid_columnconfigure(i, weight=1)
        inner.grid_rowconfigure(0, weight=1)

        tracked_h = self._stats["tracked_h"]
        focus_pct = self._stats["focus_ratio"]
        checkins  = self._stats["checkins"]
        avg_m     = self._stats["avg_session"]

        tiles = [
            ("TRACKED TODAY", f"{tracked_h:.1f}h", theme.ACCENT,           "of 8h day"),
            ("FOCUS RATIO",   f"{focus_pct:.0f}%", theme.CAT["Deep Work"], "deep / total"),
            ("CHECK-INS",     str(checkins),        theme.TEXT,             "logged"),
            ("AVG SESSION",   f"{avg_m:.0f}m",      theme.TEXT,             "per log"),
        ]

        for i, (label, value, color, suffix) in enumerate(tiles):
            tile = ctk.CTkFrame(inner, fg_color=theme.BG_INPUT, corner_radius=8)
            tile.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))

            ctk.CTkLabel(tile, text=label,
                         font=(theme.FONT_MONO, 9),
                         text_color=theme.TEXT_FAINT,
                         anchor="w").pack(anchor="w", padx=12, pady=(8, 1))

            # Horizontal row: big value + suffix — no height= so the frame sizes to children
            val_row = ctk.CTkFrame(tile, fg_color="transparent")
            val_row.pack(anchor="w", padx=12, pady=(0, 8))
            ctk.CTkLabel(val_row, text=value,
                         font=(theme.FONT_MONO, 22, "bold"),
                         text_color=color).pack(side="left", anchor="s")
            ctk.CTkLabel(val_row, text=f" {suffix}",
                         font=(theme.FONT_UI, 11),
                         text_color=theme.TEXT_FAINT).pack(side="left", anchor="s", pady=(0, 3))

    # ── Body: three-column grid ───────────────────────────────────────────────

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color=theme.BG_APP)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, minsize=220, weight=0)
        body.grid_columnconfigure(1, weight=1)
        body.grid_columnconfigure(2, minsize=280, weight=0)
        body.grid_rowconfigure(0, weight=1)
        self._build_left(body)
        self._build_center(body)
        self._build_right(body)

    # ── Left: summary cards ───────────────────────────────────────────────────

    def _build_left(self, parent):
        col = ctk.CTkFrame(parent, fg_color=theme.BG_APP)
        col.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=12)

        ctk.CTkLabel(col, text="TODAY",
                     font=(theme.FONT_MONO, 10),
                     text_color=theme.TEXT_FAINT,
                     anchor="w").pack(anchor="w", pady=(0, 8))

        # Cards frame anchored to top so cards don't stretch
        cards_frame = ctk.CTkFrame(col, fg_color="transparent")
        cards_frame.pack(anchor="n", fill="x")

        for cat in ("Deep Work", "Distraction", "Admin"):
            self._summary_card(cards_frame, cat,
                               self._today_cat.get(cat, 0),
                               self._yesterday_cat.get(cat, 0))
        self._summary_card(cards_frame, "Unlogged", self._unlogged, None)

    def _summary_card(self, parent, category: str, today_min: float, yesterday_min):
        cat_color = theme.CAT.get(category, theme.TEXT_GHOST)
        hours     = today_min / 60
        pct_day   = min(100.0, today_min / DAY_MIN * 100)

        card = ctk.CTkFrame(parent, fg_color=theme.BG_INPUT, corner_radius=10)
        card.pack(fill="x", pady=(0, 8))

        # Left accent strip (3px). height=1 + fill="y" is correct here:
        # it overrides CTk's 200px default request; fill="y" stretches to card height.
        accent = ctk.CTkFrame(card, fg_color=cat_color, width=3, height=1, corner_radius=0)
        accent.pack(side="left", fill="y")
        accent.pack_propagate(False)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(side="left", fill="x", expand=True, padx=10, pady=8)

        # Header row: dot · name (left) · delta (right)
        # No height= constraint so the frame grows to fit its children
        header = ctk.CTkFrame(body, fg_color="transparent")
        header.pack(fill="x")

        dot = ctk.CTkFrame(header, fg_color=cat_color, width=7, height=7, corner_radius=2)
        dot.pack(side="left", padx=(0, 5))
        dot.pack_propagate(False)

        ctk.CTkLabel(header, text=category,
                     font=(theme.FONT_UI, 11, "bold"),
                     text_color=theme.TEXT_DIM,
                     anchor="w").pack(side="left")

        if yesterday_min is not None:
            delta = hours - yesterday_min / 60
            if abs(delta) >= 0.05:
                up   = delta > 0
                good = (up and category != "Distraction") or (not up and category == "Distraction")
                clr  = theme.CAT["Deep Work"] if good else theme.DANGER
                ctk.CTkLabel(header,
                             text=f"{'↑' if up else '↓'}{abs(delta):.1f} vs yest",
                             font=(theme.FONT_MONO, 10),
                             text_color=clr).pack(side="right")

        # Big metric + % of day — no height= so the row sizes to the 22px number
        metric_row = ctk.CTkFrame(body, fg_color="transparent")
        metric_row.pack(anchor="w", pady=(3, 0))
        ctk.CTkLabel(metric_row, text=f"{hours:.1f}h",
                     font=(theme.FONT_MONO, 22, "bold"),
                     text_color=cat_color).pack(side="left", anchor="s")
        ctk.CTkLabel(metric_row, text=f"  ·  {pct_day:.0f}%",
                     font=(theme.FONT_MONO, 10),
                     text_color=theme.TEXT_FAINT).pack(side="left", anchor="s", pady=(0, 3))

        # Thin progress bar
        pb = ctk.CTkProgressBar(body, height=4, corner_radius=2,
                                 fg_color=theme.BG_APP,
                                 progress_color=cat_color)
        pb.set(pct_day / 100)
        pb.pack(fill="x", pady=(4, 0))

        # Faint detail line
        ctk.CTkLabel(body, text=self._card_detail(category),
                     font=(theme.FONT_MONO, 9),
                     text_color=theme.TEXT_GHOST,
                     anchor="w").pack(anchor="w", pady=(2, 0))

    def _card_detail(self, category: str) -> str:
        stats = self._session_stats.get(category, {})
        n     = stats.get("n", 0)
        max_m = stats.get("max", 0)
        proj  = self._top_proj_by_cat.get(category, "")
        label = proj.split()[0] if proj else ""

        if category == "Deep Work":
            return (f"{n} session{'s' if n != 1 else ''} · longest {max_m}m"
                    if n else "no sessions today")
        elif category == "Distraction":
            return (f"{n} session{'s' if n != 1 else ''} · mostly {label}"
                    if n and label else
                    f"{n} distraction{'s' if n != 1 else ''}" if n else "no distractions today")
        elif category == "Admin":
            return (f"{n} session{'s' if n != 1 else ''} · {label}"
                    if n and label else
                    f"{n} admin session{'s' if n != 1 else ''}" if n else "no admin today")
        elif category == "Unlogged":
            return "gaps between check-ins"
        return ""

    # ── Center: timeline + project bars ──────────────────────────────────────

    def _build_center(self, parent):
        col = ctk.CTkFrame(parent, fg_color=theme.BG_APP)
        col.grid(row=0, column=1, sticky="nsew", padx=6, pady=12)
        col.grid_columnconfigure(0, weight=1)
        col.grid_rowconfigure(1, weight=0)   # timeline: fixed height
        col.grid_rowconfigure(3, weight=1)   # project bars: fill remainder

        ctk.CTkLabel(col, text="TODAY'S TIMELINE",
                     font=(theme.FONT_MONO, 10),
                     text_color=theme.TEXT_FAINT,
                     anchor="w").grid(row=0, column=0, sticky="w", pady=(0, 4))

        self._timeline_host = ctk.CTkFrame(col, fg_color=theme.BG_PANEL,
                                           corner_radius=0, height=76)
        self._timeline_host.grid(row=1, column=0, sticky="ew")
        self._timeline_host.grid_propagate(False)

        # Project section header — two labels side-by-side; no height= needed
        proj_hdr = ctk.CTkFrame(col, fg_color="transparent")
        proj_hdr.grid(row=2, column=0, sticky="ew", pady=(14, 4))
        ctk.CTkLabel(proj_hdr, text="THIS WEEK BY PROJECT",
                     font=(theme.FONT_MONO, 10),
                     text_color=theme.TEXT_FAINT,
                     anchor="w").pack(side="left")
        week_total_h = sum(r["total_min"] for r in self._week_proj) / 60 if self._week_proj else 0
        ctk.CTkLabel(proj_hdr, text=f"{week_total_h:.1f}h total",
                     font=(theme.FONT_MONO, 10),
                     text_color=theme.TEXT_GHOST).pack(side="right")

        self._project_host = ctk.CTkFrame(col, fg_color=theme.BG_PANEL, corner_radius=10)
        self._project_host.grid(row=3, column=0, sticky="nsew")
        self._build_project_bars_ctk()

    # ── CTk project bars ──────────────────────────────────────────────────────

    def _project_bar(self, parent, name: str, hours: float, fraction: float,
                     color: str, row: int) -> None:
        lbl = ctk.CTkLabel(parent, text=_truncate(name or "", 22), width=136, anchor="e",
                           font=(theme.FONT_MONO, 11), text_color=theme.TEXT_DIM)
        lbl.grid(row=row, column=0, padx=(0, 10), pady=(0, 4), sticky="e")

        track = ctk.CTkFrame(parent, height=22, fg_color=theme.BG_INPUT, corner_radius=5)
        track.grid(row=row, column=1, sticky="ew", pady=(0, 4))
        track.grid_propagate(False)

        fill = ctk.CTkFrame(track, fg_color=color, corner_radius=5)
        fill.place(relx=0, rely=0, relwidth=max(fraction, 0.04), relheight=1)

        ctk.CTkLabel(track, text=f"{hours:.1f}h",
                     font=(theme.FONT_MONO, 11),
                     text_color=theme.TEXT_DIM).place(relx=1.0, x=-9, rely=0.5, anchor="e")

    def _build_project_bars_ctk(self):
        host = self._project_host
        if not self._week_proj:
            ctk.CTkLabel(host, text="No project data for this week yet.",
                         text_color=theme.TEXT_GHOST,
                         font=(theme.FONT_UI, 13)).pack(expand=True, pady=40)
            return

        inner = ctk.CTkScrollableFrame(host, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=12, pady=12)
        inner.grid_columnconfigure(1, weight=1)

        max_min = self._week_proj[0]["total_min"]

        for i, row in enumerate(self._week_proj):
            self._project_bar(
                inner,
                row["project"],
                row["total_min"] / 60,
                row["total_min"] / max_min if max_min else 0,
                TEAL_RAMP[min(i, len(TEAL_RAMP) - 1)],
                i,
            )

        self._build_cat_legend(inner, start_row=len(self._week_proj))

    def _build_cat_legend(self, parent, start_row: int = 0):
        sep = ctk.CTkFrame(parent, fg_color=theme.BORDER, height=1, corner_radius=0)
        sep.grid(row=start_row, column=0, columnspan=2, sticky="ew", pady=(6, 8))

        legend = ctk.CTkFrame(parent, fg_color="transparent")
        legend.grid(row=start_row + 1, column=0, columnspan=2, sticky="w")

        for cat, color in list(theme.CAT.items())[:5]:
            item = ctk.CTkFrame(legend, fg_color="transparent")
            item.pack(side="left", padx=(0, 10))

            dot = ctk.CTkFrame(item, fg_color=color, width=7, height=7, corner_radius=2)
            dot.pack(side="left", padx=(0, 4))
            dot.pack_propagate(False)

            ctk.CTkLabel(item, text=cat,
                         font=(theme.FONT_MONO, 9),
                         text_color=theme.TEXT_FAINT).pack(side="left")

    # ── Canvas timeline (drawn after layout settles) ───────────────────────────

    def _draw_charts(self):
        self.update_idletasks()
        self._draw_timeline_canvas()

    def _draw_timeline_canvas(self):
        host = self._timeline_host
        host.update_idletasks()
        W = max(host.winfo_width(), 300)

        BAR_H  = 36
        AXIS_H = 18
        PX     = 14   # horizontal padding
        PY     = 10   # vertical padding
        r      = 7    # corner radius

        bar_w = W - PX * 2
        bx0, bx1 = PX, PX + bar_w
        by0, by1 = PY, PY + BAR_H
        cv_h = PY + BAR_H + AXIS_H + PY

        cv = tk.Canvas(host, width=W, height=cv_h,
                       bg=theme.BG_PANEL, highlightthickness=0)
        cv.place(x=0, y=0, relwidth=1.0)

        # ── Rounded-rectangle helpers ──────────────────────────────────────
        def _arc(x0, y0, x1, y1, start, fill):
            cv.create_arc(x0, y0, x1, y1, start=start, extent=90,
                          fill=fill, style=tk.PIESLICE, outline="")

        def _rrect(x0, y0, x1, y1, fill):
            cv.create_rectangle(x0+r, y0, x1-r, y1, fill=fill, outline="")
            cv.create_rectangle(x0, y0+r, x1, y1-r, fill=fill, outline="")
            _arc(x0,      y0,      x0+2*r, y0+2*r, 90,  fill)   # TL
            _arc(x1-2*r, y0,      x1,     y0+2*r, 0,   fill)    # TR
            _arc(x0,      y1-2*r, x0+2*r, y1,     180, fill)    # BL
            _arc(x1-2*r, y1-2*r, x1,     y1,     270, fill)    # BR

        # ── 1. Draw track background ───────────────────────────────────────
        _rrect(bx0, by0, bx1, by1, theme.BG_INPUT)

        # ── 2. Collect + draw segment rectangles ───────────────────────────
        segs = []
        for log in sorted(self._logs, key=lambda l: l["ts"]):
            h, m = int(log["ts"][11:13]), int(log["ts"][14:16])
            left_min = h * 60 + m - DAY_START_H * 60
            if left_min < 0 or left_min >= DAY_MIN:
                continue
            w_min = min(log["duration"], DAY_MIN - left_min)
            sx0 = bx0 + left_min / DAY_MIN * bar_w
            sx1 = bx0 + (left_min + w_min) / DAY_MIN * bar_w
            color = theme.CAT.get(log["category"], theme.CAT["Unknown"])
            cv.create_rectangle(sx0, by0, sx1, by1, fill=color, outline="")
            segs.append({"x0": sx0, "x1": sx1,
                         "color": color, "cat": log["category"]})

        # ── 3. Mask all 4 corners → restore BG_INPUT arc ──────────────────
        # Covers segment overdraw so track corners stay cleanly rounded.
        corners = [
            (bx0,      by0,      bx0+2*r, by0+2*r, 90),
            (bx1-2*r, by0,      bx1,     by0+2*r, 0),
            (bx0,      by1-2*r, bx0+2*r, by1,     180),
            (bx1-2*r, by1-2*r, bx1,     by1,     270),
        ]
        for cx0, cy0, cx1, cy1, start in corners:
            cv.create_rectangle(cx0, cy0, cx1, cy1, fill=theme.BG_PANEL, outline="")
            _arc(cx0, cy0, cx1, cy1, start, theme.BG_INPUT)

        # ── 4. Restore segment color at first/last caps (if at track edge) ─
        if segs:
            fs = segs[0]
            if fs["x0"] <= bx0 + 2:                              # touches left edge
                _arc(bx0,      by0,      bx0+2*r, by0+2*r, 90,  fs["color"])
                _arc(bx0,      by1-2*r, bx0+2*r, by1,     180, fs["color"])
            ls = segs[-1]
            if ls["x1"] >= bx1 - 2:                              # touches right edge
                _arc(bx1-2*r, by0,      bx1,     by0+2*r, 0,   ls["color"])
                _arc(bx1-2*r, by1-2*r, bx1,     by1,     270, ls["color"])

        # ── 5. Labels on wide-enough segments ─────────────────────────────
        for seg in segs:
            if seg["x1"] - seg["x0"] >= bar_w * 0.08:
                cx = (seg["x0"] + seg["x1"]) / 2
                cy = (by0 + by1) / 2
                cv.create_text(cx, cy, text=seg["cat"].split()[0],
                               fill=theme.ACCENT_INK,
                               font=(theme.FONT_MONO, 8, "bold"),
                               anchor="center")

        # ── 6. Hour-tick axis ──────────────────────────────────────────────
        n_hours = DAY_END_H - DAY_START_H
        tick_y = by1 + 4
        for i in range(n_hours + 1):
            x = bx0 + i / n_hours * bar_w
            hour = DAY_START_H + i
            cv.create_text(x, tick_y, text=str(hour % 12 or 12),
                           fill=theme.TEXT_FAINT,
                           font=(theme.FONT_MONO, 8),
                           anchor="n")

    # ── Right: recent logs ────────────────────────────────────────────────────

    def _build_right(self, parent):
        col = ctk.CTkFrame(parent, fg_color=theme.BG_APP)
        col.grid(row=0, column=2, sticky="nsew", padx=(6, 12), pady=12)
        col.grid_columnconfigure(0, weight=1)
        col.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(col, text="RECENT LOGS",
                     font=(theme.FONT_MONO, 10),
                     text_color=theme.TEXT_FAINT,
                     anchor="w").grid(row=0, column=0, sticky="w", pady=(0, 4))

        scroll = ctk.CTkScrollableFrame(col, fg_color=theme.BG_PANEL, corner_radius=10)
        scroll.grid(row=1, column=0, sticky="nsew")

        if not self._recent:
            ctk.CTkLabel(scroll, text="No logs yet.",
                         text_color=theme.TEXT_GHOST,
                         font=(theme.FONT_UI, 13)).pack(expand=True, pady=40)
            return

        for idx, log in enumerate(self._recent):
            self._log_row(scroll, log, idx)

    def _log_row(self, parent, log: dict, idx: int):
        bg  = theme.BG_INPUT if idx % 2 == 0 else theme.BG_ROW_ODD
        row = ctk.CTkFrame(parent, fg_color=bg, corner_radius=4)
        row.pack(fill="x", pady=(0, 1))

        inner = ctk.CTkFrame(row, fg_color="transparent")
        inner.pack(fill="x", padx=(8, 8), pady=(7, 7))
        inner.grid_columnconfigure(1, weight=1, minsize=0)

        ts = log["ts"]
        t  = ts[11:16] if len(ts) >= 16 else "—"

        # Timestamp — spans both text rows
        ctk.CTkLabel(inner, text=t,
                     font=(theme.FONT_MONO, 10),
                     text_color=theme.TEXT_FAINT,
                     width=38, anchor="w").grid(row=0, column=0, rowspan=2,
                                                sticky="nw", padx=(0, 6))

        # Task (line 1)
        task_text = _truncate(log.get("task") or "", 28)
        ctk.CTkLabel(inner, text=task_text,
                     font=(theme.FONT_UI, 12),
                     text_color=theme.TEXT,
                     anchor="w").grid(row=0, column=1, sticky="ew")

        # Project (line 2)
        proj = _truncate(log.get("project") or "", 28)
        if proj:
            ctk.CTkLabel(inner, text=proj,
                         font=(theme.FONT_UI, 10),
                         text_color=theme.TEXT_GHOST,
                         anchor="w").grid(row=1, column=1, sticky="ew")

        # 8px category-color square — top-right
        dot = ctk.CTkFrame(inner,
                           fg_color=theme.CAT.get(log["category"], theme.TEXT_GHOST),
                           width=8, height=8, corner_radius=2)
        dot.grid(row=0, column=2, rowspan=2, sticky="ne", padx=(6, 0))
        dot.grid_propagate(False)


# ── Standalone runner ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    db.init_db()
    root = ctk.CTk()
    root.withdraw()
    win = DashboardWindow(master=root)
    win.protocol("WM_DELETE_WINDOW", root.quit)
    win.bind("<Destroy>", lambda e: root.quit() if e.widget is win else None)
    root.mainloop()
