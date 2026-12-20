"""Database helpers (plain sqlite3 so the SQL is easy to read)."""
import sqlite3

import click
from flask import Flask, current_app, g


def get_db() -> sqlite3.Connection:
    """Return one database connection per request."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row          # rows behave like dicts
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Create the tables from schema.sql (deletes existing data)."""
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf8"))


def _add_column_if_missing(table: str, column: str, definition: str) -> None:
    db = get_db()
    columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        db.commit()


def ensure_schema() -> None:
    """Make sure the database is ready without deleting anything.

    - If there are no tables yet, create them.
    - If the database comes from an older version of the app, add the new
      columns. Existing notes are kept.
    """
    db = get_db()
    tables = {row["name"] for row in
              db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "users" not in tables:
        init_db()
        return
    _add_column_if_missing("notes", "pinned", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing("notes", "category", "TEXT NOT NULL DEFAULT 'personal'")
    _add_column_if_missing("users", "weekly_goal", "INTEGER NOT NULL DEFAULT 5")
    _add_column_if_missing("users", "failed_logins", "INTEGER NOT NULL DEFAULT 0")
    _add_column_if_missing("users", "locked_until", "TEXT")
    _add_column_if_missing("notes", "deleted_at", "TIMESTAMP")
    _add_column_if_missing("notes", "due_at", "TEXT")
    _add_column_if_missing("notes", "completed_at", "TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS focus_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        minutes INTEGER NOT NULL,
        completed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE)""")
    db.commit()


@click.command("init-db")
def init_db_command() -> None:
    """Reset the database: delete everything and create empty tables."""
    init_db()
    click.echo("Initialized the database.")


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
