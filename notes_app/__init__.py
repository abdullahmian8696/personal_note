"""Personal Notes Web App - application factory."""
import os
from datetime import timedelta

from flask import Flask, redirect, render_template, url_for


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask app.

    Using a factory lets the tests build a separate app with a temporary database.
    """
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        # In production set SECRET_KEY as an environment variable.
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-change-me"),
        DATABASE=os.path.join(app.instance_path, "notes.sqlite"),
        # Cookie hardening: JavaScript cannot read the session cookie (HttpOnly)
        # and other websites cannot send it along with their requests (SameSite).
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        # On a real HTTPS server (e.g. PythonAnywhere) set SESSION_COOKIE_SECURE=1
        # so the cookie is only ever sent over HTTPS.
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        # Login protection: lock an account after too many wrong passwords.
        MAX_FAILED_LOGINS=5,
        LOCKOUT_MINUTES=5,
        # Log users out after this many minutes without activity (set the
        # IDLE_TIMEOUT_MINUTES environment variable to e.g. 2 for a quick demo).
        IDLE_TIMEOUT_MINUTES=int(os.environ.get("IDLE_TIMEOUT_MINUTES", 30)),
        # Uploads (import) larger than this are refused before they are read.
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        # Locked notes: how much work it takes to turn a PIN into a key (slows guessing).
        VAULT_KDF_ITERATIONS=int(os.environ.get("VAULT_KDF_ITERATIONS", 300_000)),
        # Optional AI assistant: set ANTHROPIC_API_KEY to use Claude instead of the
        # built-in assistant. Never put the key in the code or on GitHub.
        ANTHROPIC_API_KEY=os.environ.get("ANTHROPIC_API_KEY", ""),
        AI_MODEL=os.environ.get("NOTELY_AI_MODEL", "claude-haiku-5-5"),
        AI_HOURLY_LIMIT=int(os.environ.get("AI_HOURLY_LIMIT", 40)),
    )
    if test_config is not None:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    from . import (
        account,
        assistant,
        auth,
        csrf,
        db,
        deadlines,
        filters,
        focus,
        markdown_render,
        notes,
        reminders,
        tasks,
        transfer,
        vault,
        versions,
    )
    db.init_app(app)
    csrf.init_app(app)
    filters.init_app(app)
    deadlines.init_app(app)
    markdown_render.init_app(app)
    reminders.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(notes.bp)
    app.register_blueprint(account.bp)
    app.register_blueprint(focus.bp)
    for module in (versions, tasks, reminders, transfer, vault, assistant):
        app.register_blueprint(module.bp)

    # Create the tables automatically the first time the app starts.
    with app.app_context():
        db.ensure_schema()

    @app.route("/")
    def index():
        return redirect(url_for("notes.dashboard"))

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("errors/400.html"), 400

    @app.errorhandler(413)
    def too_large(error):
        return render_template("errors/400.html", message="The upload is too large (max 5 MB)."), 413

    return app
