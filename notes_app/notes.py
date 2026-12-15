"""Notes: dashboard, list, search, sort, filter, pin, create, view, edit, delete.

Every query includes `user_id = ?`, so a user can only ever touch their own notes.
"""
import sqlite3
from datetime import datetime, timezone

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .categories import CATEGORIES, DEFAULT_CATEGORY
from .db import get_db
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


def read_form() -> tuple[str, str, str, str | None]:
    """Read and validate the note form. Returns (title, content, category, error)."""
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    category = request.form.get("category", DEFAULT_CATEGORY)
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
    return title, content, category, error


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
    return {"sidebar": {
        "trash": trash,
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
    return render_template("notes/dashboard.html", stats=stats, recent=recent,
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
    sql += f" ORDER BY pinned DESC, {SORT_OPTIONS[sort][1]}"
    notes = get_db().execute(sql, params).fetchall()

    if pinned_only:
        heading = "Pinned notes"
    elif category:
        heading = f"{CATEGORIES[category]} notes"
    else:
        heading = "All notes"
    return render_template("notes/list.html", notes=notes, q=q, sort=sort,
                           sort_options=SORT_OPTIONS, category=category,
                           pinned_only=pinned_only, heading=heading,
                           categories=CATEGORIES, word_count=word_count)


@bp.route("/new", methods=("GET", "POST"))
@login_required
def create():
    if request.method == "POST":
        title, content, category, error = read_form()
        if error:
            flash(error, "error")
        else:
            db = get_db()
            cur = db.execute(
                "INSERT INTO notes (user_id, title, content, category) VALUES (?, ?, ?, ?)",
                (g.user["id"], title, content, category),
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


@bp.route("/<int:note_id>/edit", methods=("GET", "POST"))
@login_required
def edit(note_id: int):
    note = get_own_note(note_id)
    if request.method == "POST":
        title, content, category, error = read_form()
        if error:
            flash(error, "error")
        else:
            db = get_db()
            db.execute(
                "UPDATE notes SET title = ?, content = ?, category = ?,"
                " updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
                (title, content, category, note_id, g.user["id"]),
            )
            db.commit()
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
