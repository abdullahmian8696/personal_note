"""Tests for deadlines/tasks, autosave, the focus timer, session timeout and Ctrl+K search."""
import json
from datetime import datetime, timedelta

from flask import session

from notes_app.db import get_db
from notes_app.deadlines import DB_FORMAT, deadline_status, parse_due, utc_now

from .conftest import post


def login_as(auth, username="alice", password="secret123"):
    auth.register(username, password)
    auth.login(username, password)


def new_note(client, title="Task", content="x", **extra):
    return post(client, "/notes/new", {"title": title, "content": content, **extra})


def row(app, sql, *params):
    with app.app_context():
        return get_db().execute(sql, params).fetchone()


# ---------- deadlines.py (pure Python) ----------

def test_parse_due_converts_local_time_to_utc():
    # Pakistan is UTC+5, so the browser's offset is -300 minutes.
    assert parse_due("2026-12-20T18:30", "-300") == ("2026-12-20 13:30:00", None)
    # Istanbul is UTC+3
    assert parse_due("2026-12-20T18:30", "-180") == ("2026-12-20 15:30:00", None)
    # No offset sent: treat the value as UTC
    assert parse_due("2026-12-20T18:30", None) == ("2026-12-20 18:30:00", None)


def test_parse_due_empty_and_invalid():
    assert parse_due("", "0") == (None, None)
    assert parse_due("next friday", "0") == (None, "Please enter a valid due date.")
    assert parse_due("1999-01-01T10:00", "0")[1].startswith("Due date must be between")
    # nonsense offsets are ignored instead of crashing
    assert parse_due("2026-12-20T18:30", "abc") == ("2026-12-20 18:30:00", None)
    assert parse_due("2026-12-20T18:30", "99999") == ("2026-12-20 18:30:00", None)


def test_deadline_status():
    now = datetime(2026, 12, 20, 12, 0, 0)
    assert deadline_status(None, None, now) is None
    assert deadline_status("2026-12-20 11:00:00", None, now) == "overdue"
    assert deadline_status("2026-12-20 20:00:00", None, now) == "soon"
    assert deadline_status("2026-12-25 12:00:00", None, now) == "later"
    assert deadline_status("2026-12-20 11:00:00", "2026-12-20 10:00:00", now) == "done"


# ---------- Tasks: due dates and done ----------

def test_create_note_with_due_date(app, client, auth):
    login_as(auth)
    page = new_note(client, "Report", due_at="2030-01-15T09:00", tz_offset="-300").data
    assert b"Time left" in page                       # countdown banner on the note page
    assert row(app, "SELECT due_at FROM notes")[0] == "2030-01-15 04:00:00"


def test_invalid_due_date_is_rejected(client, auth):
    login_as(auth)
    page = new_note(client, due_at="31/31/2026").data
    assert b"Please enter a valid due date" in page
    assert b"No notes yet" in client.get("/notes/").data


def test_edit_can_clear_due_date(app, client, auth):
    login_as(auth)
    new_note(client, due_at="2030-01-15T09:00")
    post(client, "/notes/1/edit", {"title": "Task", "content": "x", "due_at": ""})
    assert row(app, "SELECT due_at FROM notes")[0] is None


def test_mark_task_done_and_undo(app, client, auth):
    login_as(auth)
    new_note(client, due_at="2030-01-15T09:00")
    assert b"Task completed" in post(client, "/notes/1/done").data
    assert row(app, "SELECT completed_at FROM notes")[0] is not None
    assert b"marked as not done" in post(client, "/notes/1/done").data
    assert row(app, "SELECT completed_at FROM notes")[0] is None


def test_tasks_view_and_overdue_counts(app, client, auth):
    login_as(auth)
    new_note(client, "Late task", due_at="2020-05-01T09:00")       # overdue
    new_note(client, "Future task", due_at="2030-05-01T09:00")
    new_note(client, "Plain note")                                  # no deadline
    page = client.get("/notes/?tasks=1").data.decode()
    assert "Late task" in page and "Future task" in page and "Plain note" not in page
    assert page.index("Late task") < page.index("Future task")      # soonest first
    assert 'class="due due-overdue"' in page
    dash = client.get("/notes/dashboard").data.decode()
    assert 'data-stat="tasks">2<' in dash
    assert "1 overdue" in dash
    assert dash.index("Late task") < dash.index("Future task")      # upcoming deadlines panel


def test_other_user_cannot_touch_my_tasks(client, auth):
    login_as(auth, "alice")
    new_note(client, due_at="2030-01-15T09:00")
    auth.logout()
    login_as(auth, "bob")
    assert post(client, "/notes/1/done").status_code == 404
    assert post(client, "/notes/1/autosave", {"title": "x", "content": "y"}).status_code == 404


# ---------- Autosave ----------

def test_autosave_saves_and_returns_json(app, client, auth):
    login_as(auth)
    new_note(client, "Old", "old text")
    response = post(client, "/notes/1/autosave",
                    {"title": "New", "content": "new text", "category": "work"},
                    follow_redirects=False)
    assert response.status_code == 200 and response.get_json()["ok"] is True
    note = row(app, "SELECT title, content, category FROM notes")
    assert tuple(note) == ("New", "new text", "work")


def test_autosave_validation_error(app, client, auth):
    login_as(auth)
    new_note(client, "Keep", "keep")
    response = post(client, "/notes/1/autosave", {"title": "", "content": "x"},
                    follow_redirects=False)
    assert response.status_code == 400
    assert response.get_json() == {"ok": False, "error": "Title is required."}
    assert row(app, "SELECT title FROM notes")[0] == "Keep"


def test_autosave_needs_csrf_token(client, auth):
    login_as(auth)
    new_note(client)
    assert client.post("/notes/1/autosave", data={"title": "a", "content": "b"}).status_code == 400


# ---------- Focus timer ----------

def test_focus_session_is_logged_and_shown(app, client, auth):
    login_as(auth)
    response = post(client, "/focus/sessions", {"minutes": "25"}, follow_redirects=False)
    assert response.get_json() == {"ok": True, "week": {"sessions": 1, "minutes": 25}}
    post(client, "/focus/sessions", {"minutes": "25"})
    assert 'data-stat="focus">50<' in client.get("/notes/dashboard").data.decode()


def test_focus_session_validation(client, auth):
    login_as(auth)
    for bad in ["0", "91", "abc", ""]:
        response = post(client, "/focus/sessions", {"minutes": bad}, follow_redirects=False)
        assert response.status_code == 400


def test_focus_minutes_are_private(client, auth):
    login_as(auth, "alice")
    post(client, "/focus/sessions", {"minutes": "25"})
    auth.logout()
    login_as(auth, "bob")
    assert 'data-stat="focus">0<' in client.get("/notes/dashboard").data.decode()


# ---------- Session timeout ----------

def test_idle_session_is_logged_out(app, client, auth):
    login_as(auth)
    with client.session_transaction() as sess:                 # pretend 31 minutes passed
        sess["last_seen"] -= 31 * 60
    with client:
        response = client.get("/notes/", follow_redirects=True)
        assert b"logged out after 30 minutes without activity" in response.data
        assert "user_id" not in session


def test_activity_keeps_session_alive(client, auth):
    login_as(auth)
    with client.session_transaction() as sess:                 # 29 minutes: still fine
        sess["last_seen"] -= 29 * 60
    response = client.get("/auth/ping")
    assert response.get_json()["ok"] is True
    with client.session_transaction() as sess:                 # ping updated last_seen
        assert sess["last_seen"] >= int(datetime.now().timestamp()) - 5


def test_ping_when_logged_out(client):
    assert client.get("/auth/ping").status_code == 401


def test_timeout_logout_message(client, auth):
    login_as(auth)
    response = post(client, "/auth/logout", {"reason": "timeout"})
    assert b"without activity" in response.data


# ---------- Ctrl+K search ----------

def test_palette_search_returns_own_active_notes(client, auth):
    login_as(auth, "alice")
    new_note(client, "Flask exam", "study blueprints", category="study")
    new_note(client, "Groceries", "milk")
    new_note(client, "Old flask note", "x")
    post(client, "/notes/3/delete")                            # in Trash -> hidden
    auth.logout()
    login_as(auth, "bob")
    new_note(client, "Bob flask", "x")
    auth.logout()
    auth.login("alice", "secret123")

    results = client.get("/notes/search.json?q=flask").get_json()["results"]
    assert [r["title"] for r in results] == ["Flask exam"]
    assert results[0]["category_label"] == "Study"
    assert results[0]["url"] == "/notes/1"
    everything = client.get("/notes/search.json").get_json()["results"]
    assert {r["title"] for r in everything} == {"Flask exam", "Groceries"}


def test_palette_search_is_safe_json(client, auth):
    login_as(auth)
    new_note(client, '<script>alert(1)</script>', "x")
    data = json.loads(client.get("/notes/search.json?q=script").data)
    # returned as plain text; the palette shows it with textContent, never as HTML
    assert data["results"][0]["title"] == "<script>alert(1)</script>"


def test_due_soon_is_marked(app, client, auth):
    login_as(auth)
    soon = (utc_now() + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    new_note(client, "Soon", due_at=soon, tz_offset="0")
    assert 'class="due due-soon"' in client.get("/notes/").data.decode()
    assert row(app, "SELECT due_at FROM notes")[0] == datetime.strptime(
        soon, "%Y-%m-%dT%H:%M").strftime(DB_FORMAT)
