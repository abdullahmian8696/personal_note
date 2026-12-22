"""Notes: dashboard, list (filters, ranked search, pages), create, view, edit, autosave,
pin, favourite, archive, tasks/deadlines, smart suggestions, preview, trash.

Every query includes `user_id = ?`, so a user can only ever touch their own notes.
Helpers shared with other modules live in common.py.
"""
import math
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone

from flask import (
    Blueprint,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from markupsafe import Markup

from .auth import login_required
from .categories import CATEGORIES, DEFAULT_CATEGORY
from .common import (
    ACTIVE,
    PRIORITIES,
    get_own_note,
    read_priority,
    safe_next,
    tz_minutes,
    utc_range_for_local_days,
)
from .db import get_db
from .deadlines import DB_FORMAT, parse_due, utc_now
from .focus import week_totals
from .markdown_render import to_html, to_plain
from .reminders import reminders_for_note
from .search import did_you_mean, highlight, search_notes, snippet
from .smart import content_words, suggest
from .stats import compute_dashboard, insights, monthly, word_count
from .tags import all_tag_names, parse_tags, popular_tags, set_note_tags, tags_for_notes
from .tasks import tasks_for_note
from .vault import encrypt, has_vault, locked_page, readable_content, unlocked_key
from .versions import snapshot

bp = Blueprint("notes", __name__, url_prefix="/notes")

MAX_TITLE = 120
MAX_CONTENT = 20_000
MIN_GOAL, MAX_GOAL = 1, 50
TRASH_DAYS = 30  # notes in the Trash are deleted for good after this many days
PER_PAGE = 24

# Allowed sort options -> SQL. Using a fixed dictionary (never the raw user
# input) keeps the ORDER BY safe from SQL injection.
SORT_OPTIONS = {
    "updated": ("Last edited", "updated_at DESC, id DESC"),
    "created": ("Newest first", "created_at DESC, id DESC"),
    "oldest": ("Oldest first", "created_at ASC, id ASC"),
    "title": ("Title A-Z", "title COLLATE NOCASE ASC"),
    "priority": ("Priority", "priority DESC, updated_at DESC"),
    # open tasks first (soonest deadline first), then done tasks, then notes without one
    "due": ("Due date", "due_at IS NULL, completed_at IS NOT NULL, due_at ASC, id ASC"),
}


# ---------- helpers ----------

def read_form() -> dict:
    """Read and validate the note form. Returns a dict with the fields and 'error'."""
    form = {
        "title": request.form.get("title", "").strip(),
        "content": request.form.get("content", "").strip(),
        "category": request.form.get("category", DEFAULT_CATEGORY),
        "priority": read_priority(request.form.get("priority")),
        "error": None,
    }
    form["due_at"], due_error = parse_due(request.form.get("due_at"), request.form.get("tz_offset"))
    form["tags"], tag_error = parse_tags(request.form.get("tags"))
    if not form["title"]:
        form["error"] = "Title is required."
    elif len(form["title"]) > MAX_TITLE:
        form["error"] = f"Title can be at most {MAX_TITLE} characters."
    elif not form["content"]:
        form["error"] = "Content is required."
    elif len(form["content"]) > MAX_CONTENT:
        form["error"] = f"Content can be at most {MAX_CONTENT:,} characters."
    elif form["category"] not in CATEGORIES:
        form["error"] = "Please choose a valid category."
    elif due_error:
        form["error"] = due_error
    elif tag_error:
        form["error"] = tag_error
    return form


def render_form(note: sqlite3.Row | None, content: str = ""):
    tags = tags_for_notes([note["id"]]).get(note["id"], []) if note else []
    return render_template("notes/form.html", note=note, content=content, note_tags=tags,
                           max_title=MAX_TITLE, max_content=MAX_CONTENT, categories=CATEGORIES,
                           priorities=PRIORITIES, all_tags=all_tag_names(g.user["id"]))


def save_note(note: sqlite3.Row, form: dict, reason: str) -> str | None:
    """Update a note (used by Edit and Autosave). Keeps a version of the old text
    and encrypts the content of locked notes. Returns an error message or None."""
    content = form["content"]
    if note["locked"]:
        key = unlocked_key()
        if key is None:
            return "Your locked notes were locked again. Enter your vault PIN to keep editing."
        content = encrypt(content, key)
    elif (note["title"], note["content"], note["category"]) != (
            form["title"], form["content"], form["category"]):
        snapshot(note, reason)
    db = get_db()
    db.execute(
        "UPDATE notes SET title = ?, content = ?, category = ?, due_at = ?, priority = ?,"
        " updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
        (form["title"], content, form["category"], form["due_at"], form["priority"],
         note["id"], g.user["id"]),
    )
    set_note_tags(note["id"], g.user["id"], form["tags"])
    db.commit()
    return None


def note_words(note) -> int:
    return 0 if note["locked"] else word_count(to_plain(note["content"]))


@bp.app_context_processor
def sidebar_counts() -> dict:
    """Numbers shown next to the sidebar links, on every page."""
    user = g.get("user")
    if not user:
        return {}
    db = get_db()
    rows = db.execute(
        "SELECT category, COUNT(*) AS n, SUM(pinned) AS p, SUM(favorite) AS f FROM notes"
        f" WHERE user_id = ? AND {ACTIVE} AND archived_at IS NULL GROUP BY category", (user["id"],)
    ).fetchall()
    per_category = {row["category"]: row["n"] for row in rows}
    counts = db.execute(
        "SELECT SUM(deleted_at IS NOT NULL) AS trash,"
        " SUM(deleted_at IS NULL AND archived_at IS NOT NULL) AS archived,"
        " SUM(deleted_at IS NULL AND due_at IS NOT NULL AND completed_at IS NULL) AS deadlines,"
        " SUM(deleted_at IS NULL AND due_at < ? AND completed_at IS NULL) AS overdue"
        " FROM notes WHERE user_id = ?", (utc_now().strftime(DB_FORMAT), user["id"])).fetchone()
    tasks = db.execute(
        "SELECT COUNT(*) AS open, SUM(task_items.due_at < ?) AS overdue FROM task_items"
        " JOIN notes ON notes.id = task_items.note_id WHERE task_items.user_id = ?"
        " AND task_items.done_at IS NULL AND notes.deleted_at IS NULL",
        (utc_now().strftime(DB_FORMAT), user["id"])).fetchone()
    return {"sidebar": {
        "trash": counts["trash"] or 0,
        "archived": counts["archived"] or 0,
        "tasks": (counts["deadlines"] or 0) + tasks["open"],
        "overdue": (counts["overdue"] or 0) + (tasks["overdue"] or 0),
        "total": sum(per_category.values()),
        "pinned": sum(row["p"] or 0 for row in rows),
        "favorites": sum(row["f"] or 0 for row in rows),
        "categories": [(key, label, per_category.get(key, 0))
                       for key, label in CATEGORIES.items()],
        "tags": popular_tags(user["id"], 6),
    }}


# ---------- dashboard ----------

@bp.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    uid = g.user["id"]
    offset = tz_minutes()
    notes = db.execute(f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}", (uid,)).fetchall()
    today = (datetime.now(timezone.utc) - timedelta(minutes=offset)).date()
    stats = compute_dashboard(notes, today, g.user["weekly_goal"], offset)
    recent = db.execute(f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
                        " ORDER BY updated_at DESC, id DESC LIMIT 5", (uid,)).fetchall()
    created = db.execute(f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
                         " ORDER BY created_at DESC, id DESC LIMIT 5", (uid,)).fetchall()
    # Deadlines: open tasks, soonest first (overdue ones come first automatically).
    upcoming = db.execute(
        f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
        " AND due_at IS NOT NULL AND completed_at IS NULL ORDER BY due_at ASC LIMIT 6",
        (uid,)).fetchall()
    tasks = db.execute(
        "SELECT SUM(completed_at IS NULL) AS open,"
        " SUM(completed_at IS NULL AND due_at < ?) AS overdue,"
        " SUM(completed_at >= date('now', '-6 days')) AS done_week"
        f" FROM notes WHERE user_id = ? AND {ACTIVE} AND due_at IS NOT NULL",
        (utc_now().strftime(DB_FORMAT), uid)).fetchone()
    items = db.execute("SELECT task_items.* FROM task_items JOIN notes ON notes.id = task_items.note_id"
                       " WHERE task_items.user_id = ? AND notes.deleted_at IS NULL", (uid,)).fetchall()
    done_times = [n["completed_at"] for n in notes if n["completed_at"]] + \
                 [t["done_at"] for t in items if t["done_at"]]
    open_items = sum(1 for t in items if not t["done_at"])
    overview = {
        "favorites": sum(1 for n in notes if n["favorite"]),
        "archived": sum(1 for n in notes if n["archived_at"]),
        "pinned": sum(1 for n in notes if n["pinned"]),
        "locked": sum(1 for n in notes if n["locked"]),
        "categories": len({n["category"] for n in notes}),
        "tags": len(all_tag_names(uid)),
    }
    return render_template(
        "notes/dashboard.html", stats=stats, recent=recent, created=created, upcoming=upcoming,
        focus=week_totals(uid), overview=overview, top_tags=popular_tags(uid, 10),
        months=monthly(notes, done_times, today, offset), insights=insights(notes, items, offset),
        tasks={"open": (tasks["open"] or 0) + open_items, "overdue": tasks["overdue"] or 0,
               "done_week": tasks["done_week"] or 0},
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


# ---------- notes list ----------

def list_filters() -> tuple[str, list, dict]:
    """Build the WHERE part for the list from the URL (?category=..&tag=..&favorites=1 ...).
    Only fixed SQL pieces are used; the user's values always go in as ? parameters."""
    args = request.args
    sql, params = "", []
    f = {"category": args.get("category") if args.get("category") in CATEGORIES else None,
         "pinned": args.get("pinned") == "1", "tasks": args.get("tasks") == "1",
         "favorites": args.get("favorites") == "1", "archived": args.get("archived") == "1",
         "tag": (args.get("tag") or "").lower()[:24] or None,
         "day": args.get("day") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.get("day", "")) else None,
         "month": args.get("month") if re.fullmatch(r"\d{4}-\d{2}", args.get("month", "")) else None}
    sql += " AND archived_at IS NOT NULL" if f["archived"] else " AND archived_at IS NULL"
    if f["category"]:
        sql += " AND category = ?"
        params.append(f["category"])
    if f["pinned"]:
        sql += " AND pinned = 1"
    if f["favorites"]:
        sql += " AND favorite = 1"
    if f["tasks"]:
        sql += " AND due_at IS NOT NULL"
    if f["tag"]:
        sql += (" AND id IN (SELECT note_tags.note_id FROM note_tags JOIN tags"
                " ON tags.id = note_tags.tag_id WHERE tags.name = ?)")
        params.append(f["tag"])
    if f["day"] or f["month"]:
        first = datetime.strptime(f["day"] or f["month"] + "-01", "%Y-%m-%d").date()
        if f["day"]:
            days = 1
        else:
            next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
            days = (next_month - first).days
        start, end = utc_range_for_local_days(first, days, tz_minutes())
        sql += " AND created_at >= ? AND created_at < ?"
        params += [start, end]
    return sql, params, f


@bp.route("/")
@login_required
def list_notes():
    q = request.args.get("q", "").strip()[:100]
    filters_sql, params, f = list_filters()
    sort = request.args.get("sort") or ("relevance" if q else "due" if f["tasks"] else "updated")
    if sort not in SORT_OPTIONS and not (sort == "relevance" and q):
        sort = "updated"
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    suggestion = None
    if q:
        results = search_notes(g.user["id"], q, filters_sql, params)
        if sort != "relevance":                     # user picked another order for the results
            key = {"title": lambda r: r["note"]["title"].lower(),
                   "created": lambda r: r["note"]["created_at"],
                   "oldest": lambda r: r["note"]["created_at"],
                   "priority": lambda r: r["note"]["priority"]}.get(sort, lambda r: r["note"]["updated_at"])
            results.sort(key=key, reverse=sort in ("created", "updated", "priority", "due"))
        total = len(results)
        if not results:
            suggestion = did_you_mean(g.user["id"], q)
        results = results[(page - 1) * PER_PAGE: page * PER_PAGE]
        notes = [r["note"] for r in results]
        matches = {r["note"]["id"]: r for r in results}
    else:
        db = get_db()
        total = db.execute(f"SELECT COUNT(*) FROM notes WHERE user_id = ? AND {ACTIVE}{filters_sql}",
                           [g.user["id"], *params]).fetchone()[0]
        # In the Tasks view the deadline decides the order; elsewhere pinned notes come first.
        first = "" if f["tasks"] else "pinned DESC, "
        notes = db.execute(f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}{filters_sql}"
                           f" ORDER BY {first}{SORT_OPTIONS[sort][1]} LIMIT ? OFFSET ?",
                           [g.user["id"], *params, PER_PAGE, (page - 1) * PER_PAGE]).fetchall()
        matches = {}
    pages = max(1, math.ceil(total / PER_PAGE))

    if f["tasks"]:
        heading = "Tasks"
    elif f["archived"]:
        heading = "Archive"
    elif f["favorites"]:
        heading = "Favourites"
    elif f["pinned"]:
        heading = "Pinned notes"
    elif f["tag"]:
        heading = f"#{f['tag']}"
    elif f["category"]:
        heading = f"{CATEGORIES[f['category']]} notes"
    elif f["day"] or f["month"]:
        heading = f"Created {f['day'] or f['month']}"
    else:
        heading = "All notes"
    sort_options = dict(SORT_OPTIONS)
    if q:
        sort_options = {"relevance": ("Best match", ""), **sort_options}
    return render_template(
        "notes/list.html", notes=notes, q=q, sort=sort, sort_options=sort_options,
        category=f["category"], pinned_only=f["pinned"], tasks_only=f["tasks"], filters=f,
        heading=heading, categories=CATEGORIES, word_count=word_count, priorities=PRIORITIES,
        tags_map=tags_for_notes([n["id"] for n in notes]), matches=matches, snippet=snippet,
        highlight=highlight,
        total=total, page=page, pages=pages, suggestion=suggestion)


# ---------- create / view / edit ----------

@bp.route("/new", methods=("GET", "POST"))
@login_required
def create():
    if request.method == "POST":
        form = read_form()
        if form["error"]:
            flash(form["error"], "error")
        else:
            db = get_db()
            cur = db.execute(
                "INSERT INTO notes (user_id, title, content, category, due_at, priority)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (g.user["id"], form["title"], form["content"], form["category"], form["due_at"],
                 form["priority"]),
            )
            set_note_tags(cur.lastrowid, g.user["id"], form["tags"])
            db.commit()
            flash("Note created.", "success")
            return redirect(url_for("notes.view", note_id=cur.lastrowid))
    return render_form(None)


@bp.route("/<int:note_id>")
@login_required
def view(note_id: int):
    note = get_own_note(note_id)
    content = readable_content(note)
    if content is None:
        return locked_page(note)
    words = word_count(to_plain(content))
    versions = get_db().execute("SELECT COUNT(*) FROM note_versions WHERE note_id = ?",
                                (note_id,)).fetchone()[0]
    return render_template(
        "notes/view.html", note=note, body=Markup(to_html(content)), words=words,
        chars=len(content), minutes=max(1, round(words / 200)), categories=CATEGORIES,
        priorities=PRIORITIES, note_tags=tags_for_notes([note_id]).get(note_id, []),
        task_items=tasks_for_note(note_id), reminders=reminders_for_note(note_id),
        versions=versions, has_vault=has_vault(), vault_open=unlocked_key() is not None)


@bp.route("/<int:note_id>/edit", methods=("GET", "POST"))
@login_required
def edit(note_id: int):
    note = get_own_note(note_id)
    content = readable_content(note)
    if content is None:
        return locked_page(note)
    if request.method == "POST":
        form = read_form()
        error = form["error"] or save_note(note, form, "edit")
        if error:
            flash(error, "error")
        else:
            flash("Changes saved.", "success")
            return redirect(url_for("notes.view", note_id=note_id))
    return render_form(note, content)


@bp.route("/<int:note_id>/autosave", methods=("POST",))
@login_required
def autosave(note_id: int):
    """Called by JavaScript a moment after the user stops typing on the edit page.
    Answers with JSON instead of a page, so the user stays where they are."""
    note = get_own_note(note_id)
    form = read_form()
    error = form["error"] or save_note(note, form, "autosave")
    if error:
        return jsonify(ok=False, error=error), 400
    return jsonify(ok=True, saved_at=utc_now().strftime("%Y-%m-%dT%H:%M:%SZ"))


@bp.route("/preview", methods=("POST",))
@login_required
def preview():
    """Markdown -> safe HTML for the editor's Preview tab (same code as the note page)."""
    return jsonify(ok=True, html=to_html(request.form.get("content", "")[:MAX_CONTENT]))


@bp.route("/suggest", methods=("POST",))
@login_required
def suggestions():
    """Smart suggestions (category, tags, title, priority) for the editor. Nothing is saved."""
    title = request.form.get("title", "")[:MAX_TITLE]
    content = request.form.get("content", "")[:MAX_CONTENT]
    if len(content_words(title + " " + content)) < 3:
        return jsonify(ok=False, error="Write a bit more to get suggestions."), 400
    rows = get_db().execute(f"SELECT title, content FROM notes WHERE user_id = ? AND {ACTIVE}"
                            " AND locked = 0 ORDER BY updated_at DESC LIMIT 500",
                            (g.user["id"],)).fetchall()
    doc_freq: Counter = Counter()
    for row in rows:
        doc_freq.update(set(content_words(row["title"] + " " + to_plain(row["content"]))))
    result = suggest(title, content, all_tag_names(g.user["id"]), doc_freq, len(rows))
    result["category_label"] = CATEGORIES.get(result["category"] or "", "")
    result["priority_label"] = PRIORITIES[result["priority"]]
    return jsonify(ok=True, **result)


# ---------- quick toggles ----------

def _toggle(note_id: int, column: str, on_value, messages: tuple[str, str]):
    note = get_own_note(note_id)
    turn_on = not note[column]
    db = get_db()
    db.execute(f"UPDATE notes SET {column} = ? WHERE id = ? AND user_id = ?",
               (on_value if turn_on else None if column == "archived_at" else 0,
                note_id, g.user["id"]))
    db.commit()
    flash(messages[0] if turn_on else messages[1], "success")
    return redirect(safe_next(request.form.get("next")))


@bp.route("/<int:note_id>/pin", methods=("POST",))
@login_required
def toggle_pin(note_id: int):
    return _toggle(note_id, "pinned", 1, ("Note pinned to the top.", "Note unpinned."))


@bp.route("/<int:note_id>/favorite", methods=("POST",))
@login_required
def toggle_favorite(note_id: int):
    return _toggle(note_id, "favorite", 1, ("Added to favourites.", "Removed from favourites."))


@bp.route("/<int:note_id>/archive", methods=("POST",))
@login_required
def toggle_archive(note_id: int):
    return _toggle(note_id, "archived_at", utc_now().strftime(DB_FORMAT),
                   ("Note archived. Find it under Archive.", "Note moved back from the archive."))


@bp.route("/<int:note_id>/done", methods=("POST",))
@login_required
def toggle_done(note_id: int):
    """Mark a note's deadline as done, or back to not done."""
    note = get_own_note(note_id)
    db = get_db()
    if note["completed_at"]:
        db.execute("UPDATE notes SET completed_at = NULL WHERE id = ? AND user_id = ?",
                   (note_id, g.user["id"]))
        flash("Task marked as not done.", "info")
    else:
        db.execute("UPDATE notes SET completed_at = ? WHERE id = ? AND user_id = ?",
                   (utc_now().strftime(DB_FORMAT), note_id, g.user["id"]))
        flash("Task completed. Nice work!", "success")
    db.commit()
    return redirect(safe_next(request.form.get("next")))


@bp.route("/search.json")
@login_required
def search_json():
    """Quick search for the Ctrl+K command palette. Returns up to 8 of the user's notes."""
    q = request.args.get("q", "").strip()[:100]
    if q:
        found = search_notes(g.user["id"], q, limit=8)
        notes = [r["note"] for r in found]
    else:
        notes = get_db().execute(
            f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE} AND archived_at IS NULL"
            " ORDER BY pinned DESC, updated_at DESC, id DESC LIMIT 8", (g.user["id"],)).fetchall()
    results = []
    for note in notes:
        text = "Locked note" if note["locked"] else to_plain(note["content"])
        results.append({
            "id": note["id"],
            "title": note["title"],
            "category": note["category"],
            "category_label": CATEGORIES.get(note["category"], "Personal"),
            "pinned": bool(note["pinned"]),
            "locked": bool(note["locked"]),
            "done": bool(note["completed_at"]),
            "due_at": note["due_at"].replace(" ", "T") + "Z" if note["due_at"] else None,
            "snippet": text[:90] + ("…" if len(text) > 90 else ""),
            "url": url_for("notes.view", note_id=note["id"]),
        })
    return jsonify(results=results)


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

