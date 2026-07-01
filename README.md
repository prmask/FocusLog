# FocusLog

A personal attention-tracking desktop app for Windows. A small popup interrupts you at fixed or random intervals to ask what you're doing; you log it honestly. A dashboard and an AI-generated weekly review turn that into
insight.

## Features

- **Check-in popup** — fires on a timer, asks what you're working on, tags it with a category and project.
- **Dashboard** — today's timeline, this week's hours by project, recent logs, and a daily streak.
- **Weekly review** — sends the week's logs to Claude and gets back a markdown report (time by category/project, observations, one concrete recommendation), rendered with charts.
- **Honesty score** — tracks dismissed prompts, late batch-logging, and unlogged gaps.
- **Screenshot + window-title capture** — lightweight, grayscale, feeds the weekly review; deletable per week after review.
- **Tray icon** — open the dashboard, force a check-in, pause for an hour, or run the weekly review, without keeping a window open.
- **Obsidian export** — weekly reports are copied straight into your vault.

## Tech stack

| Layer         | Choice                                                                       |
| ------------- | ---------------------------------------------------------------------------- |
| Language      | Python 3.11+                                                                 |
| UI            | [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (dark theme) |
| Charts        | Matplotlib, embedded via `FigureCanvasTkAgg`                                 |
| Database      | SQLite (built-in)                                                            |
| Screenshots   | Pillow                                                                       |
| Window titles | pygetwindow                                                                  |
| Scheduling    | `schedule`                                                                   |
| Tray icon     | `pystray`                                                                    |
| AI reports    | Anthropic Claude API                                                         |

## Requirements

- Windows (screenshot and window-title capture rely on Windows-only APIs; the UI itself runs cross-platform)
- Python 3.11+

## Setup

```bash
git clone https://github.com/<your-username>/focuslog.git
cd focuslog

pip install customtkinter pillow pystray pygetwindow schedule anthropic matplotlib

cp config.example.json config.json
# edit config.json: set your Obsidian vault path, adjust interval/active hours
```

Weekly reviews call the Claude API, so set an API key:

```bash
setx ANTHROPIC_API_KEY "your-key-here"     # Windows, persists across sessions
# or, for the current shell only:
set ANTHROPIC_API_KEY=your-key-here
```

The SQLite database (`focuslog.db`) is created automatically at the project root on first run.

## Running

```bash
# Full app — tray icon + scheduler + popup + dashboard
python src/main.py
# or on Windows:
run_app.bat
```

Individual screens can be run standalone for quick iteration — each opens in its own hidden root window and exits when closed:

```bash
python src/popup.py       # check-in popup only
python src/dashboard.py   # dashboard only
run_popup.bat             # same as popup.py
run_dashboard.bat         # same as dashboard.py
```

Seed today's database with realistic sample logs (skips if today already has entries):

```bash
python src/seed_data.py
run_seed.bat
```

## Project layout

| File                   | Responsibility                                                                                   |
| ---------------------- | ------------------------------------------------------------------------------------------------ |
| `src/main.py`          | Entry point — wires the scheduler, tray, and popup/dashboard windows together via a shared queue |
| `src/scheduler.py`     | Interval timing (fixed or random), pausing, active-hours guard                                   |
| `src/popup.py`         | Check-in popup window                                                                            |
| `src/dashboard.py`     | Dashboard window                                                                                 |
| `src/weekly_review.py` | Aggregates the week, calls Claude, renders the report + charts                                   |
| `src/delete_dialog.py` | Confirmation dialog for purging a week's raw data                                                |
| `src/capture.py`       | Screenshot + window-title capture, best-effort, fired alongside each popup                       |
| `src/db.py`            | All SQLite access                                                                                |
| `src/config.py`        | Reads `config.json` once at startup                                                              |
| `src/theme.py`         | Color tokens, fonts, categories, project list                                                    |
| `src/chart_style.py`   | Shared matplotlib styling helpers                                                                |
| `src/tray.py`          | System tray icon and menu                                                                        |
| `src/seed_data.py`     | One-shot script to seed sample logs for today                                                    |

See `CLAUDE.md` for the full architecture notes and data model, and `FocusLog Design Reference.html` for the original visual spec.

## Data & privacy

Everything is stored locally in `focuslog.db` — no data leaves your machine except the aggregated week summary sent to Claude when you run a weekly review. Raw logs, screenshots, and window titles for a week can be delete
d after the review; the generated report and summary stats are kept permanently.

## License

Personal project — no license specified.
