"""Version history: earlier versions of a note can be viewed, compared and restored.

snapshot() is called BEFORE a note changes and stores the old state, except:
- when it is identical to the newest saved version (no duplicates),
- for autosaves less than 10 minutes after the previous autosave version
  (otherwise typing would create hundreds of versions),
- for locked notes (versions would store their text unencrypted).
Only the newest MAX_VERSIONS per note are kept.
"""
import difflib

from flask import Blueprint, abort, flash, g, redirect, render_template, url_for

from .auth import login_required
from .common import get_own_note
from .db import get_db

bp = Blueprint("versions", __name__, url_prefix="/notes")

MAX_VERSIONS = 50
AUTOSAVE_GROUP_MINUTES = 10


def snapshot(note, reason: str = "edit") -> bool:
    """Store the note's current state as a version. Returns True if stored."""
    if note["locked"]:
        return False
    db = get_db()
    last = db.execute("SELECT * FROM note_versions WHERE note_id = ? ORDER BY id DESC LIMIT 1",
                      (note["id"],)).fetchone()
    if last and (last["title"], last["content"], last["category"]) == (
            note["title"], note["content"], note["category"]):
        return False
    if reason == "autosave" and last and last["reason"] == "autosave" and db.execute(
            "SELECT ? > datetime('now', ?)", (last["created_at"],
                                              f"-{AUTOSAVE_GROUP_MINUTES} minutes")).fetchone()[0]:
        return False
    db.execute("INSERT INTO note_versions (note_id, user_id, title, content, category, reason)"
               " VALUES (?, ?, ?, ?, ?, ?)",
               (note["id"], note["user_id"], note["title"], note["content"], note["category"],
                reason))
    db.execute("DELETE FROM note_versions WHERE note_id = ? AND id NOT IN (SELECT id FROM"
               " note_versions WHERE note_id = ? ORDER BY id DESC LIMIT ?)",
               (note["id"], note["id"], MAX_VERSIONS))
    return True


def get_own_version(note_id: int, version_id: int):
    version = get_db().execute(
        "SELECT * FROM note_versions WHERE id = ? AND note_id = ? AND user_id = ?",
        (version_id, note_id, g.user["id"])).fetchone()
    if version is None:
        abort(404)
    return version


def diff_lines(old: str, new: str) -> list[tuple[str, str]]:
    """Line-by-line comparison: [('same'|'del'|'add', line), ...] (difflib from Python)."""
    rows = []
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        kind = {"  ": "same", "- ": "del", "+ ": "add"}.get(line[:2])
        if kind:
            rows.append((kind, line[2:]))
    return rows


@bp.route("/<int:note_id>/history")
@login_required
def history(note_id: int):
    note = get_own_note(note_id)
    versions = get_db().execute(
        "SELECT * FROM note_versions WHERE note_id = ? AND user_id = ? ORDER BY id DESC",
        (note_id, g.user["id"])).fetchall()
    return render_template("notes/history.html", note=note, versions=versions)


@bp.route("/<int:note_id>/history/<int:version_id>")
@login_required
def compare(note_id: int, version_id: int):
    note = get_own_note(note_id)
    version = get_own_version(note_id, version_id)
    rows = diff_lines(version["content"], note["content"] if not note["locked"] else "")
    added = sum(1 for kind, _ in rows if kind == "add")
    removed = sum(1 for kind, _ in rows if kind == "del")
    return render_template("notes/compare.html", note=note, version=version, rows=rows,
                           added=added, removed=removed)


@bp.route("/<int:note_id>/history/<int:version_id>/restore", methods=("POST",))
@login_required
def restore_version(note_id: int, version_id: int):
    note = get_own_note(note_id)
    version = get_own_version(note_id, version_id)
    if note["locked"]:
        flash("Remove the lock before restoring an older version.", "error")
        return redirect(url_for("notes.view", note_id=note_id))
    snapshot(note, "restore")              # so the restore itself can be undone
    db = get_db()
    db.execute("UPDATE notes SET title = ?, content = ?, category = ?, updated_at = CURRENT_TIMESTAMP"
               " WHERE id = ? AND user_id = ?",
               (version["title"], version["content"], version["category"], note_id, g.user["id"]))
    db.commit()
    flash("Version restored. The previous text was saved in the history.", "success")
    return redirect(url_for("notes.view", note_id=note_id))
