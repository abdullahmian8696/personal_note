import os
import tempfile

import pytest

from notes_app import create_app
from notes_app.csrf import TOKEN_KEY


@pytest.fixture
def app():
    """A fresh app with its own temporary database for every test."""
    db_fd, db_path = tempfile.mkstemp()
    app = create_app({"TESTING": True, "DATABASE": db_path, "SECRET_KEY": "test"})
    yield app
    os.close(db_fd)
    os.unlink(db_path)


@pytest.fixture
def client(app):
    return app.test_client()


def post(client, url, data=None, follow_redirects=True):
    """POST like a real browser form: include the CSRF token from the session."""
    with client.session_transaction() as sess:
        token = sess.setdefault(TOKEN_KEY, "test-csrf-token")
    data = dict(data or {}, csrf_token=token)
    return client.post(url, data=data, follow_redirects=follow_redirects)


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
