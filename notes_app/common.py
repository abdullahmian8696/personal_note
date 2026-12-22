"""Small helpers shared by several modules (notes, versions, tasks, reminders, ...)."""
import sqlite3
from datetime import date, datetime, timedelta

from flask import abort, g, request, url_for

from .db import get_db

# Every "normal" query adds this condition, so notes in the Trash are hidden.
ACTIVE = "deleted_at IS NULL"

PRIORITIES = {0: "None", 1: "Low", 2: "Medium", 3: "High"}


def get_own_note(note_id: int, in_trash: bool = False) -> sqlite3.Row:
    """Fetch a note only if it belongs to the logged-in user.

    The user_id is part of the WHERE clause, so another user's note is simply
    "not found" (404). Changing the id in the URL therefore reveals nothing.
    in_trash=False finds active notes, in_trash=True finds notes in the Trash.
    """
    state = "deleted_at IS NOT NULL" if in_trash else ACTIVE
    note = get_db().execute(
        f"SELECT * FROM notes WHERE id = ? AND user_id = ? AND {state}",
        (note_id, g.user["id"]),
    ).fetchone()
    if note is None:
        abort(404)
    return note


def safe_next(target: str | None, default: str = "notes.list_notes") -> str:
    """Only allow redirects inside our own site ("/notes/..."), never to
    another website ("https://evil.com" or "//evil.com")."""
    if (target and target.startswith("/") and not target.startswith("//")
            and "\\" not in target):
        return target
    return url_for(default)


def read_priority(value: str | None) -> int:
    try:
        number = int(value or 0)
    except ValueError:
        return 0
    return number if number in PRIORITIES else 0


def tz_minutes() -> int:
    """The visitor's time-zone offset in minutes (like JavaScript's getTimezoneOffset:
    -300 for Pakistan). app.js stores it in a cookie; 0 (UTC) if missing or invalid."""
    try:
        minutes = int(request.cookies.get("tz_offset", "0"))
    except ValueError:
        return 0
    return minutes if -840 <= minutes <= 840 else 0


def local_date(utc_text: str, offset_minutes: int) -> date:
    """'2026-12-20 21:30:00' (UTC) -> the date on the user's own calendar."""
    utc = datetime.strptime(utc_text[:19], "%Y-%m-%d %H:%M:%S")
    return (utc - timedelta(minutes=offset_minutes)).date()


def utc_range_for_local_days(first: date, days: int, offset_minutes: int) -> tuple[str, str]:
    """UTC start/end strings covering `days` local days starting at `first`."""
    start = datetime.combine(first, datetime.min.time()) + timedelta(minutes=offset_minutes)
    end = start + timedelta(days=days)
    fmt = "%Y-%m-%d %H:%M:%S"
    return start.strftime(fmt), end.strftime(fmt)
