"""Dashboard numbers, calculated in plain Python.

`compute_dashboard` takes the user's notes and returns everything the dashboard
shows. It does not touch the database or Flask, so it is easy to test.
"""
from collections import Counter
from datetime import date, datetime, timedelta

from .categories import CATEGORIES

DB_FORMAT = "%Y-%m-%d %H:%M:%S"


def _day(timestamp: str, offset_minutes: int = 0) -> date:
    """UTC database time -> date on the user's own calendar (offset like JavaScript's
    getTimezoneOffset: -300 for UTC+5)."""
    moment = datetime.strptime(timestamp[:19], DB_FORMAT)
    return (moment - timedelta(minutes=offset_minutes)).date()


def word_count(text: str) -> int:
    return len(text.split())


def _locked(note) -> bool:
    return "locked" in note.keys() and bool(note["locked"])


def compute_dashboard(notes: list, today: date, weekly_goal: int, offset_minutes: int = 0) -> dict:
    """Summarise a user's notes.

    notes: rows with keys content, pinned, category, created_at
    today: the date the "last 7 days" chart ends on (in the user's time zone)
    weekly_goal: how many notes the user wants to write per week
    offset_minutes: the user's time zone, so a note written at 2 a.m. counts on the right day
    """
    total = len(notes)
    created_per_day = Counter(_day(n["created_at"], offset_minutes) for n in notes)

    # Bar chart: one bar per day for the last 7 days (oldest first).
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    week = [{"date": d, "label": d.strftime("%a"), "count": created_per_day[d]} for d in days]
    peak = max([day["count"] for day in week] + [1])
    for day in week:
        day["percent"] = round(day["count"] / peak * 100)

    this_week = sum(day["count"] for day in week)
    last_week = sum(created_per_day[today - timedelta(days=i)] for i in range(7, 14))

    # Category breakdown (progress bars).
    per_category = Counter(n["category"] for n in notes)
    categories = [
        {"key": key, "label": label, "count": per_category[key],
         "percent": round(per_category[key] / total * 100) if total else 0}
        for key, label in CATEGORIES.items()
    ]

    goal_ratio = min(this_week / weekly_goal, 1) if weekly_goal > 0 else 0

    return {
        "total": total,
        "pinned": sum(1 for n in notes if n["pinned"]),
        "words": sum(word_count(n["content"]) for n in notes if not _locked(n)),
        "week": week,
        "this_week": this_week,
        "last_week": last_week,
        "change": this_week - last_week,
        "categories": categories,
        "goal": weekly_goal,
        "goal_ratio": goal_ratio,
        "goal_percent": round(goal_ratio * 100),
        "goal_left": max(weekly_goal - this_week, 0),
    }


WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def monthly(notes: list, done_times: list[str], today: date, offset_minutes: int = 0,
            months: int = 6) -> list[dict]:
    """Notes created and tasks completed per month, for the last `months` months."""
    created = Counter(_day(n["created_at"], offset_minutes).strftime("%Y-%m") for n in notes)
    done = Counter(_day(t, offset_minutes).strftime("%Y-%m") for t in done_times)
    keys = []
    year, month = today.year, today.month
    for _ in range(months):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    keys.reverse()
    peak = max([created[k] + done[k] for k in keys] + [1])
    return [{"key": k, "label": date(int(k[:4]), int(k[5:]), 1).strftime("%b"),
             "created": created[k], "done": done[k],
             "percent": round((created[k] + done[k]) / peak * 100),
             "created_percent": round(created[k] / peak * 100),
             "done_percent": round(done[k] / peak * 100)} for k in keys]


def insights(notes: list, tasks: list, offset_minutes: int = 0) -> list[str]:
    """A few sentences that explain the numbers (not just decorations)."""
    out = []
    if notes:
        days = Counter(_day(n["created_at"], offset_minutes).weekday() for n in notes)
        best, count = days.most_common(1)[0]
        if count >= 2:
            out.append(f"You write most on {WEEKDAY_NAMES[best]}s ({count} notes).")
        categories = Counter(n["category"] for n in notes)
        top, top_count = categories.most_common(1)[0]
        out.append(f"{CATEGORIES.get(top, top)} is your biggest category "
                   f"({round(top_count / len(notes) * 100)}% of notes).")
    with_due = [t for t in tasks if t["due_at"] and t["done_at"]]
    if with_due:
        on_time = sum(1 for t in with_due if t["done_at"] <= t["due_at"])
        out.append(f"You finished {round(on_time / len(with_due) * 100)}% of tasks with a "
                   f"deadline on time.")
    open_tasks = [t for t in tasks if not t["done_at"]]
    if open_tasks:
        high = sum(1 for t in open_tasks if t["priority"] == 3)
        out.append(f"{len(open_tasks)} open task{'s' if len(open_tasks) != 1 else ''}"
                   + (f", {high} with high priority." if high else "."))
    return out
