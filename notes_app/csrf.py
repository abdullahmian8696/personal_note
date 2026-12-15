"""CSRF protection, written by hand so it is easy to explain.

The problem: if a user is logged in, another website could secretly submit a
form to our app (for example "delete note 5") and the browser would send the
user's session cookie with it.

The fix: every form we render contains a random secret token that is also kept
in the user's session. A POST request is accepted only if both match. Another
website cannot read our pages, so it cannot know the token.
"""
import secrets

from flask import Flask, abort, request, session

TOKEN_KEY = "_csrf_token"


def get_csrf_token() -> str:
    """Return this user's token, creating one if needed."""
    if TOKEN_KEY not in session:
        session[TOKEN_KEY] = secrets.token_hex(32)
    return session[TOKEN_KEY]


def check_csrf_token() -> None:
    """Refuse every POST whose form token does not match the session token."""
    if request.method != "POST":
        return
    expected = session.get(TOKEN_KEY)
    sent = request.form.get("csrf_token")
    # compare_digest takes the same time for any input (no timing leaks).
    if not expected or not sent or not secrets.compare_digest(expected, sent):
        abort(400)


def init_app(app: Flask) -> None:
    app.before_request(check_csrf_token)
    # Templates can write {{ csrf_token() }} inside every form.
    app.jinja_env.globals["csrf_token"] = get_csrf_token
