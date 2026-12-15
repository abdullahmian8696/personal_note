"""Tests for categories, the dashboard numbers and the weekly goal."""
import re
from datetime import date

from notes_app.db import get_db
from notes_app.stats import compute_dashboard

from .conftest import post


def login_as(auth, username="alice", password="secret123"):
    auth.register(username, password)
    auth.login(username, password)


def stat(html: bytes, name: str) -> str:
    """Read a number from the dashboard, e.g. data-stat="total">3<."""
    match = re.search(rf'data-stat="{name}">([^<]+)<', html.decode())
    return match.group(1).strip()


# ---------- compute_dashboard (pure Python, no database) ----------

def note(created, category="personal", pinned=0, content="one two three"):
    return {"created_at": created, "category": category, "pinned": pinned, "content": content}


def test_compute_dashboard_numbers():
    today = date(2026, 12, 3)
    notes = [
        note("2026-12-03 10:00:00", "study", pinned=1),    # today
        note("2026-12-03 11:00:00", "study"),              # today
        note("2026-11-30 09:00:00", "work"),               # 3 days ago
        note("2026-11-25 09:00:00", "ideas"),              # 8 days ago -> last week
    ]
    s = compute_dashboard(notes, today, weekly_goal=4)

    assert s["total"] == 4
    assert s["pinned"] == 1
    assert s["words"] == 12
    assert [d["count"] for d in s["week"]] == [0, 0, 0, 1, 0, 0, 2]   # Fri .. Thu(today)
    assert s["week"][-1]["percent"] == 100 and s["week"][3]["percent"] == 50
    assert s["this_week"] == 3 and s["last_week"] == 1 and s["change"] == 2
    assert s["goal_percent"] == 75 and s["goal_left"] == 1
    study = next(c for c in s["categories"] if c["key"] == "study")
    assert study["count"] == 2 and study["percent"] == 50


def test_compute_dashboard_with_no_notes():
    s = compute_dashboard([], date(2026, 12, 3), weekly_goal=5)
    assert s["total"] == 0 and s["this_week"] == 0 and s["goal_percent"] == 0
    assert all(c["percent"] == 0 for c in s["categories"])


def test_goal_is_capped_at_100_percent():
    notes = [note("2026-12-03 10:00:00") for _ in range(9)]
    s = compute_dashboard(notes, date(2026, 12, 3), weekly_goal=3)
    assert s["goal_percent"] == 100 and s["goal_left"] == 0


# ---------- Dashboard page ----------

def test_login_goes_to_dashboard(client, auth):
    auth.register()
    response = post(client, "/auth/login", {"username": "alice", "password": "secret123"},
                    follow_redirects=False)
    assert response.headers["Location"].endswith("/notes/dashboard")


def test_dashboard_counts_only_own_notes(client, auth):
    login_as(auth, "alice")
    post(client, "/notes/new", {"title": "A", "content": "one two", "category": "work"})
    post(client, "/notes/new", {"title": "B", "content": "three", "category": "study"})
    page = client.get("/notes/dashboard").data
    assert stat(page, "total") == "2" and stat(page, "words") == "3"
    auth.logout()

    login_as(auth, "bob")
    page = client.get("/notes/dashboard").data
    assert stat(page, "total") == "0"
    assert b"Write your first note" in page


def test_update_weekly_goal(app, client, auth):
    login_as(auth)
    assert b"Weekly goal set to 10" in post(client, "/notes/goal", {"goal": "10"}).data
    for bad in ["0", "51", "abc", ""]:
        assert b"must be a number from 1 to 50" in post(client, "/notes/goal", {"goal": bad}).data
    with app.app_context():
        goal = get_db().execute("SELECT weekly_goal FROM users").fetchone()[0]
    assert goal == 10


# ---------- Categories ----------

def test_category_is_saved_and_filtered(client, auth):
    login_as(auth)
    post(client, "/notes/new", {"title": "Exam", "content": "x", "category": "study"})
    post(client, "/notes/new", {"title": "Meeting", "content": "y", "category": "work"})
    page = client.get("/notes/?category=study").data
    assert b"Exam" in page and b"Meeting" not in page
    assert b"Study notes" in page
    # unknown category -> show everything
    page = client.get("/notes/?category=hacker").data
    assert b"Exam" in page and b"Meeting" in page


def test_invalid_category_is_rejected(client, auth):
    login_as(auth)
    response = post(client, "/notes/new", {"title": "T", "content": "C", "category": "secret"})
    assert b"Please choose a valid category" in response.data
    assert b"No notes yet" in client.get("/notes/").data


def test_pinned_filter(client, auth):
    login_as(auth)
    post(client, "/notes/new", {"title": "Keep", "content": "x"})
    post(client, "/notes/new", {"title": "Other", "content": "y"})
    post(client, "/notes/1/pin")
    page = client.get("/notes/?pinned=1").data
    assert b"Keep" in page and b"Other" not in page


def test_sidebar_counts(client, auth):
    login_as(auth)
    post(client, "/notes/new", {"title": "a", "content": "x", "category": "ideas"})
    page = client.get("/notes/").data.decode()
    ideas_link = re.search(r'category=ideas".*?<span class="count">(\d+)</span>', page, re.S)
    assert ideas_link.group(1) == "1"
