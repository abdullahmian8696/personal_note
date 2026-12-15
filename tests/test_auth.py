"""Tests for the extra feature: user accounts."""
import pytest
from flask import session

from notes_app.db import get_db

from .conftest import post

# ---------- The three tests required by the assignment ----------

def test_wrong_password_is_refused(client, auth):
    auth.register("alice", "secret123")
    with client:
        response = auth.login("alice", "wrong-password")
        assert b"Incorrect username or password" in response.data
        assert "user_id" not in session


def test_duplicate_username_is_rejected(app, auth):
    auth.register("alice", "secret123")
    response = auth.register("alice", "another1")
    assert b"already taken" in response.data
    # Usernames are case-insensitive: "ALICE" is the same user.
    assert b"already taken" in auth.register("ALICE", "another1").data
    with app.app_context():
        count = get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0]
    assert count == 1


# (test_user_cannot_open_another_users_note is in test_notes.py)


# ---------- Password safety ----------

def test_password_is_stored_as_hash(app, auth):
    auth.register("alice", "secret123")
    with app.app_context():
        user = get_db().execute("SELECT * FROM users WHERE username='alice'").fetchone()
    assert user["password_hash"] != "secret123"
    assert "secret123" not in user["password_hash"]
    assert user["password_hash"].startswith(("scrypt:", "pbkdf2:"))


# ---------- Validation ----------

def test_unknown_user_gets_same_message_as_wrong_password(auth):
    assert b"Incorrect username or password" in auth.login("nobody", "whatever").data


@pytest.mark.parametrize("username, password, confirm, message", [
    ("", "secret123", "secret123", b"Username is required"),
    ("ab", "secret123", "secret123", b"Username must be 3-20 characters"),
    ("has space", "secret123", "secret123", b"Username must be 3-20 characters"),
    ("a" * 21, "secret123", "secret123", b"Username must be 3-20 characters"),
    ("bob", "", "", b"Password is required"),
    ("bob", "12345", "12345", b"at least 6 characters"),
    ("bob", "secret123", "different", b"Passwords do not match"),
])
def test_register_validation(app, auth, username, password, confirm, message):
    response = auth.register(username, password, confirm)
    assert message in response.data
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_empty_login_shows_error(auth):
    assert b"Username and password are required" in auth.login("", "").data


# ---------- Sessions ----------

def test_login_and_logout(client, auth):
    auth.register()
    with client:
        auth.login()
        assert "user_id" in session
        auth.logout()
        assert "user_id" not in session


def test_notes_require_login(client):
    response = client.get("/notes/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_session_cookie_is_hardened(client, auth):
    auth.register()
    response = post(client, "/auth/login",
                    {"username": "alice", "password": "secret123"}, follow_redirects=False)
    cookie = response.headers["Set-Cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


# ---------- CSRF ----------

def test_post_without_csrf_token_is_refused(client, app):
    form = {"username": "eve", "password": "secret123", "confirm": "secret123"}
    response = client.post("/auth/register", data=form)  # no csrf_token
    assert response.status_code == 400
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_post_with_wrong_csrf_token_is_refused(client):
    with client.session_transaction() as sess:
        sess["_csrf_token"] = "real-token"
    response = client.post("/auth/login", data={"username": "a", "password": "b",
                                                 "csrf_token": "fake-token"})
    assert response.status_code == 400
