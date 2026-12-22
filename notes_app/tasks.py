"""Task items: small to-dos that belong to a note (note -> task conversion).

The user clicks "Extract tasks", smart.extract_tasks() proposes action items,
the user ticks the ones they want (and can edit text, priority and deadline),
and only then are they saved. Tasks can be completed, edited and deleted.
"""
from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from .auth import login_required
from .common import ACTIVE, PRIORITIES, get_own_note, read_priority, safe_next
from .db import get_db
from .deadlines import DB_FORMAT, parse_due, utc_now
from .smart import extract_tasks
from .vault import readable_content

bp = Blueprint("tasks", __name__)

MAX_TASK = 200
MAX_PER_REQUEST = 30


def get_own_task(task_id: int):
    task = get_db().execute("SELECT * FROM task_items WHERE id = ? AND user_id = ?",
                            (task_id, g.user["id"])).fetchone()
    if task is None:
        abort(404)
    return task


def tasks_for_note(note_id: int):
    return get_db().execute(
        "SELECT * FROM task_items WHERE note_id = ? AND user_id = ?"
        " ORDER BY done_at IS NOT NULL, position, id", (note_id, g.user["id"])).fetchall()


@bp.route("/tasks")
@login_required
def board():
    """All task items: to do (overdue first, then by deadline and priority) and done."""
    db = get_db()
    show = request.args.get("show", "todo")
    base = ("SELECT task_items.*, notes.title AS note_title FROM task_items JOIN notes"
            " ON notes.id = task_items.note_id WHERE task_items.user_id = ? AND notes.deleted_at IS NULL")
    todo = db.execute(base + " AND task_items.done_at IS NULL ORDER BY task_items.due_at IS NULL,"
                      " task_items.due_at, task_items.priority DESC, task_items.id",
                      (g.user["id"],)).fetchall()
    done = db.execute(base + " AND task_items.done_at IS NOT NULL ORDER BY task_items.done_at DESC"
                      " LIMIT 50", (g.user["id"],)).fetchall()
    deadlines = db.execute(f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE} AND due_at IS NOT NULL"
                           " AND completed_at IS NULL ORDER BY due_at LIMIT 20",
                           (g.user["id"],)).fetchall()
    overdue = sum(1 for t in todo if t["due_at"] and t["due_at"] < utc_now().strftime(DB_FORMAT))
    return render_template("tasks/board.html", todo=todo, done=done, deadlines=deadlines,
                           show=show if show in ("todo", "done") else "todo", overdue=overdue,
                           priorities=PRIORITIES)


@bp.route("/notes/<int:note_id>/tasks/extract", methods=("POST",))
@login_required
def extract(note_id: int):
    """Suggest tasks from the note's text. Nothing is saved here."""
    note = get_own_note(note_id)
    text = readable_content(note)
    if text is None:
        return jsonify(ok=False, error="Unlock the note first."), 403
    existing = {t["text"].lower() for t in tasks_for_note(note_id)}
    found = [t for t in extract_tasks(text) if t["text"].lower() not in existing]
    return jsonify(ok=True, tasks=found)


@bp.route("/notes/<int:note_id>/tasks", methods=("POST",))
@login_required
def create(note_id: int):
    """Save the tasks the user approved (one or many at once)."""
    get_own_note(note_id)
    texts = request.form.getlist("text")
    priorities = request.form.getlist("priority")
    dues = request.form.getlist("due_at")
    offset = request.form.get("tz_offset")
    if not texts or len(texts) > MAX_PER_REQUEST:
        flash("Choose at least one task (at most 30 at once).", "error")
        return redirect(url_for("notes.view", note_id=note_id))
    db = get_db()
    position = db.execute("SELECT COALESCE(MAX(position), 0) FROM task_items WHERE note_id = ?",
                          (note_id,)).fetchone()[0]
    created = 0
    for i, raw in enumerate(texts):
        text = raw.strip()
        if not text:
            continue
        if len(text) > MAX_TASK:
            flash(f"A task can be at most {MAX_TASK} characters.", "error")
            return redirect(url_for("notes.view", note_id=note_id))
        due_at, error = parse_due(dues[i] if i < len(dues) else "", offset)
        if error:
            flash(error, "error")
            return redirect(url_for("notes.view", note_id=note_id))
        position += 1
        db.execute("INSERT INTO task_items (note_id, user_id, text, priority, due_at, position)"
                   " VALUES (?, ?, ?, ?, ?, ?)",
                   (note_id, g.user["id"], text,
                    read_priority(priorities[i] if i < len(priorities) else "0"), due_at, position))
        created += 1
    db.commit()
    if created:
        flash(f"{created} task{'' if created == 1 else 's'} added.", "success")
    else:
        flash("Task text cannot be empty.", "error")
    return redirect(url_for("notes.view", note_id=note_id) + "#tasks")


@bp.route("/tasks/<int:task_id>/toggle", methods=("POST",))
@login_required
def toggle(task_id: int):
    task = get_own_task(task_id)
    db = get_db()
    db.execute("UPDATE task_items SET done_at = ? WHERE id = ? AND user_id = ?",
               (None if task["done_at"] else utc_now().strftime(DB_FORMAT), task_id, g.user["id"]))
    db.commit()
    if request.headers.get("Accept") == "application/json":
        return jsonify(ok=True, done=not task["done_at"])
    return redirect(safe_next(request.form.get("next"), "tasks.board"))


@bp.route("/tasks/<int:task_id>/edit", methods=("POST",))
@login_required
def edit(task_id: int):
    task = get_own_task(task_id)
    text = request.form.get("text", "").strip()
    due_at, error = parse_due(request.form.get("due_at"), request.form.get("tz_offset"))
    if not text or len(text) > MAX_TASK:
        error = f"Task text must be 1-{MAX_TASK} characters."
    if error:
        flash(error, "error")
    else:
        db = get_db()
        db.execute("UPDATE task_items SET text = ?, priority = ?, due_at = ? WHERE id = ? AND user_id = ?",
                   (text, read_priority(request.form.get("priority")), due_at, task_id, g.user["id"]))
        db.commit()
        flash("Task updated.", "success")
    return redirect(safe_next(request.form.get("next"), "tasks.board")
                    if request.form.get("next") else url_for("notes.view", note_id=task["note_id"]))


@bp.route("/tasks/<int:task_id>/delete", methods=("POST",))
@login_required
def delete(task_id: int):
    task = get_own_task(task_id)
    db = get_db()
    db.execute("DELETE FROM task_items WHERE id = ? AND user_id = ?", (task_id, g.user["id"]))
    db.commit()
    flash("Task deleted.", "success")
    return redirect(safe_next(request.form.get("next"), "tasks.board")
                    if request.form.get("next") else url_for("notes.view", note_id=task["note_id"]))
