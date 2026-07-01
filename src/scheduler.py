import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import random
import threading
import time
import queue
from datetime import datetime, timedelta

import capture


class Scheduler:
    """
    Daemon thread that fires 'show_popup' events on an interval, only during
    configured active hours. Fixed mode uses `interval_minutes` every time;
    random mode redraws a gap in [random_min, random_max] after each fire.
    A screenshot + window-title capture runs alongside every fire.
    """

    def __init__(self, app_queue: queue.Queue, config: dict):
        self._queue = app_queue
        self._config = config
        self._mode = config.get("interval_mode", "fixed")
        self._interval_sec = config["interval_minutes"] * 60
        self._random_min = config.get("random_min", 15)
        self._random_max = config.get("random_max", 90)
        self._active_start, self._active_end = self._parse_hours(config["active_hours"])
        self._next_fire = datetime.now() + timedelta(seconds=self._next_interval_sec())
        self._pause_until: datetime | None = None
        self._running = False
        self._thread = threading.Thread(target=self._loop, daemon=True, name="scheduler")

    # ── Public API ─────────────────────────────────────────────────────────

    def start(self):
        self._running = True
        self._thread.start()

    def stop(self):
        self._running = False

    def fire_now(self):
        """Trigger a popup immediately and reset the next interval from now."""
        self._queue.put("show_popup")
        self._capture()
        self._next_fire = datetime.now() + timedelta(seconds=self._next_interval_sec())

    def reschedule(self, minutes: int):
        """Override the next fire time (called when the user picks an interval in the popup).

        This is a one-shot override for the upcoming gap only — the fire after
        that recomputes from `interval_mode` as usual (fixed or a fresh random draw).
        """
        self._next_fire = datetime.now() + timedelta(minutes=minutes)

    def pause(self, minutes: int = 60):
        self._pause_until = datetime.now() + timedelta(minutes=minutes)
        self._next_fire = self._pause_until + timedelta(seconds=self._next_interval_sec())

    def next_fire_time(self) -> datetime:
        return self._next_fire

    # ── Internal ───────────────────────────────────────────────────────────

    def _loop(self):
        while self._running:
            now = datetime.now()
            paused = self._pause_until and now < self._pause_until
            if not paused and now >= self._next_fire and self._in_active_hours(now):
                self._queue.put("show_popup")
                self._capture()
                self._next_fire = now + timedelta(seconds=self._next_interval_sec())
            time.sleep(5)

    def _next_interval_sec(self) -> int:
        if self._mode == "random":
            return random.randint(self._random_min, self._random_max) * 60
        return self._interval_sec

    def _capture(self):
        try:
            capture.capture(self._config)
        except Exception:
            pass

    def _in_active_hours(self, now: datetime) -> bool:
        t = now.time()
        return self._active_start <= t <= self._active_end

    @staticmethod
    def _parse_hours(active_hours: list[str]):
        from datetime import time as dt_time
        def parse(s):
            h, m = map(int, s.split(":"))
            return dt_time(h, m)
        return parse(active_hours[0]), parse(active_hours[1])
