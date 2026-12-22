"""User accounts: register, login, logout and the login_required decorator."""
import functools
import math
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")

USERNAME_RULE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
MIN_PASSWORD_LENGTH = 6


def idle_message(minutes: int) -> str:
    unit = "minute" if minutes == 1 else "minutes"
    return f"You were logged out after {minutes} {unit} without activity."


@bp.before_app_request
def load_logged_in_user() -> None:
    """Before every request, put the logged-in user (or None) in g.user.

    Also logs the user out if they were inactive for too long: every request
    stores the current time in session["last_seen"]; if the gap since the last
    request is bigger than IDLE_TIMEOUT_MINUTES, the session is cleared.
    """
    user_id = session.get("user_id")
    g.user = None
    if user_id is None:
        return
    now = int(time.time())
    timeout = current_app.config["IDLE_TIMEOUT_MINUTES"] * 60
    last_seen = session.get("last_seen", now)
    if now - last_seen > timeout:
        session.clear()
        flash(idle_message(timeout // 60), "info")
        return
    session["last_seen"] = now
    g.user = get_db().execute(
        "SELECT id, username, weekly_goal, vault_hash, vault_salt, lock_minutes,"
        " notify_browser, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def login_required(view):
    """Redirect to the login page if nobody is logged in."""
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to see your notes.", "info")
            return redirect(url_for("auth.login"))
        return view(**kwargs)
    return wrapped_view


def minutes_locked(user: sqlite3.Row) -> int:
    """How many minutes this account is still locked for (0 = not locked)."""
    if not user["locked_until"]:
        return 0
    seconds = (datetime.fromisoformat(user["locked_until"])
               - datetime.now(timezone.utc)).total_seconds()
    return math.ceil(seconds / 60) if seconds > 0 else 0


def record_failed_login(user: sqlite3.Row) -> bool:
    """Count a wrong password. Lock the account after too many. Returns True if locked."""
    max_tries = current_app.config["MAX_FAILED_LOGINS"]
    failed = user["failed_logins"] + 1
    locked_until = None
    if failed >= max_tries:
        lock = timedelta(minutes=current_app.config["LOCKOUT_MINUTES"])
        until = datetime.now(timezone.utc) + lock
        locked_until = until.isoformat(timespec="seconds")
        failed = 0
    db = get_db()
    db.execute("UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?",
               (failed, locked_until, user["id"]))
    db.commit()
    return locked_until is not None


def validate_registration(username: str, password: str, confirm: str) -> str | None:
    """Return an error message, or None if the form is valid."""
    if not username:
        return "Username is required."
    if not USERNAME_RULE.match(username):
        return "Username must be 3-20 characters: letters, numbers or _ only."
    if not password:
        return "Password is required."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if password != confirm:
        return "Passwords do not match."
    return None


@bp.route("/register", methods=("GET", "POST"))
def register():
    if g.user:
        return redirect(url_for("notes.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        error = validate_registration(username, password, confirm)

        if error is None:
            try:
                db = get_db()
                db.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                # The UNIQUE constraint on username was violated.
                error = f"Username '{username}' is already taken."
            else:
                flash("Account created. You can log in now.", "success")
                return redirect(url_for("auth.login"))

        flash(error, "error")

    return render_template("auth/register.html")


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user:
        return redirect(url_for("notes.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        error = None
        user = None

        if not username or not password:
            error = "Username and password are required."
        else:
            user = get_db().execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            minutes = minutes_locked(user) if user else 0
            if minutes:
                # Even the right password is refused while the account is locked.
                error = (f"Too many failed attempts. Try again in {minutes} "
                         f"minute{'' if minutes == 1 else 's'}.")
            # Same message for unknown user and wrong password,
            # so attackers cannot find out which usernames exist.
            elif user is None or not check_password_hash(user["password_hash"], password):
                error = "Incorrect username or password."
                if user is not None and record_failed_login(user):
                    lock = current_app.config["LOCKOUT_MINUTES"]
                    error = (f"Too many failed attempts. Your account is locked "
                             f"for {lock} minutes.")

        if error is None:
            db = get_db()                # a correct login resets the counter
            db.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = ?",
                       (user["id"],))
            db.commit()
            session.clear()              # drop any old session data
            session["user_id"] = user["id"]
            session["last_seen"] = int(time.time())
            session.permanent = True     # stay logged in for 7 days
            flash(f"Welcome back, {user['username']}!", "success")
            return redirect(url_for("notes.dashboard"))

        flash(error, "error")

    return render_template("auth/login.html")


@bp.route("/logout", methods=("POST",))
def logout():
    session.clear()
    if request.form.get("reason") == "timeout":
        flash(idle_message(current_app.config["IDLE_TIMEOUT_MINUTES"]), "info")
    else:
        flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/ping")
def ping():
    """Called by JavaScript ("Stay logged in", or while the user is active) to keep
    the session alive. Visiting any page also counts as activity."""
    if g.user is None:
        return jsonify(ok=False), 401
    return jsonify(ok=True, timeout=current_app.config["IDLE_TIMEOUT_MINUTES"] * 60)
