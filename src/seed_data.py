"""
Wipes today's logs and inserts ~10 realistic sample entries.
Safe to re-run any number of times during development.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from datetime import date
import db

TODAY = date.today().isoformat()

# (HH:MM, task, category, project, duration_minutes)
SAMPLE_LOGS = [
    ("09:00", "Reviewed last week's WooCommerce audit notes, planned today's fixes", "Deep Work",   "WooCommerce Service", 60),
    ("10:00", "Fixed Razorpay webhook signature mismatch — tested in sandbox",       "Deep Work",   "WooCommerce Service", 60),
    ("11:00", "Replied to 4 client emails, chased invoice from March",               "Admin",       "WooCommerce Service", 30),
    ("11:30", "HWO newsletter outline — picked 3 topics, drafted intro paragraph",   "Deep Work",   "HWO Content",         60),
    ("12:30", "Lunch + short walk",                                                  "Break",       "Personal",            45),
    ("13:15", "Watched 2 YouTube videos on FastAPI background tasks — went off-rail", "Distraction", "YouTube",             45),
    ("14:00", "FastAPI course: dependency injection module, took notes",             "Deep Work",   "Coding-Learning",     60),
    ("15:00", "Standup call with HWO team, updated task board",                      "Admin",       "Slack",               30),
    ("15:30", "Drafted HWO Dev sprint plan, broke tickets into subtasks",            "Deep Work",   "HWO Dev",             60),
    ("16:30", "Coffee break, checked personal messages",                             "Break",       "Personal",            15),
    ("16:45", "Slack — answered 3 WooCommerce client support questions",             "Admin",       "Slack",               30),
]


def main():
    db.init_db()
    conn = db.get_conn()

    deleted = conn.execute(
        "DELETE FROM logs WHERE ts LIKE ?", (f"{TODAY}%",)
    ).rowcount
    conn.commit()
    conn.close()

    if deleted:
        print(f"Cleared {deleted} existing log(s) for {TODAY}.")

    for time_str, task, category, project, duration in SAMPLE_LOGS:
        ts = f"{TODAY}T{time_str}:00"
        db.insert_log(ts, task, category, project, duration, was_prompt=1, batch_late=0)
        print(f"  {time_str}  [{category:<12}]  {task[:60]}")

    print(f"\nInserted {len(SAMPLE_LOGS)} logs for {TODAY}.")


if __name__ == "__main__":
    main()
