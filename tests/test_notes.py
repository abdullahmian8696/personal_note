"""Tests for the notes features and note privacy."""
from notes_app.db import get_db

from .conftest import post


def create_note(client, title="My note", content="Hello"):
    return post(client, "/notes/new", {"title": title, "content": content})


def login_as(auth, username="alice", password="secret123"):
    auth.register(username, password)
    auth.login(username, password)


# ---------- Required by the assignment ----------

def test_user_cannot_open_another_users_note(app, client, auth):
    # Alice creates a note (id 1)
    login_as(auth, "alice")
    create_note(client, "Alice secret", "private")
    auth.logout()

    # Bob logs in and tries to reach it by changing the id in the URL
    login_as(auth, "bob")
    assert client.get("/notes/1").status_code == 404
    assert client.get("/notes/1/edit").status_code == 404
    assert post(client, "/notes/1/edit", {"title": "hacked", "content": "x"}).status_code == 404
    assert post(client, "/notes/1/pin").status_code == 404
    assert post(client, "/notes/1/delete").status_code == 404
    assert b"Alice secret" not in client.get("/notes/").data

    # Alice's note is untouched
    with app.app_context():
        note = get_db().execute("SELECT * FROM notes WHERE id = 1").fetchone()
    assert note["title"] == "Alice secret"
    assert note["pinned"] == 0


# ---------- Core features ----------

def test_create_view_edit_delete(client, auth):
    login_as(auth)
    response = create_note(client, "Shopping", "milk, eggs")
    assert b"Note created" in response.data and b"milk, eggs" in response.data
    assert b"Shopping" in client.get("/notes/").data

    post(client, "/notes/1/edit", {"title": "Groceries", "content": "bread"})
    page = client.get("/notes/1").data
    assert b"Groceries" in page and b"bread" in page

    post(client, "/notes/1/delete")
    assert client.get("/notes/1").status_code == 404


def test_note_validation(client, auth):
    login_as(auth)
    assert b"Title is required" in create_note(client, "", "x").data
    assert b"Content is required" in create_note(client, "x", "").data
    assert b"at most 120 characters" in create_note(client, "t" * 121, "x").data


def test_search(client, auth):
    login_as(auth)
    create_note(client, "Python exam", "study flask")
    create_note(client, "Groceries", "milk")
    page = client.get("/notes/?q=flask").data
    assert b"Python exam" in page and b"Groceries" not in page
    assert b"No matches" in client.get("/notes/?q=zzz").data


def test_sort_by_title(client, auth):
    login_as(auth)
    create_note(client, "Banana", "b")
    create_note(client, "apple", "a")
    page = client.get("/notes/?sort=title").data.decode()
    assert page.index("apple") < page.index("Banana")
    # Unknown sort values fall back safely (no SQL injection possible)
    assert client.get("/notes/?sort=id;DROP TABLE notes").status_code == 200


def test_pinned_notes_come_first(client, auth):
    login_as(auth)
    create_note(client, "First note", "a")
    create_note(client, "Second note", "b")
    post(client, "/notes/1/pin")
    page = client.get("/notes/").data.decode()
    assert page.index("First note") < page.index("Second note")
    post(client, "/notes/1/pin")  # unpin again
    page = client.get("/notes/?sort=created").data.decode()
    assert page.index("Second note") < page.index("First note")


def test_pin_redirect_cannot_leave_the_site(client, auth):
    login_as(auth)
    create_note(client)
    response = post(client, "/notes/1/pin", {"next": "https://evil.example"},
                    follow_redirects=False)
    assert response.headers["Location"].endswith("/notes/")


def test_empty_state_and_404_page(client, auth):
    login_as(auth)
    assert b"No notes yet" in client.get("/notes/").data
    response = client.get("/notes/999")
    assert response.status_code == 404
    assert b"Note not found" in response.data


def test_old_database_is_upgraded(tmp_path):
    """A version-1 database (no pinned/category/goal) is upgraded without losing notes."""
    import sqlite3

    from notes_app import create_app

    path = tmp_path / "old.sqlite"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT);
        CREATE TABLE notes (id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT, content TEXT,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO users VALUES (1, 'old', 'x');
        INSERT INTO notes (user_id, title, content) VALUES (1, 'kept', 'yes');
    """)
    con.close()
    create_app({"TESTING": True, "DATABASE": str(path)})
    con = sqlite3.connect(path)
    row = con.execute("SELECT title, pinned, category, deleted_at FROM notes").fetchone()
    user = con.execute("SELECT weekly_goal, failed_logins, locked_until FROM users").fetchone()
    con.close()
    assert row == ("kept", 0, "personal", None)
    assert user == (5, 0, None)
