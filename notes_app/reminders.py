"""Reminders, stored on the server (they do not depend on an open browser tab).

A reminder has a time (UTC) and can repeat daily, weekly or monthly.
"Due" reminders are simply those whose time has passed and that were not
dismissed: they are calculated on the server for every page (the bell icon),
and the browser asks /reminders/due.json every minute to show notifications.
- Snooze:  move the time later (10 min, 1 hour, tomorrow 09:00).
- Dismiss: one-off reminders are closed; repeating ones jump to their next time.
`flask --app notes_app due-reminders` lists due reminders for a scheduled job.
"""
import calendar
from datetime import datetime, timedelta

import click
from flask import (
    Blueprint,
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.cli import with_appcontext

from .auth import login_required
from .common import ACTIVE, get_own_note, safe_next, tz_minutes
from .db import get_db
from .deadlines import DB_FORMAT, parse_due, utc_now

bp = Blueprint("reminders", __name__)

REPEATS = {"none": "Once", "daily": "Every day", "weekly": "Every week", "monthly": "Every month"}


def add_months(moment: datetime, months: int) -> datetime:
    month = moment.month - 1 + months
    year, month = moment.year + month // 12, month % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])   # 31 Jan + 1 month = 28/29 Feb
    return moment.replace(year=year, month=month, day=day)


def next_occurrence(remind_at: str, repeat: str, now: datetime) -> str | None:
    """Next time after `now` for a repeating reminder (None for one-off reminders)."""
    moment = datetime.strptime(remind_at, DB_FORMAT)
    if repeat == "none":
        return None
    while moment <= now:
        if repeat == "daily":
            moment += timedelta(days=1)
        elif repeat == "weekly":
            moment += timedelta(weeks=1)
        else:
            moment = add_months(moment, 1)
    return moment.strftime(DB_FORMAT)


def due_reminders(user_id: int):
    return get_db().execute(
        "SELECT reminders.*, notes.title FROM reminders JOIN notes ON notes.id = reminders.note_id"
        f" WHERE reminders.user_id = ? AND reminders.dismissed_at IS NULL AND notes.{ACTIVE}"
        " AND reminders.remind_at <= ? ORDER BY reminders.remind_at",
        (user_id, utc_now().strftime(DB_FORMAT))).fetchall()


def get_own_reminder(reminder_id: int):
    row = get_db().execute("SELECT * FROM reminders WHERE id = ? AND user_id = ?",
                           (reminder_id, g.user["id"])).fetchone()
    if row is None:
        abort(404)
    return row


def reminders_for_note(note_id: int):
    return get_db().execute(
        "SELECT * FROM reminders WHERE note_id = ? AND user_id = ? AND dismissed_at IS NULL"
        " ORDER BY remind_at", (note_id, g.user["id"])).fetchall()


@bp.app_context_processor
def bell() -> dict:
    user = g.get("user")
    return {"due_reminders": due_reminders(user["id"]) if user else []}


@bp.route("/reminders")
@login_required
def overview():
    db = get_db()
    now = utc_now().strftime(DB_FORMAT)
    upcoming = db.execute(
        "SELECT reminders.*, notes.title FROM reminders JOIN notes ON notes.id = reminders.note_id"
        f" WHERE reminders.user_id = ? AND reminders.dismissed_at IS NULL AND notes.{ACTIVE}"
        " AND reminders.remind_at > ? ORDER BY reminders.remind_at LIMIT 50",
        (g.user["id"], now)).fetchall()
    return render_template("reminders/overview.html", due=due_reminders(g.user["id"]),
                           upcoming=upcoming, repeats=REPEATS)


@bp.route("/reminders/due.json")
@login_required
def due_json():
    rows = due_reminders(g.user["id"])
    return jsonify(count=len(rows), notify=bool(g.user["notify_browser"]), reminders=[
        {"id": r["id"], "note_id": r["note_id"], "title": r["title"], "repeat": r["repeat"],
         "remind_at": r["remind_at"].replace(" ", "T") + "Z",
         "url": url_for("notes.view", note_id=r["note_id"])} for r in rows])


@bp.route("/notes/<int:note_id>/reminders", methods=("POST",))
@login_required
def create(note_id: int):
    get_own_note(note_id)
    remind_at, error = parse_due(request.form.get("remind_at"), request.form.get("tz_offset"))
    repeat = request.form.get("repeat", "none")
    if not remind_at and not error:
        error = "Choose a date and time for the reminder."
    if repeat not in REPEATS:
        error = "Choose how often the reminder repeats."
    if not error and remind_at < (utc_now() - timedelta(minutes=1)).strftime(DB_FORMAT) \
            and repeat == "none":
        error = "A one-time reminder must be in the future."
    if error:
        flash(error, "error")
    else:
        if repeat != "none":                       # a past start time rolls forward
            remind_at = next_occurrence(remind_at, repeat, utc_now() - timedelta(minutes=1))
        db = get_db()
        db.execute("INSERT INTO reminders (note_id, user_id, remind_at, repeat) VALUES (?, ?, ?, ?)",
                   (note_id, g.user["id"], remind_at, repeat))
        db.commit()
        flash("Reminder set.", "success")
    return redirect(url_for("notes.view", note_id=note_id) + "#reminders")


@bp.route("/reminders/<int:reminder_id>/snooze", methods=("POST",))
@login_required
def snooze(reminder_id: int):
    get_own_reminder(reminder_id)
    choice = request.form.get("for", "10")
    now = utc_now()
    if choice == "tomorrow":                        # tomorrow 09:00 in the user's own time zone
        local = now - timedelta(minutes=tz_minutes()) + timedelta(days=1)
        new_time = local.replace(hour=9, minute=0, second=0) + timedelta(minutes=tz_minutes())
    elif choice in ("10", "60"):
        new_time = now + timedelta(minutes=int(choice))
    else:
        abort(400)
    db = get_db()
    db.execute("UPDATE reminders SET remind_at = ? WHERE id = ? AND user_id = ?",
               (new_time.strftime(DB_FORMAT), reminder_id, g.user["id"]))
    db.commit()
    flash("Reminder snoozed.", "info")
    return redirect(safe_next(request.form.get("next"), "reminders.overview"))


@bp.route("/reminders/<int:reminder_id>/dismiss", methods=("POST",))
@login_required
def dismiss(reminder_id: int):
    reminder = get_own_reminder(reminder_id)
    db = get_db()
    # "Done" moves a repeating reminder past both now and its current time
    current = datetime.strptime(reminder["remind_at"], DB_FORMAT)
    upcoming = next_occurrence(reminder["remind_at"], reminder["repeat"], max(utc_now(), current))
    if upcoming:
        db.execute("UPDATE reminders SET remind_at = ? WHERE id = ?", (upcoming, reminder_id))
        flash("Done. This reminder will come back at its next time.", "info")
    else:
        db.execute("UPDATE reminders SET dismissed_at = ? WHERE id = ?",
                   (utc_now().strftime(DB_FORMAT), reminder_id))
        flash("Reminder dismissed.", "info")
    db.commit()
    return redirect(safe_next(request.form.get("next"), "reminders.overview"))


@bp.route("/reminders/<int:reminder_id>/delete", methods=("POST",))
@login_required
def delete(reminder_id: int):
    reminder = get_own_reminder(reminder_id)
    db = get_db()
    db.execute("DELETE FROM reminders WHERE id = ? AND user_id = ?", (reminder_id, g.user["id"]))
    db.commit()
    flash("Reminder deleted.", "info")
    return redirect(safe_next(request.form.get("next"))
                    if request.form.get("next")
                    else url_for("notes.view", note_id=reminder["note_id"]))


@click.command("due-reminders")
@with_appcontext
def due_reminders_command() -> None:
    """For a scheduled job: how many reminders are due per user (no note text is printed)."""
    rows = get_db().execute(
        "SELECT users.username, COUNT(*) AS n FROM reminders JOIN users ON users.id = reminders.user_id"
        " WHERE reminders.dismissed_at IS NULL AND reminders.remind_at <= ?"
        " GROUP BY users.username ORDER BY users.username",
        (utc_now().strftime(DB_FORMAT),)).fetchall()
    for row in rows:
        click.echo(f"{row['username']}: {row['n']} due reminder(s)")
    if not rows:
        click.echo("No due reminders.")


def init_app(app: Flask) -> None:
    app.cli.add_command(due_reminders_command)
