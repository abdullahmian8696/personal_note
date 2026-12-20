"""Due dates for notes (turning a note into a task with a deadline).

Times are always stored in UTC in the database ("2026-12-20 13:30:00").
The browser sends the local time the user picked plus its time-zone offset,
and we convert it to UTC here. The page then shows a live countdown in the
user's own time zone (static/app.js).
"""
from datetime import datetime, timedelta, timezone

from flask import Flask

DB_FORMAT = "%Y-%m-%d %H:%M:%S"
INPUT_FORMAT = "%Y-%m-%dT%H:%M"          # what <input type="datetime-local"> sends
SOON = timedelta(hours=24)                # "due soon" = within the next 24 hours


def utc_now() -> datetime:
    """The current time in UTC, without tzinfo (same style as the database)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_due(value: str | None, offset: str | None) -> tuple[str | None, str | None]:
    """Turn the form's local date/time into a UTC database string.

    value:  "2026-12-20T18:30" (local time) or "" for no deadline
    offset: minutes between UTC and local time, from JavaScript's
            getTimezoneOffset() (e.g. -300 for Pakistan, UTC+5)
    Returns (db_value, error). db_value is None when there is no deadline.
    """
    value = (value or "").strip()
    if not value:
        return None, None
    try:
        local = datetime.strptime(value, INPUT_FORMAT)
    except ValueError:
        return None, "Please enter a valid due date."
    try:
        minutes = int(offset or 0)
    except ValueError:
        minutes = 0
    if not -840 <= minutes <= 840:        # real time zones are within ±14 hours
        minutes = 0
    utc = local + timedelta(minutes=minutes)
    if not 2000 <= utc.year <= 2100:
        return None, "Due date must be between the years 2000 and 2100."
    return utc.strftime(DB_FORMAT), None


def deadline_status(due_at: str | None, completed_at: str | None,
                    now: datetime) -> str | None:
    """'done', 'overdue', 'soon' (within 24 h), 'later', or None (no deadline)."""
    if not due_at:
        return None
    if completed_at:
        return "done"
    due = datetime.strptime(due_at, DB_FORMAT)
    if due < now:
        return "overdue"
    if due - now <= SOON:
        return "soon"
    return "later"


def init_app(app: Flask) -> None:
    # Templates can call deadline(note) to get the note's status.
    app.jinja_env.globals["deadline"] = lambda note: deadline_status(
        note["due_at"], note["completed_at"], utc_now())
