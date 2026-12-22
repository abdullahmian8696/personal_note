"""Database helpers (plain sqlite3 so the SQL is easy to read)."""
import re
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


def _schema_sql() -> str:
    with current_app.open_resource("schema.sql") as f:
        return f.read().decode("utf8")


# Indexes make the most common queries fast (they are created if missing).
INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_notes_user_updated ON notes (user_id, deleted_at, updated_at)",
    "CREATE INDEX IF NOT EXISTS idx_notes_user_due ON notes (user_id, due_at)",
    "CREATE INDEX IF NOT EXISTS idx_notes_user_created ON notes (user_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_note_tags_tag ON note_tags (tag_id)",
    "CREATE INDEX IF NOT EXISTS idx_versions_note ON note_versions (note_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_tasks_user ON task_items (user_id, done_at, due_at)",
    "CREATE INDEX IF NOT EXISTS idx_reminders_user ON reminders (user_id, dismissed_at, remind_at)",
    "CREATE INDEX IF NOT EXISTS idx_focus_user ON focus_sessions (user_id, completed_at)",
    "CREATE INDEX IF NOT EXISTS idx_ai_user ON ai_requests (user_id, created_at)",
]

# Columns added after the first version of the app: (table, column, definition).
NEW_COLUMNS = [
    ("notes", "pinned", "INTEGER NOT NULL DEFAULT 0"),
    ("notes", "category", "TEXT NOT NULL DEFAULT 'personal'"),
    ("notes", "deleted_at", "TIMESTAMP"),
    ("notes", "due_at", "TEXT"),
    ("notes", "completed_at", "TEXT"),
    ("notes", "favorite", "INTEGER NOT NULL DEFAULT 0"),
    ("notes", "priority", "INTEGER NOT NULL DEFAULT 0"),
    ("notes", "locked", "INTEGER NOT NULL DEFAULT 0"),
    ("notes", "archived_at", "TIMESTAMP"),
    ("users", "weekly_goal", "INTEGER NOT NULL DEFAULT 5"),
    ("users", "failed_logins", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "locked_until", "TEXT"),
    ("users", "vault_hash", "TEXT"),
    ("users", "vault_salt", "TEXT"),
    ("users", "lock_minutes", "INTEGER NOT NULL DEFAULT 5"),
    ("users", "notify_browser", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "created_at", "TIMESTAMP"),
]


def init_db() -> None:
    """Create the tables from schema.sql (deletes existing data)."""
    db = get_db()
    db.executescript(_schema_sql())
    for sql in INDEXES:
        db.execute(sql)
    db.commit()


def _add_column_if_missing(table: str, column: str, definition: str) -> None:
    db = get_db()
    columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def ensure_schema() -> None:
    """Make sure the database is ready without deleting anything.

    - If there are no tables yet, create them.
    - If the database comes from an older version of the app, create the new
      tables and add the new columns. Existing notes are kept.
    """
    db = get_db()
    tables = {row["name"] for row in
              db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "users" not in tables:
        init_db()
        return
    # Every "CREATE TABLE" in schema.sql, run with IF NOT EXISTS (one source of truth).
    for statement in re.findall(r"CREATE TABLE \w+ \(.*?\n\);", _schema_sql(), re.S):
        db.execute(statement.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1))
    for table, column, definition in NEW_COLUMNS:
        _add_column_if_missing(table, column, definition)
    for sql in INDEXES:
        db.execute(sql)
    db.commit()


@click.command("init-db")
def init_db_command() -> None:
    """Reset the database: delete everything and create empty tables."""
    init_db()
    click.echo("Initialized the database.")


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
