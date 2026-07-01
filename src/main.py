"""
FocusLog — application entry point.

Architecture:
  Main thread  : hidden CTk root; polls app_queue every 500 ms via root.after()
  Scheduler    : daemon thread; puts 'show_popup' into app_queue on interval
  Tray         : daemon thread (pystray); puts events into app_queue on menu actions
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import queue
import threading
import customtkinter as ctk

import db
import config as cfg
from popup import PopupWindow
from scheduler import Scheduler
from tray import create_tray
from dashboard import DashboardWindow
from weekly_review import WeeklyReviewWindow

ctk.set_appearance_mode("dark")


def main():
    db.init_db()
    config = cfg.load()

    app_queue: queue.Queue = queue.Queue()

    scheduler = Scheduler(app_queue, config)
    scheduler.start()

    # Hidden root window — never shown, but tkinter needs it as the mainloop owner
    root = ctk.CTk()
    root.withdraw()
    root.title("FocusLog")
    # Prevent the hidden window from appearing in the taskbar
    root.wm_attributes("-alpha", 0)

    active_popup:     list[PopupWindow | None]          = [None]
    active_dashboard: list[DashboardWindow | None]      = [None]
    active_review:    list[WeeklyReviewWindow | None]   = [None]

    def show_popup():
        # If one is already open, just bring it to the front
        if active_popup[0] is not None:
            try:
                if active_popup[0].winfo_exists():
                    active_popup[0].lift()
                    active_popup[0].focus_force()
                    return
            except Exception:
                pass
            active_popup[0] = None

        def on_log(task, category, project, duration):
            scheduler.reschedule(duration)
            active_popup[0] = None

        def on_snooze():
            active_popup[0] = None

        popup = PopupWindow(
            master=root,
            default_interval=config["interval_minutes"],
            on_log=on_log,
            on_snooze=on_snooze,
        )
        active_popup[0] = popup

    def open_weekly_review():
        if active_review[0] is not None:
            try:
                if active_review[0].winfo_exists():
                    active_review[0].lift()
                    active_review[0].focus_force()
                    return
            except Exception:
                pass
            active_review[0] = None
        win = WeeklyReviewWindow(master=root)
        active_review[0] = win

    def open_dashboard():
        if active_dashboard[0] is not None:
            try:
                if active_dashboard[0].winfo_exists():
                    active_dashboard[0].lift()
                    active_dashboard[0].focus_force()
                    return
            except Exception:
                pass
            active_dashboard[0] = None
        win = DashboardWindow(master=root, on_weekly_review=open_weekly_review)
        active_dashboard[0] = win

    def poll_queue():
        try:
            while True:
                event = app_queue.get_nowait()
                if event == "show_popup":
                    show_popup()
                elif event == "open_dashboard":
                    open_dashboard()
                elif event == "open_weekly_review":
                    open_weekly_review()
                elif event == "quit":
                    root.quit()
                    return
        except queue.Empty:
            pass
        root.after(500, poll_queue)

    tray = create_tray(app_queue, scheduler)
    tray_thread = threading.Thread(target=tray.run, daemon=True, name="tray")
    tray_thread.start()

    root.after(500, poll_queue)
    root.mainloop()

    try:
        tray.stop()
    except Exception:
        pass


if __name__ == "__main__":
    main()
