"""Account settings: change password, export notes, delete account."""
import io
import re
import zipfile
from datetime import datetime, timezone

from flask import (
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from .auth import MIN_PASSWORD_LENGTH, login_required
from .categories import CATEGORIES
from .db import get_db

bp = Blueprint("account", __name__, url_prefix="/account")


def current_password_ok(password: str) -> bool:
    """Check the logged-in user's password (used before sensitive changes)."""
    row = get_db().execute("SELECT password_hash FROM users WHERE id = ?",
                           (g.user["id"],)).fetchone()
    return bool(password) and check_password_hash(row["password_hash"], password)


@bp.route("/settings")
@login_required
def settings():
    db = get_db()
    counts = db.execute(
        "SELECT COUNT(*) AS total, SUM(deleted_at IS NOT NULL) AS trash"
        " FROM notes WHERE user_id = ?",
        (g.user["id"],),
    ).fetchone()
    return render_template("account/settings.html", total=counts["total"],
                           trash=counts["trash"] or 0, min_password=MIN_PASSWORD_LENGTH)


@bp.route("/password", methods=("POST",))
@login_required
def change_password():
    current = request.form.get("current", "")
    new = request.form.get("new", "")
    confirm = request.form.get("confirm", "")

    if not current_password_ok(current):
        error = "Your current password is incorrect."
    elif len(new) < MIN_PASSWORD_LENGTH:
        error = f"New password must be at least {MIN_PASSWORD_LENGTH} characters."
    elif new != confirm:
        error = "New passwords do not match."
    elif new == current:
        error = "New password must be different from the current one."
    else:
        error = None

    if error:
        flash(error, "error")
    else:
        db = get_db()
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                   (generate_password_hash(new), g.user["id"]))
        db.commit()
        flash("Password changed.", "success")
    return redirect(url_for("account.settings"))


def _file_name(number: int, title: str) -> str:
    """'My first note!' -> '001-My-first-note.txt' (safe for every operating system)."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:40] or "note"
    return f"{number:03d}-{slug}.txt"


@bp.route("/export")
@login_required
def export_notes():
    """Download all active notes as a .zip of text files (built in memory)."""
    notes = get_db().execute(
        "SELECT * FROM notes WHERE user_id = ? AND deleted_at IS NULL ORDER BY created_at, id",
        (g.user["id"],),
    ).fetchall()

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for number, note in enumerate(notes, start=1):
            text = (
                f"{note['title']}\n"
                f"{'=' * len(note['title'])}\n"
                f"Category: {CATEGORIES.get(note['category'], note['category'])}\n"
                f"Pinned:   {'yes' if note['pinned'] else 'no'}\n"
                f"Due:      {note['due_at'] + ' UTC' if note['due_at'] else '-'}"
                f"{' (done)' if note['completed_at'] else ''}\n"
                f"Created:  {note['created_at']} UTC\n"
                f"Updated:  {note['updated_at']} UTC\n\n"
                f"{note['content']}\n"
            )
            zf.writestr(_file_name(number, note["title"]), text)
    buffer.seek(0)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return send_file(buffer, mimetype="application/zip", as_attachment=True,
                     download_name=f"notely-{g.user['username']}-{today}.zip")


@bp.route("/delete", methods=("POST",))
@login_required
def delete_account():
    """Delete the user and (through ON DELETE CASCADE) all of their notes."""
    if not current_password_ok(request.form.get("password", "")):
        flash("Password is incorrect. Your account was not deleted.", "error")
        return redirect(url_for("account.settings"))
    db = get_db()
    db.execute("DELETE FROM users WHERE id = ?", (g.user["id"],))
    db.commit()
    session.clear()
    flash("Your account and all your notes have been deleted.", "info")
    return redirect(url_for("auth.login"))
