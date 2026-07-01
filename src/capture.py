"""Screenshot + window-title capture, fired alongside each popup.

Feeds the weekly review and is the deletable raw data purged by
delete_dialog.DeleteRawDataDialog. Both steps are best-effort: missing
optional deps (Pillow, pygetwindow) or a failed grab must never take down
the scheduler thread that calls this.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from datetime import datetime
from pathlib import Path

import db

SCREENSHOT_DIR = Path(__file__).parent.parent / "screenshots"


def capture(config: dict):
    """Grab a grayscale screenshot + open window titles, tagged with the current ISO week."""
    now = datetime.now()
    ts = now.isoformat(timespec="seconds")
    week = now.isocalendar()[1]

    if config.get("screenshot_enabled", True):
        _capture_screenshot(ts, week)
    _capture_window_titles(ts, week)


def _capture_screenshot(ts, week):
    try:
        from PIL import ImageGrab
    except ImportError:
        return
    try:
        img = ImageGrab.grab().convert("L")  # grayscale
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        path = SCREENSHOT_DIR / f"{ts.replace(':', '-')}.jpg"
        img.save(path, "JPEG", quality=55)
        db.insert_screenshot(ts, str(path), week)
    except Exception:
        pass


def _capture_window_titles(ts, week):
    try:
        import pygetwindow as gw
    except Exception:
        return
    try:
        active = gw.getActiveWindow()
        active_title = active.title if active and active.title else ""
        if active_title:
            db.insert_window_title(ts, active_title, "", week)
        for w in gw.getAllWindows():
            if w.title and w.title != active_title:
                db.insert_window_title(ts, w.title, "", week)
    except Exception:
        pass
