"""Jinja filters for showing dates.

SQLite stores CURRENT_TIMESTAMP in UTC ("2026-12-03 09:33:01"). We send the
UTC time to the browser in ISO format and a small script (static/app.js)
shows it in the visitor's own time zone, e.g. "5 minutes ago".
"""
from datetime import datetime, timezone

from flask import Flask

DB_FORMAT = "%Y-%m-%d %H:%M:%S"


def _parse(value: str) -> datetime:
    return datetime.strptime(value, DB_FORMAT).replace(tzinfo=timezone.utc)


def iso_utc(value: str) -> str:
    """'2026-12-03 09:33:01' -> '2026-12-03T09:33:01Z' (for JavaScript)."""
    return _parse(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def nice_date(value: str) -> str:
    """Fallback text if JavaScript is off: '3 Dec 2026, 09:33 UTC'."""
    d = _parse(value)
    return f"{d.day} {d.strftime('%b %Y, %H:%M')} UTC"


def init_app(app: Flask) -> None:
    app.jinja_env.filters["iso_utc"] = iso_utc
    app.jinja_env.filters["nice_date"] = nice_date
