"""Dashboard numbers, calculated in plain Python.

`compute_dashboard` takes the user's notes and returns everything the dashboard
shows. It does not touch the database or Flask, so it is easy to test.
"""
from collections import Counter
from datetime import date, datetime, timedelta

from .categories import CATEGORIES

DB_FORMAT = "%Y-%m-%d %H:%M:%S"


def _day(timestamp: str) -> date:
    return datetime.strptime(timestamp, DB_FORMAT).date()


def word_count(text: str) -> int:
    return len(text.split())


def compute_dashboard(notes: list, today: date, weekly_goal: int) -> dict:
    """Summarise a user's notes.

    notes: rows with keys content, pinned, category, created_at
    today: the date the "last 7 days" chart ends on
    weekly_goal: how many notes the user wants to write per week
    """
    total = len(notes)
    created_per_day = Counter(_day(n["created_at"]) for n in notes)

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
        "words": sum(word_count(n["content"]) for n in notes),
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
