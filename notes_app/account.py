"""Account settings: change password, export notes, delete account."""
import re

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from .auth import MIN_PASSWORD_LENGTH, login_required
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
    from .vault import MAX_PIN, MIN_PIN, count_locked, unlocked_key
    return render_template("account/settings.html", total=counts["total"],
                           trash=counts["trash"] or 0, min_password=MIN_PASSWORD_LENGTH,
                           locked=count_locked(g.user["id"]), vault_open=unlocked_key() is not None,
                           min_pin=MIN_PIN, max_pin=MAX_PIN, ai_enabled=bool(
                               current_app.config.get("ANTHROPIC_API_KEY")))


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
    """Download all active notes as a .zip of text files (same as Export -> TXT)."""
    from .transfer import export_everything
    return export_everything("txt")


@bp.route("/preferences", methods=("POST",))
@login_required
def preferences():
    """Notification preferences."""
    notify = 1 if request.form.get("notify_browser") == "1" else 0
    db = get_db()
    db.execute("UPDATE users SET notify_browser = ? WHERE id = ?", (notify, g.user["id"]))
    db.commit()
    flash("Notification preferences saved.", "success")
    return redirect(url_for("account.settings") + "#notifications")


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
