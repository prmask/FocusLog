import sqlite3
import json
import os
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "focuslog.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.executescript("""
        CREATE TABLE IF NOT EXISTS logs (
            id          INTEGER PRIMARY KEY,
            ts          TEXT NOT NULL,
            task        TEXT NOT NULL,
            category    TEXT NOT NULL,
            project     TEXT,
            duration    INTEGER NOT NULL,
            was_prompt  INTEGER DEFAULT 1,
            batch_late  INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS screenshots (
            id      INTEGER PRIMARY KEY,
            ts      TEXT,
            path    TEXT,
            week    INTEGER
        );

        CREATE TABLE IF NOT EXISTS window_titles (
            id      INTEGER PRIMARY KEY,
            ts      TEXT,
            title   TEXT,
            app     TEXT,
            week    INTEGER
        );

        CREATE TABLE IF NOT EXISTS week_summaries (
            week        INTEGER PRIMARY KEY,
            year        INTEGER,
            cat_hours   TEXT,
            proj_hours  TEXT,
            honesty     REAL,
            report_md   TEXT,
            created     TEXT
        );

        CREATE TABLE IF NOT EXISTS projects (
            name    TEXT PRIMARY KEY,
            active  INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS meta (
            key     TEXT PRIMARY KEY,
            value   TEXT
        );
    """)

    seed_projects = [
        "WooCommerce Service",
        "HWO Content",
        "HWO Dev",
        "Coding-Learning",
        "YouTube",
        "Slack",
        "Personal",
    ]
    for p in seed_projects:
        c.execute("INSERT OR IGNORE INTO projects (name) VALUES (?)", (p,))

    conn.commit()
    conn.close()


def get_meta(key, default=None):
    conn = get_conn()
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_meta(key, value):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def get_last_log():
    conn = get_conn()
    row = conn.execute(
        "SELECT task, category, project, ts FROM logs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def insert_log(ts, task, category, project, duration, was_prompt=1, batch_late=0):
    conn = get_conn()
    conn.execute(
        """INSERT INTO logs (ts, task, category, project, duration, was_prompt, batch_late)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (ts, task, category, project, duration, was_prompt, batch_late),
    )
    conn.commit()
    conn.close()


def get_active_projects():
    conn = get_conn()
    rows = conn.execute("SELECT name FROM projects WHERE active=1 ORDER BY name").fetchall()
    conn.close()
    return [r["name"] for r in rows]


def insert_screenshot(ts, path, week):
    conn = get_conn()
    conn.execute(
        "INSERT INTO screenshots (ts, path, week) VALUES (?, ?, ?)", (ts, path, week)
    )
    conn.commit()
    conn.close()


def insert_window_title(ts, title, app, week):
    conn = get_conn()
    conn.execute(
        "INSERT INTO window_titles (ts, title, app, week) VALUES (?, ?, ?, ?)",
        (ts, title, app, week),
    )
    conn.commit()
    conn.close()


def delete_week_raw_data(week, wk_start, wk_end):
    """Purge raw data (logs, screenshots, window_titles) for one week.

    `wk_start`/`wk_end` (date) bound the `logs` delete since that table has no
    `week` column — must match the predicate used to compute the raw-data
    counts shown in the weekly review, or counts and deletes will disagree.
    `week_summaries` is never touched here; it's the permanent record.
    Returns the screenshot file paths so the caller can unlink them from disk.
    """
    conn = get_conn()
    paths = [
        r["path"] for r in conn.execute(
            "SELECT path FROM screenshots WHERE week=?", (week,)
        ).fetchall()
    ]
    conn.execute(
        "DELETE FROM logs WHERE date(ts) >= ? AND date(ts) <= ?",
        (wk_start.isoformat(), wk_end.isoformat()),
    )
    conn.execute("DELETE FROM screenshots WHERE week=?", (week,))
    conn.execute("DELETE FROM window_titles WHERE week=?", (week,))
    conn.commit()
    conn.close()
    return paths


if __name__ == "__main__":
    init_db()
    print(f"Database initialised at {DB_PATH}")
