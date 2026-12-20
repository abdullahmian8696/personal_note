"""Focus (Pomodoro) timer: the timer runs in the browser (static/app.js);
when a focus session finishes, the browser reports it here so the dashboard
can show how many minutes the user focused this week."""
from flask import Blueprint, g, jsonify, request

from .auth import login_required
from .db import get_db

bp = Blueprint("focus", __name__, url_prefix="/focus")

MIN_MINUTES, MAX_MINUTES = 1, 90


def week_totals(user_id: int) -> dict:
    """Focus sessions and minutes in the last 7 days (today included)."""
    row = get_db().execute(
        "SELECT COUNT(*) AS sessions, COALESCE(SUM(minutes), 0) AS minutes"
        " FROM focus_sessions WHERE user_id = ? AND completed_at >= date('now', '-6 days')",
        (user_id,),
    ).fetchone()
    return {"sessions": row["sessions"], "minutes": row["minutes"]}


@bp.route("/sessions", methods=("POST",))
@login_required
def log_session():
    try:
        minutes = int(request.form.get("minutes", ""))
    except ValueError:
        minutes = 0
    if not MIN_MINUTES <= minutes <= MAX_MINUTES:
        return jsonify(ok=False,
                       error=f"Minutes must be from {MIN_MINUTES} to {MAX_MINUTES}."), 400
    db = get_db()
    db.execute("INSERT INTO focus_sessions (user_id, minutes) VALUES (?, ?)",
               (g.user["id"], minutes))
    db.commit()
    return jsonify(ok=True, week=week_totals(g.user["id"]))
