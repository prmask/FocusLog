# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Running the app

All commands run from the project root (`focuslog/`). Source files live in `src/`.

```bash
# Full app (tray + scheduler + popup + dashboard)
python src/main.py
# or on Windows:
run_app.bat

# Individual screens — each module has a __main__ block for standalone testing
python src/popup.py       # Screen 1: check-in popup
python src/dashboard.py   # Screen 2: dashboard window
run_popup.bat             # same as popup.py
run_dashboard.bat         # same as dashboard.py

# Seed today's DB with realistic sample logs (skips if today already has entries)
python src/seed_data.py
run_seed.bat
```

No build step, no virtualenv manifest checked in — install deps directly:
```bash
pip install customtkinter pillow pystray pygetwindow schedule anthropic matplotlib
```

The DB (`focuslog.db`) is created at the project root on first run via `db.init_db()`.

---

## Architecture

### Thread model

`main.py` runs three concurrent units:

| Thread | Role |
|---|---|
| **Main (tkinter)** | Hidden `CTk()` root; polls `app_queue` every 500 ms via `root.after()` |
| **Scheduler** (daemon) | Fires `"show_popup"` into `app_queue` on interval; checks active hours |
| **Tray** (daemon) | `pystray` icon; puts `"open_dashboard"` / `"show_popup"` / `"quit"` into queue |

Cross-thread communication is exclusively through `app_queue: queue.Queue`. Never call tkinter from the scheduler or tray threads directly.

### Module responsibilities

| File | What it owns |
|---|---|
| `main.py` | Entry point; wires scheduler + tray + queue; spawns `PopupWindow` / `DashboardWindow` |
| `scheduler.py` | `Scheduler` class — interval timing, pause, reschedule, active-hours guard |
| `popup.py` | `PopupWindow(CTkToplevel)` — Screen 1; can run standalone |
| `dashboard.py` | `DashboardWindow(CTkToplevel)` — Screen 2; can run standalone |
| `db.py` | All SQLite access; `DB_PATH` = project root; WAL mode; `get_conn()` opens fresh each call |
| `config.py` | Single `load()` that reads `config.json` from project root |
| `theme.py` | Color tokens (`BG_*`, `TEXT_*`, `ACCENT`, `CAT`), font names, `CATEGORIES`, `PROJECTS` |
| `chart_style.py` | Reusable matplotlib helpers: `make_dark_figure()`, `style_axes()`, `embed_figure()` |
| `tray.py` | `create_tray()` — builds `pystray.Icon`; left-click = "Log Now" |
| `seed_data.py` | One-shot script to insert sample logs for today |

### Key patterns

- **Standalone screens**: `popup.py` and `dashboard.py` each have a `if __name__ == "__main__"` block that creates a hidden root, opens the window, and quits when the window closes. Use this for rapid UI iteration without the full scheduler/tray.
- **Matplotlib in CTk**: charts are drawn into `CTkFrame` hosts via `chart_style.embed_figure()`. Charts are deferred with `self.after(150, self._draw_charts)` so the frame has settled its size before the figure is sized in pixels.
- **DB access pattern**: every function in `db.py` opens and closes its own connection (`get_conn()` / `conn.close()`). No persistent connection object.
- **Config at startup only**: `config.json` is read once in `main()` and passed to `Scheduler`. Hot-reload is not implemented.

### Screens not yet built

Screens 3 (Weekly Review) and 4 (Delete Confirmation) are specified in the design section below but not yet implemented. The `DashboardWindow` has a "Run Weekly Review" button that calls `self._on_weekly_review` — that callback isn't wired in `main.py` yet.

---

# FocusLog — Build Handoff for Claude Code

A personal attention-tracking desktop app for Windows. A small popup interrupts you at fixed or random intervals to ask what you're doing; you log it honestly. A dashboard and an AI-generated weekly review turn that into insight.

This document translates the approved UI designs into your stack:

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| UI | CustomTkinter (dark) |
| Charts | Matplotlib embedded via `FigureCanvasTkAgg` |
| DB | SQLite (built-in) |
| Screenshots | Pillow (grayscale + compress) |
| Window titles | pygetwindow |
| Scheduler | schedule (fixed + random) |
| Tray | pystray |
| AI | Anthropic Claude API (weekly review) |
| Config | config.json |
| Packaging | PyInstaller → single .exe |
| Reports | Markdown → auto-copied to Obsidian vault |

---

## 0. Design tokens (use everywhere)

CustomTkinter takes hex, not oklch. Use these converted values.

```python
# theme.py
BG_APP      = "#1a1b1e"   # window background (darkest)
BG_PANEL    = "#22242a"   # cards / popup body
BG_INPUT    = "#16181c"   # inputs, inset wells, table rows (even)
BG_ROW_ODD  = "#1c1e23"   # table rows (odd)
BORDER      = "#34373d"   # 1px borders / dividers
BORDER_SOFT = "#2a2c31"   # subtle dividers

TEXT        = "#e9eaec"   # primary text
TEXT_DIM    = "#a7a9ad"   # secondary text
TEXT_FAINT  = "#7e8085"   # labels, captions
TEXT_GHOST  = "#5c5e63"   # placeholder / tertiary

ACCENT      = "#3dd7c4"   # teal — primary buttons, active states
ACCENT_INK  = "#0c2622"   # text/icon on top of ACCENT
DANGER      = "#e0533d"   # destructive buttons

# Category colors (use for ALL category coding — bars, dots, charts)
CAT = {
    "Deep Work":   "#46d6b0",  # teal-green
    "Admin":       "#f0b54a",  # amber
    "Distraction": "#e0533d",  # red-orange
    "Break":       "#5aa3e8",  # blue
    "Unlogged":    "#5c5e63",  # gray
    "Unknown":     "#7e8085",
}

FONT_UI   = "Space Grotesk"   # fallback: "Segoe UI"
FONT_MONO = "JetBrains Mono"  # fallback: "Consolas" — times, numbers, labels
```

Set `ctk.set_appearance_mode("dark")`. Bundle the two fonts with the .exe (register via Windows `AddFontResourceEx`, or fall back to Segoe UI / Consolas — the design degrades gracefully).

Type scale: titles 17–24px **600/700**; body 13–15px **400/500**; mono labels 10–11px uppercase letter-spacing for section headers; big metric numbers 22–30px **600** in mono.
Corner radius: cards/popups `14`, buttons/inputs `9`, pills `999`, small chips `4`. Keep it consistent.

---

## 1. Data model (SQLite)

Two tiers: **permanent summaries** (never deleted) and **temporary raw data** (deletable per week after review).

```sql
-- Raw, deletable after weekly review
CREATE TABLE logs (
    id          INTEGER PRIMARY KEY,
    ts          TEXT NOT NULL,        -- ISO datetime the popup was answered
    task        TEXT NOT NULL,
    category    TEXT NOT NULL,        -- Deep Work | Admin | Distraction | Break | Unknown
    project     TEXT,
    duration    INTEGER NOT NULL,     -- minutes (the interval this log covers)
    was_prompt  INTEGER DEFAULT 1,    -- 1 = answered a popup, 0 = manual/same-as-last
    batch_late  INTEGER DEFAULT 0     -- 1 if logged well after the interval (honesty signal)
);
CREATE TABLE screenshots (id INTEGER PRIMARY KEY, ts TEXT, path TEXT, week INTEGER);
CREATE TABLE window_titles (id INTEGER PRIMARY KEY, ts TEXT, title TEXT, app TEXT, week INTEGER);

-- Permanent — survives raw-data deletion
CREATE TABLE week_summaries (
    week        INTEGER PRIMARY KEY,  -- ISO week number
    year        INTEGER,
    cat_hours   TEXT,                 -- JSON {category: hours}
    proj_hours  TEXT,                 -- JSON {project: hours}
    honesty     REAL,                 -- 0..1
    report_md   TEXT,                 -- the full markdown report
    created     TEXT
);
CREATE TABLE projects (name TEXT PRIMARY KEY, active INTEGER DEFAULT 1);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);  -- streak, last_task, etc.
```

Seed projects: `WooCommerce Service, HWO Content, HWO Dev, Coding-Learning, YouTube, Slack, Personal`.

`config.json`:
```json
{
  "interval_mode": "fixed",        // "fixed" | "random"
  "interval_minutes": 30,          // used in fixed mode
  "random_min": 15, "random_max": 90,
  "active_hours": ["09:00", "19:00"],
  "screenshot_enabled": true,
  "obsidian_vault": "C:/Users/you/Obsidian/Vault/FocusLog",
  "anthropic_api_key": "env:ANTHROPIC_API_KEY"
}
```

**Honesty score** (computed for the weekly review): start at 1.0; subtract for prompts dismissed without logging, for `batch_late=1` entries, and for long `Unlogged` gaps. Surface as a 0–100% bar.

---

## 2. SCREEN 1 — Popup Window

**Window:** ~400px wide, height fits content (~440px). `overrideredirect`-style minimal chrome, **always on top** (`-topmost`, True), **centered** on the active monitor. Steals focus to the text field. ESC = snooze 5 min; Enter in the field = Log It.

```
┌──────────────────────────────────────────────┐  radius 14, BG_PANEL,
│  What are you working on?                  ✕   │  1px BORDER, teal glow shadow
│                                                │
│  ┌──────────────────────────────────────────┐ │  text input, BG_INPUT,
│  │ Describe your task...                     │ │  radius 9, 15px, focused
│  └──────────────────────────────────────────┘ │
│                                                │
│  CATEGORY              PROJECT                 │  two CTkOptionMenu side by side,
│  ┌──────────────┐     ┌──────────────────┐     │  mono 10px uppercase labels above
│  │ Deep Work  ▼ │     │ WooCommerce S. ▼ │     │
│  └──────────────┘     └──────────────────┘     │
│                                                │
│  NEXT CHECK-IN                  fires at 15:12 │  label left, computed time right (teal)
│  [ 15m ][ 30m ][ 60m ][ 90m ]                  │  4 toggle buttons, active = teal fill
│                                                │
│  ┌──────────────────────────────────────────┐ │  PRIMARY button, ACCENT fill,
│  │                Log It                      │ │  ACCENT_INK text, 600
│  └──────────────────────────────────────────┘ │
│  ┌──────────────────────────────────────────┐ │  SECONDARY, transparent,
│  │              Same as Last                  │ │  1px BORDER, TEXT_DIM
│  └──────────────────────────────────────────┘ │
│  ───────────────────────────────────────────  │
│  Last: writing audit report · WooCommerce …    │  TEXT_FAINT 12px, task in TEXT_DIM
└──────────────────────────────────────────────┘
```

**Widgets / behavior**
- Title `CTkLabel` 16px 500 `TEXT_DIM`. ✕ = small bordered button, snoozes/closes the popup (the scheduler still fires next interval).
- Task field: `CTkEntry`, `BG_INPUT`, border `BORDER`, radius 9, 15px. Autofocus.
- Category + Project: two `CTkOptionMenu` in a row, equal width, each with a tiny mono uppercase label above. Dropdown values from the tables above.
- **Interval row:** 4 buttons. The selected one renders filled (`ACCENT` translucent ~16% — use `#23423d` as a solid stand-in, text `#8fe6d6`, border `ACCENT`); others transparent with `BORDER`. Selecting one updates **both** the next-fire time shown on the right **and** the scheduler's next run. Compute `fires at` = now + interval, formatted `%H:%M` mono.
- **Log It** (primary): insert a `logs` row (`duration` = selected interval, `was_prompt=1`), update `meta.last_task`, reschedule, close. **Same as Last** (secondary): copy the previous log's task/category/project, same insert, close.
- Footer: `Last: {task} · {project} · {time}` from `meta`.

In **random mode**, the scheduler picks a random gap in `[random_min, random_max]`; the four interval buttons then act as a manual override for *this* next gap only.

---

## 3. SCREEN 2 — Dashboard Window (from tray)

**Window:** ~1100×640, resizable, `BG_APP`. Opened by clicking the tray icon → "Open Dashboard". Three-column body.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ● FocusLog          Week 26 · Jun 23–29        🔥 5 day streak  [Run Weekly Review]│  top bar, 1px bottom border
├────────────────┬─────────────────────────────────────┬─────────────────────────┤
│ LEFT 220px     │ CENTER 500px                        │ RIGHT 280px             │
│                │ TODAY'S TIMELINE                    │ RECENT LOGS             │
│ ┌────────────┐ │ ┌─────────────────────────────────┐ │ ┌─────────────────────┐ │
│ │Deep Work   │ │ │█Admin█DeepWork█Dist█Brk█DeepWork…│ │ │14:30 Writing audit ▪│ │
│ │ 3.5h  ↑0.8 │ │ └─────────────────────────────────┘ │ │      WooCommerce    │ │
│ └────────────┘ │  9  10 11 12  1  2  3  4  5  6  7    │ │14:00 Standup+Slack ▪│ │
│ ┌────────────┐ │                                     │ │      Slack          │ │
│ │Distraction │ │ THIS WEEK BY PROJECT                │ │  …(8 rows, zebra)   │ │
│ │ 1.2h  ↓0.4 │ │ WooCommerce  ████████████  8.5h     │ │                     │ │
│ └────────────┘ │ HWO Content  ████████      6.0h     │ │ row: time(mono) ·   │ │
│ ┌────────────┐ │ HWO Dev      ███████       5.5h     │ │ task + project ·    │ │
│ │Admin 0.8h  │ │ YouTube      ████          3.0h     │ │ category dot        │ │
│ └────────────┘ │ Slack        ███           2.5h     │ │                     │ │
│ ┌────────────┐ │ Personal     ██            1.5h     │ │                     │ │
│ │Unlogged2.5h│ │                                     │ │                     │ │
│ └────────────┘ │                                     │ │                     │ │
└────────────────┴─────────────────────────────────────┴─────────────────────────┘
```

**Top bar**
- Left: teal rounded logo mark + "FocusLog" 17px 700.
- Center: current week label, mono `TEXT_DIM`.
- Right: streak pill (`BG_INPUT`, radius 999, 🔥 + mono number in `#f0b54a` + "day streak"), then **Run Weekly Review** primary button (`ACCENT`) → opens Screen 3.

**Left — summary cards** (`CTkFrame`, `BG_INPUT`, radius 10, **3px left border in the category color**). Each: small label, big mono metric in the category color, and a vs-yesterday delta (↑ green-teal, ↓ red for Distraction). Cards: Deep Work, Distraction, Admin, Unlogged.

**Center — Today's timeline.** A single horizontal stacked bar, segments proportional to each block's minutes across the active day (9:00–19:00 = 600 min). Color by category; label segments wider than ~8%. Below it, an hour-tick axis in faint mono.
- *Implementation:* easiest as a thin **matplotlib horizontal stacked bar** (`barh`, one row) embedded via `FigureCanvasTkAgg`, `figure.patch` and `axes` set to `BG_PANEL`, no spines, no y axis, x ticks = hours. Or hand-draw with a row of `CTkFrame`s with `fg_color` per segment and width proportional via `place(relwidth=…)`. Matplotlib is cleaner and matches your stack.

**Center — This week by project.** Horizontal bars, teal at descending opacity by rank, value in mono at the right. Matplotlib `barh` (invert y so biggest on top) or CTk frames + `CTkProgressBar`.

**Right — Recent logs.** Scrollable list (`CTkScrollableFrame`), zebra rows (`BG_INPUT` / `BG_ROW_ODD`). Each row: time (mono, `TEXT_FAINT`) · two-line task+project (task `TEXT`, project `TEXT_GHOST`, both ellipsized) · an 8px category-color square on the right. Newest first.

---

## 4. SCREEN 3 — Weekly Review Window

Triggered by **Run Weekly Review**. Flow: gather the week's logs/titles/screenshots → send to Claude → render the returned markdown + charts. Show a spinner/progress state while the API call runs.

**Window:** ~1000×680. Header "Weekly Review — Week 26" + date range. Body split left (report) / right (charts). Sticky bottom action bar.

```
┌──────────────────────────────────────────────────────────────────────┐
│ Weekly Review — Week 26                                     Jun 16–22  │
├───────────────────────────────────┬────────────────────────────────────┤
│ Honesty Score ████████████░ 84%   │ TIME BY CATEGORY                   │
│                                   │     ╭─────╮                        │
│ TIME BY CATEGORY                  │    ( 28.5 )  ▪ Deep Work     49%   │  donut + legend
│ ▪ Deep Work        14.0h · 49%    │     ╰─────╯  ▪ Admin         16%   │
│ ▪ Admin             4.5h · 16%    │   hrs logged ▪ Distraction   12%   │
│ ▪ Distraction       3.5h · 12%    │              ▪ Break          9%   │
│ ▪ Break             2.5h ·  9%    │              ▪ Unlogged      14%   │
│ ▪ Unlogged          4.0h · 14%    │                                    │
│                                   │ HOURS BY PROJECT · THIS vs LAST    │
│ TIME BY PROJECT                   │ WooCommerce  ████████ 8.5h         │  grouped bars
│ WooCommerce Service     8.5h      │              ▭▭▭▭▭▭ (last)         │
│ HWO Content             6.0h      │ HWO Content  ██████ 6.0h           │
│ … (6 rows)                        │ … (6 projects)                     │
│                                   │  ■ This week   ▭ Last week         │
│ AI OBSERVATIONS                   │                                    │
│ › Deep Work peaked Tue–Wed AM…    │                                    │
│ › YouTube distraction fell 40%…   │                                    │
│ › WooCommerce ate 30%, reactive…  │                                    │
│ › Honesty dipped — batch logging  │                                    │
│                                   │                                    │
│ ONE RECOMMENDATION                │                                    │
│ ┌───────────────────────────────┐ │                                    │
│ │ Block 9–11am no-meeting Deep  │ │                                    │  teal-tinted callout
│ │ Work — highest-honesty window │ │                                    │
│ └───────────────────────────────┘ │                                    │
├───────────────────────────────────┴────────────────────────────────────┤
│ Report saved · Copied to Obsidian ✓   Delete raw data for Week 26?      │
│                          42 logs · 14 screenshots · 38 captures         │
│                            [Yes, Delete Raw Data]  [Keep Raw Data]      │
└──────────────────────────────────────────────────────────────────────┘
```

**Left (scrollable report).** Render the Claude markdown into CTk widgets (don't show raw markdown):
- Honesty bar: label + `CTkProgressBar` (teal) + mono % .
- Category table: color dot + name + `hours · pct%` mono.
- Project table: name + hours.
- AI Observations: bullet list, teal `›` markers.
- One Recommendation: callout `CTkFrame`, teal-tinted bg (`#15302c`), teal border, soft teal text.

**Right (charts, matplotlib).**
- **Donut:** `pie` with `wedgeprops=dict(width=0.32)`, category colors, center text "28.5 / hrs logged". Figure bg `BG_PANEL`.
- **Grouped/overlaid bars:** this-week solid teal vs last-week outline, per project. Legend below.

**Bottom bar.** Left: "Report saved · Copied to Obsidian ✓". Center: deletion summary line with real counts. Right: **Yes, Delete Raw Data** (DANGER) → opens Screen 4; **Keep Raw Data** (secondary) → close.

**On generate:** write `report_md` + summaries into `week_summaries` (permanent), and copy the markdown file into the Obsidian vault path from config.

### Claude API call (weekly review)
Build a prompt from the week's data and ask for structured markdown. Suggested shape:

```python
import anthropic
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY

prompt = f"""You are analyzing one week of personal time-tracking logs.
Categories: Deep Work, Admin, Distraction, Break, Unknown.
Here is the data (JSON): {week_json}

Return markdown with EXACTLY these sections:
## Time by Category   (table: category | hours | %)
## Time by Project    (table: project | hours)
## AI Observations    (3–4 bullet points, specific, reference days/projects)
## One Recommendation (a single concrete, actionable change)
Also state an Honesty Score 0-100% based on dismissed prompts, late batch-logging, and unlogged gaps.
Be direct and concise. No preamble."""

msg = client.messages.create(
    model="claude-sonnet-4-5",
    max_tokens=1500,
    messages=[{"role": "user", "content": prompt}],
)
report_md = msg.content[0].text
```

Parse the category/project tables back out (or have the model also return a small JSON block) to drive the charts; keep the prose for the report panel.

---

## 5. SCREEN 4 — Delete Confirmation Dialog

Modal `CTkToplevel`, ~380px, centered over the review window with a dimmed/blurred backdrop (simulate with a semi-transparent full-window overlay frame). **Always confirm before destroying raw data.**

```
┌────────────────────────────────────────┐
│  ┌──┐  Delete Raw Data?                 │  amber ⚠️ tile + 17px 600 title
│  │⚠️│  This will permanently delete 42  │
│  └──┘  log entries, 14 screenshots, and │  body TEXT_DIM 13px
│        38 window title captures for     │
│        Week 26. Your report and summary │
│        stats are already saved and will │
│        not be affected.                 │
│                                         │
│  ┌────────────────────────────────────┐ │
│  │       Yes, Delete Everything       │ │  DANGER button
│  └────────────────────────────────────┘ │
│  ┌────────────────────────────────────┐ │
│  │              Cancel                │ │  secondary button
│  └────────────────────────────────────┘ │
│            This cannot be undone         │  TEXT_GHOST 11px, centered
└────────────────────────────────────────┘
```

- ⚠️ tile: 38px rounded square, amber-tinted bg (`#3a2f17`), emoji.
- **Yes, Delete Everything** (DANGER): `DELETE FROM logs/screenshots/window_titles WHERE week=26`, delete screenshot files from disk, then close both this and the review window. Leave `week_summaries` untouched.
- **Cancel** / `This cannot be undone` caption.

---

## 6. Background services (no UI, but the app depends on them)

- **Scheduler (`schedule`)** on a daemon thread. Fixed mode → every `interval_minutes`. Random mode → after each answer, schedule one-shot at `now + randint(random_min, random_max)`. Only fire inside `active_hours`. Firing = show Screen 1 on the main thread (use a thread-safe queue / `after()`).
- **Capture on fire:** Pillow grayscale screenshot (compressed JPEG) + pygetwindow active/open titles → `screenshots` / `window_titles` with the current ISO week. These feed the weekly review and are the deletable raw data.
- **Tray (`pystray`):** icon menu = Open Dashboard · Log Now (force popup) · Pause 1h · Run Weekly Review · Quit. Left-click → dashboard.
- **Streak:** increment in `meta` when a day has ≥1 honest log; reset on a fully empty active day.

---

## 7. Build order (suggested)

1. SQLite schema + `config.json` + `theme.py` tokens.
2. Screen 1 popup (static), then wire Log It / Same as Last → DB.
3. Scheduler + tray → popup fires on interval; capture screenshots/titles.
4. Screen 2 dashboard reading real DB data (cards → timeline → project bars → recent logs).
5. Screen 3 weekly review: aggregate query → Claude call → render report + matplotlib charts → save summary + Obsidian copy.
6. Screen 4 delete dialog wired to raw-data purge.
7. PyInstaller one-file build; bundle fonts + tray icon.

**Definition of done:** popup fires on schedule and logs to DB; tray opens a dashboard that reflects real logs; weekly review produces a Claude report with charts, saves to Obsidian, and offers raw-data deletion behind a confirm dialog. All screens match the dark theme tokens above.

---

*The visual reference for all four screens is `Attention Tracker.dc.html` in this project — open it for exact spacing, colors, and component layout.*
