"""Tests for account settings, login lockout, export and the Trash."""
import io
import zipfile
from datetime import datetime, timedelta, timezone

from flask import session

from notes_app.db import get_db

from .conftest import post


def login_as(auth, username="alice", password="secret123"):
    auth.register(username, password)
    auth.login(username, password)


def count(app, sql, *params):
    with app.app_context():
        return get_db().execute(sql, params).fetchone()[0]


# ---------- Change password ----------

def test_change_password(client, auth):
    login_as(auth)

    def change(current, new, confirm):
        form = {"current": current, "new": new, "confirm": confirm}
        return post(client, "/account/password", form).data

    assert b"current password is incorrect" in change("wrong", "newpass1", "newpass1")
    assert b"at least 6 characters" in change("secret123", "123", "123")
    assert b"do not match" in change("secret123", "newpass1", "newpass2")
    assert b"must be different" in change("secret123", "secret123", "secret123")
    assert b"Password changed" in change("secret123", "newpass1", "newpass1")

    auth.logout()
    assert b"Incorrect username or password" in auth.login("alice", "secret123").data
    with client:
        auth.login("alice", "newpass1")
        assert "user_id" in session


# ---------- Delete account ----------

def test_delete_account_needs_password(app, client, auth):
    login_as(auth)
    post(client, "/notes/new", {"title": "a", "content": "b"})
    assert b"Password is incorrect" in post(client, "/account/delete", {"password": "nope"}).data
    assert count(app, "SELECT COUNT(*) FROM users") == 1


def test_delete_account_removes_user_and_notes(app, client, auth):
    login_as(auth, "alice")
    post(client, "/notes/new", {"title": "a", "content": "b"})
    auth.logout()
    login_as(auth, "bob")
    post(client, "/notes/new", {"title": "bob's", "content": "x"})
    with client:
        response = post(client, "/account/delete", {"password": "secret123"})
        assert b"have been deleted" in response.data
        assert "user_id" not in session
    assert count(app, "SELECT COUNT(*) FROM users WHERE username = 'bob'") == 0
    assert count(app, "SELECT COUNT(*) FROM notes") == 1          # only Alice's note is left
    assert b"Incorrect username or password" in auth.login("bob", "secret123").data


# ---------- Export ----------

def test_export_contains_only_own_active_notes(client, auth):
    login_as(auth, "alice")
    post(client, "/notes/new",
         {"title": "Exam plan!", "content": "Study flask", "category": "study"})
    post(client, "/notes/new", {"title": "Old idea", "content": "trash me"})
    post(client, "/notes/2/delete")                               # moved to Trash -> not exported
    auth.logout()
    login_as(auth, "bob")
    post(client, "/notes/new", {"title": "Bob secret", "content": "x"})
    auth.logout()

    auth.login("alice", "secret123")
    response = client.get("/account/export")
    assert response.mimetype == "application/zip"
    assert "attachment" in response.headers["Content-Disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.data))
    assert archive.namelist() == ["001-Exam-plan.txt"]
    text = archive.read("001-Exam-plan.txt").decode()
    assert "Study flask" in text and "Category: Study" in text


# ---------- Login lockout ----------

def test_account_locks_after_five_wrong_passwords(app, client, auth):
    auth.register("alice", "secret123")
    for _ in range(4):
        assert b"Incorrect username or password" in auth.login("alice", "wrong").data
    assert b"locked for 5 minutes" in auth.login("alice", "wrong").data
    # Even the correct password is refused while locked.
    with client:
        response = auth.login("alice", "secret123")
        assert b"Too many failed attempts. Try again in 5 minutes" in response.data
        assert "user_id" not in session

    # When the lock time has passed, the right password works again.
    past = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(timespec="seconds")
    with app.app_context():
        get_db().execute("UPDATE users SET locked_until = ?", (past,))
        get_db().commit()
    with client:
        auth.login("alice", "secret123")
        assert "user_id" in session


def test_successful_login_resets_failed_counter(app, auth):
    auth.register("alice", "secret123")
    for _ in range(4):
        auth.login("alice", "wrong")
    auth.login("alice", "secret123")
    assert count(app, "SELECT failed_logins FROM users") == 0
    auth.logout()
    # 4 more wrong tries do not lock, because the counter started again
    for _ in range(4):
        assert b"Incorrect username" in auth.login("alice", "wrong").data


# ---------- Trash ----------

def test_delete_moves_note_to_trash_and_restore(app, client, auth):
    login_as(auth)
    post(client, "/notes/new", {"title": "Keep me", "content": "x"})
    post(client, "/notes/1/pin")
    assert b"moved to Trash" in post(client, "/notes/1/delete").data

    assert client.get("/notes/1").status_code == 404              # hidden from normal pages
    assert b"Keep me" not in client.get("/notes/").data
    assert b'data-stat="total">0<' in client.get("/notes/dashboard").data
    assert b"Keep me" in client.get("/notes/trash").data

    assert b"Note restored" in post(client, "/notes/1/restore").data
    assert client.get("/notes/1").status_code == 200
    assert count(app, "SELECT pinned FROM notes WHERE id = 1") == 0   # deleting unpins


def test_purge_and_empty_trash(app, client, auth):
    login_as(auth)
    for title in ["a", "b", "c"]:
        post(client, "/notes/new", {"title": title, "content": "x"})
        post(client, f"/notes/{ {'a': 1, 'b': 2, 'c': 3}[title] }/delete")
    assert b"deleted forever" in post(client, "/notes/1/purge").data
    assert count(app, "SELECT COUNT(*) FROM notes") == 2
    assert b"2 notes deleted" in post(client, "/notes/trash/empty").data
    assert count(app, "SELECT COUNT(*) FROM notes") == 0
    assert b"Trash is empty" in client.get("/notes/trash").data


def test_cannot_purge_active_note_or_other_users_trash(client, auth):
    login_as(auth, "alice")
    post(client, "/notes/new", {"title": "active", "content": "x"})
    post(client, "/notes/new", {"title": "trashed", "content": "x"})
    post(client, "/notes/2/delete")
    assert post(client, "/notes/1/purge").status_code == 404      # not in the Trash
    assert post(client, "/notes/1/restore").status_code == 404
    auth.logout()
    login_as(auth, "bob")
    assert post(client, "/notes/2/restore").status_code == 404    # Alice's trash
    assert post(client, "/notes/2/purge").status_code == 404
    assert b"trashed" not in client.get("/notes/trash").data


def test_old_trash_is_purged_after_30_days(app, client, auth):
    login_as(auth)
    post(client, "/notes/new", {"title": "ancient", "content": "x"})
    post(client, "/notes/new", {"title": "recent", "content": "x"})
    post(client, "/notes/1/delete")
    post(client, "/notes/2/delete")
    with app.app_context():
        get_db().execute("UPDATE notes SET deleted_at = datetime('now', '-31 days') WHERE id = 1")
        get_db().commit()
    page = client.get("/notes/trash").data
    assert b"ancient" not in page and b"recent" in page
    assert count(app, "SELECT COUNT(*) FROM notes") == 1


def test_settings_page(client, auth):
    login_as(auth)
    page = client.get("/account/settings").data
    assert b"Change password" in page and b"Delete account" in page and b"Appearance" in page
