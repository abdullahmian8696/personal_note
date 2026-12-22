import os
import tempfile

import pytest

from notes_app import create_app
from notes_app.csrf import TOKEN_KEY


@pytest.fixture
def app():
    """A fresh app with its own temporary database for every test."""
    db_fd, db_path = tempfile.mkstemp()
    app = create_app({"TESTING": True, "DATABASE": db_path, "SECRET_KEY": "test",
                      "VAULT_KDF_ITERATIONS": 1000,      # fast key derivation in tests
                      "ANTHROPIC_API_KEY": ""})          # tests never call the real AI service
    yield app
    os.close(db_fd)
    os.unlink(db_path)


@pytest.fixture
def client(app):
    return app.test_client()


def post(client, url, data=None, follow_redirects=True, **kwargs):
    """POST like a real browser form: include the CSRF token from the session.

    `data` may be a dict or a list of (key, value) pairs (for repeated fields).
    """
    with client.session_transaction() as sess:
        token = sess.setdefault(TOKEN_KEY, "test-csrf-token")
    if isinstance(data, list):
        from werkzeug.datastructures import MultiDict
        data = MultiDict(data + [("csrf_token", token)])
    else:
        data = dict(data or {}, csrf_token=token)
    return client.post(url, data=data, follow_redirects=follow_redirects, **kwargs)


def make_note(client, title="My note", content="Hello", **fields):
    """Create a note and return its id."""
    import re
    response = post(client, "/notes/new", dict({"title": title, "content": content}, **fields))
    match = re.search(r"/notes/(\d+)/edit", response.get_data(as_text=True))
    assert match, "note was not created"
    return int(match.group(1))


def db_rows(app, sql, params=()):
    """Read rows straight from the database (to check what is really stored)."""
    from notes_app.db import get_db
    with app.app_context():
        return [tuple(r) for r in get_db().execute(sql, params).fetchall()]


class AuthActions:
    def __init__(self, client):
        self._client = client

    def register(self, username="alice", password="secret123", confirm=None):
        return post(self._client, "/auth/register", {
            "username": username, "password": password,
            "confirm": password if confirm is None else confirm,
        })

    def login(self, username="alice", password="secret123"):
        return post(self._client, "/auth/login",
                    {"username": username, "password": password})

    def logout(self):
        return post(self._client, "/auth/logout")


@pytest.fixture
def auth(client):
    return AuthActions(client)
