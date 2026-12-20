"""Notes: dashboard, list, search, sort, filter, pin, tasks, autosave, create, view,
edit, delete.

Every query includes `user_id = ?`, so a user can only ever touch their own notes.
"""
import sqlite3
from datetime import datetime, timezone

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from .auth import login_required
from .categories import CATEGORIES, DEFAULT_CATEGORY
from .db import get_db
from .deadlines import DB_FORMAT, parse_due, utc_now
from .focus import week_totals
from .stats import compute_dashboard, word_count

bp = Blueprint("notes", __name__, url_prefix="/notes")

MAX_TITLE = 120
MAX_CONTENT = 10_000
MIN_GOAL, MAX_GOAL = 1, 50
TRASH_DAYS = 30  # notes in the Trash are deleted for good after this many days

# Every "normal" query adds this condition, so notes in the Trash are hidden.
ACTIVE = "deleted_at IS NULL"

# Allowed sort options -> SQL. Using a fixed dictionary (never the raw user
# input) keeps the ORDER BY safe from SQL injection.
SORT_OPTIONS = {
    "updated": ("Last edited", "updated_at DESC, id DESC"),
    "created": ("Newest first", "created_at DESC, id DESC"),
    "oldest": ("Oldest first", "created_at ASC, id ASC"),
    "title": ("Title A-Z", "title COLLATE NOCASE ASC"),
    # open tasks first (soonest deadline first), then done tasks, then notes without one
    "due": ("Due date", "due_at IS NULL, completed_at IS NOT NULL, due_at ASC, id ASC"),
}


# ---------- helpers ----------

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


def safe_next(target: str | None) -> str:
    """Only allow redirects inside our own site ("/notes/..."), never to
    another website ("https://evil.com" or "//evil.com")."""
    if (target and target.startswith("/") and not target.startswith("//")
            and "\\" not in target):
        return target
    return url_for("notes.list_notes")


def read_form() -> tuple[str, str, str, str | None, str | None]:
    """Read and validate the note form.

    Returns (title, content, category, due_at, error). due_at is a UTC string or None.
    """
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    category = request.form.get("category", DEFAULT_CATEGORY)
    due_at, due_error = parse_due(request.form.get("due_at"), request.form.get("tz_offset"))
    error = None
    if not title:
        error = "Title is required."
    elif len(title) > MAX_TITLE:
        error = f"Title can be at most {MAX_TITLE} characters."
    elif not content:
        error = "Content is required."
    elif len(content) > MAX_CONTENT:
        error = f"Content can be at most {MAX_CONTENT:,} characters."
    elif category not in CATEGORIES:
        error = "Please choose a valid category."
    elif due_error:
        error = due_error
    return title, content, category, due_at, error


def render_form(note: sqlite3.Row | None):
    return render_template("notes/form.html", note=note, max_title=MAX_TITLE,
                           max_content=MAX_CONTENT, categories=CATEGORIES)


@bp.app_context_processor
def sidebar_counts() -> dict:
    """Numbers shown next to the sidebar links, on every page."""
    user = g.get("user")
    if not user:
        return {}
    db = get_db()
    rows = db.execute(
        "SELECT category, COUNT(*) AS n, SUM(pinned) AS p FROM notes"
        f" WHERE user_id = ? AND {ACTIVE} GROUP BY category", (user["id"],)
    ).fetchall()
    per_category = {row["category"]: row["n"] for row in rows}
    trash = db.execute("SELECT COUNT(*) FROM notes WHERE user_id = ? AND deleted_at IS NOT NULL",
                       (user["id"],)).fetchone()[0]
    tasks = db.execute(
        "SELECT COUNT(*) AS open, SUM(due_at < ?) AS overdue FROM notes"
        f" WHERE user_id = ? AND {ACTIVE} AND due_at IS NOT NULL AND completed_at IS NULL",
        (utc_now().strftime(DB_FORMAT), user["id"]),
    ).fetchone()
    return {"sidebar": {
        "trash": trash,
        "tasks": tasks["open"],
        "overdue": tasks["overdue"] or 0,
        "total": sum(per_category.values()),
        "pinned": sum(row["p"] or 0 for row in rows),
        "categories": [(key, label, per_category.get(key, 0))
                       for key, label in CATEGORIES.items()],
    }}


# ---------- dashboard ----------

@bp.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    notes = db.execute(f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}",
                       (g.user["id"],)).fetchall()
    stats = compute_dashboard(notes, datetime.now(timezone.utc).date(), g.user["weekly_goal"])
    recent = db.execute(
        f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
        " ORDER BY updated_at DESC, id DESC LIMIT 5",
        (g.user["id"],),
    ).fetchall()
    # Deadlines: open tasks, soonest first (overdue ones come first automatically).
    upcoming = db.execute(
        f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
        " AND due_at IS NOT NULL AND completed_at IS NULL ORDER BY due_at ASC LIMIT 6",
        (g.user["id"],),
    ).fetchall()
    tasks = db.execute(
        "SELECT SUM(completed_at IS NULL) AS open,"
        " SUM(completed_at IS NULL AND due_at < ?) AS overdue,"
        " SUM(completed_at >= date('now', '-6 days')) AS done_week"
        f" FROM notes WHERE user_id = ? AND {ACTIVE} AND due_at IS NOT NULL",
        (utc_now().strftime(DB_FORMAT), g.user["id"]),
    ).fetchone()
    return render_template("notes/dashboard.html", stats=stats, recent=recent,
                           upcoming=upcoming, focus=week_totals(g.user["id"]),
                           tasks={key: tasks[key] or 0 for key in ("open", "overdue", "done_week")},
                           min_goal=MIN_GOAL, max_goal=MAX_GOAL)


@bp.route("/goal", methods=("POST",))
@login_required
def update_goal():
    try:
        goal = int(request.form.get("goal", ""))
    except ValueError:
        goal = 0
    if not MIN_GOAL <= goal <= MAX_GOAL:
        flash(f"Weekly goal must be a number from {MIN_GOAL} to {MAX_GOAL}.", "error")
    else:
        db = get_db()
        db.execute("UPDATE users SET weekly_goal = ? WHERE id = ?", (goal, g.user["id"]))
        db.commit()
        flash(f"Weekly goal set to {goal} notes.", "success")
    return redirect(url_for("notes.dashboard"))


# ---------- notes ----------

@bp.route("/")
@login_required
def list_notes():
    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "updated")
    if sort not in SORT_OPTIONS:
        sort = "updated"
    category = request.args.get("category")
    if category not in CATEGORIES:
        category = None
    pinned_only = request.args.get("pinned") == "1"
    tasks_only = request.args.get("tasks") == "1"
    if tasks_only and "sort" not in request.args:
        sort = "due"                      # the Tasks view sorts by deadline by default

    sql = f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
    params: list = [g.user["id"]]
    if q:
        sql += " AND (title LIKE ? OR content LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND category = ?"
        params.append(category)
    if pinned_only:
        sql += " AND pinned = 1"
    if tasks_only:
        sql += " AND due_at IS NOT NULL"
    # In the Tasks view the deadline decides the order; elsewhere pinned notes come first.
    first = "" if tasks_only else "pinned DESC, "
    sql += f" ORDER BY {first}{SORT_OPTIONS[sort][1]}"
    notes = get_db().execute(sql, params).fetchall()

    if tasks_only:
        heading = "Tasks"
    elif pinned_only:
        heading = "Pinned notes"
    elif category:
        heading = f"{CATEGORIES[category]} notes"
    else:
        heading = "All notes"
    return render_template("notes/list.html", notes=notes, q=q, sort=sort,
                           sort_options=SORT_OPTIONS, category=category,
                           pinned_only=pinned_only, tasks_only=tasks_only, heading=heading,
                           categories=CATEGORIES, word_count=word_count)


@bp.route("/new", methods=("GET", "POST"))
@login_required
def create():
    if request.method == "POST":
        title, content, category, due_at, error = read_form()
        if error:
            flash(error, "error")
        else:
            db = get_db()
            cur = db.execute(
                "INSERT INTO notes (user_id, title, content, category, due_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (g.user["id"], title, content, category, due_at),
            )
            db.commit()
            flash("Note created.", "success")
            return redirect(url_for("notes.view", note_id=cur.lastrowid))
    return render_form(None)


@bp.route("/<int:note_id>")
@login_required
def view(note_id: int):
    note = get_own_note(note_id)
    words = word_count(note["content"])
    return render_template("notes/view.html", note=note, words=words,
                           minutes=max(1, round(words / 200)), categories=CATEGORIES)


def save_note(note_id: int, title: str, content: str, category: str,
              due_at: str | None) -> None:
    db = get_db()
    db.execute(
        "UPDATE notes SET title = ?, content = ?, category = ?, due_at = ?,"
        " updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
        (title, content, category, due_at, note_id, g.user["id"]),
    )
    db.commit()


@bp.route("/<int:note_id>/autosave", methods=("POST",))
@login_required
def autosave(note_id: int):
    """Called by JavaScript a moment after the user stops typing on the edit page.
    Answers with JSON instead of a page, so the user stays where they are."""
    get_own_note(note_id)
    title, content, category, due_at, error = read_form()
    if error:
        return jsonify(ok=False, error=error), 400
    save_note(note_id, title, content, category, due_at)
    return jsonify(ok=True, saved_at=utc_now().strftime("%Y-%m-%dT%H:%M:%SZ"))


@bp.route("/<int:note_id>/done", methods=("POST",))
@login_required
def toggle_done(note_id: int):
    """Mark a task as done, or back to not done."""
    note = get_own_note(note_id)
    db = get_db()
    if note["completed_at"]:
        db.execute("UPDATE notes SET completed_at = NULL WHERE id = ? AND user_id = ?",
                   (note_id, g.user["id"]))
        flash("Task marked as not done.", "info")
    else:
        db.execute("UPDATE notes SET completed_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
                   (note_id, g.user["id"]))
        flash("Task completed. Nice work!", "success")
    db.commit()
    return redirect(safe_next(request.form.get("next")))


@bp.route("/search.json")
@login_required
def search_json():
    """Quick search for the Ctrl+K command palette. Returns up to 8 of the user's notes."""
    q = request.args.get("q", "").strip()
    sql = f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
    params: list = [g.user["id"]]
    if q:
        sql += " AND (title LIKE ? OR content LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY pinned DESC, updated_at DESC, id DESC LIMIT 8"
    results = []
    for note in get_db().execute(sql, params).fetchall():
        snippet = " ".join(note["content"].split())
        results.append({
            "id": note["id"],
            "title": note["title"],
            "category": note["category"],
            "category_label": CATEGORIES.get(note["category"], "Personal"),
            "pinned": bool(note["pinned"]),
            "done": bool(note["completed_at"]),
            "due_at": note["due_at"].replace(" ", "T") + "Z" if note["due_at"] else None,
            "snippet": snippet[:90] + ("…" if len(snippet) > 90 else ""),
            "url": url_for("notes.view", note_id=note["id"]),
        })
    return jsonify(results=results)


@bp.route("/<int:note_id>/edit", methods=("GET", "POST"))
@login_required
def edit(note_id: int):
    note = get_own_note(note_id)
    if request.method == "POST":
        title, content, category, due_at, error = read_form()
        if error:
            flash(error, "error")
        else:
            save_note(note_id, title, content, category, due_at)
            flash("Changes saved.", "success")
            return redirect(url_for("notes.view", note_id=note_id))
    return render_form(note)


@bp.route("/<int:note_id>/pin", methods=("POST",))
@login_required
def toggle_pin(note_id: int):
    note = get_own_note(note_id)
    new_value = 0 if note["pinned"] else 1
    db = get_db()
    db.execute("UPDATE notes SET pinned = ? WHERE id = ? AND user_id = ?",
               (new_value, note_id, g.user["id"]))
    db.commit()
    flash("Note pinned to the top." if new_value else "Note unpinned.", "success")
    # Go back to the page the user came from (list or note view).
    return redirect(safe_next(request.form.get("next")))


@bp.route("/<int:note_id>/delete", methods=("POST",))
@login_required
def delete(note_id: int):
    """Move a note to the Trash (it can be restored for 30 days)."""
    get_own_note(note_id)  # 404 if it is not ours
    db = get_db()
    db.execute("UPDATE notes SET deleted_at = CURRENT_TIMESTAMP, pinned = 0"
               " WHERE id = ? AND user_id = ?", (note_id, g.user["id"]))
    db.commit()
    flash("Note moved to Trash. You can restore it from there.", "success")
    return redirect(url_for("notes.list_notes"))


# ---------- Trash ----------

def purge_old_trash() -> None:
    """Delete for good the notes that have been in the Trash for too long."""
    db = get_db()
    db.execute("DELETE FROM notes WHERE user_id = ? AND deleted_at < datetime('now', ?)",
               (g.user["id"], f"-{TRASH_DAYS} days"))
    db.commit()


@bp.route("/trash")
@login_required
def trash():
    purge_old_trash()
    notes = get_db().execute(
        "SELECT * FROM notes WHERE user_id = ? AND deleted_at IS NOT NULL"
        " ORDER BY deleted_at DESC, id DESC", (g.user["id"],)
    ).fetchall()
    return render_template("notes/trash.html", notes=notes, trash_days=TRASH_DAYS,
                           categories=CATEGORIES)


@bp.route("/<int:note_id>/restore", methods=("POST",))
@login_required
def restore(note_id: int):
    get_own_note(note_id, in_trash=True)  # 404 if it is not ours or not in the Trash
    db = get_db()
    db.execute("UPDATE notes SET deleted_at = NULL WHERE id = ? AND user_id = ?",
               (note_id, g.user["id"]))
    db.commit()
    flash("Note restored.", "success")
    return redirect(url_for("notes.trash"))


@bp.route("/<int:note_id>/purge", methods=("POST",))
@login_required
def purge(note_id: int):
    """Delete one note from the Trash for good."""
    get_own_note(note_id, in_trash=True)
    db = get_db()
    db.execute("DELETE FROM notes WHERE id = ? AND user_id = ?", (note_id, g.user["id"]))
    db.commit()
    flash("Note deleted forever.", "success")
    return redirect(url_for("notes.trash"))


@bp.route("/trash/empty", methods=("POST",))
@login_required
def empty_trash():
    db = get_db()
    cur = db.execute("DELETE FROM notes WHERE user_id = ? AND deleted_at IS NOT NULL",
                     (g.user["id"],))
    db.commit()
    flash(f"Trash emptied ({cur.rowcount} note{'' if cur.rowcount == 1 else 's'} deleted).",
          "success")
    return redirect(url_for("notes.trash"))
