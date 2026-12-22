"""Encrypted locked notes, server-side reminders, import/export, migration."""
import io
import zipfile
from datetime import datetime, timedelta, timezone

from tests.conftest import db_rows, make_note, post

SECRET = "my bank PIN hint is zebracorn"


def login(auth, name="alice"):
    auth.register(name)
    auth.login(name)


def setup_vault(client, pin="2468"):
    return post(client, "/vault/setup", {"pin": pin, "confirm_pin": pin, "lock_minutes": "5"})


# ---------- locked notes ----------

def test_vault_pin_validation(client, auth):
    login(auth)
    assert "must be 4-32" in setup_vault(client, "12").get_data(as_text=True)
    text = post(client, "/vault/setup", {"pin": "1234", "confirm_pin": "9999"}).get_data(as_text=True)
    assert "do not match" in text


def test_locked_note_is_encrypted_in_the_database(app, client, auth):
    login(auth)
    nid = make_note(client, "Private", SECRET)
    post(client, f"/notes/{nid}/edit", {"title": "Private", "content": SECRET + " v2"})   # makes a version
    setup_vault(client)
    post(client, f"/notes/{nid}/lock")
    (stored,) = db_rows(app, "SELECT content FROM notes WHERE id = ?", (nid,))[0]
    assert "zebracorn" not in stored and stored.startswith("gAAAA")       # Fernet token, not plain text
    # unencrypted old versions are removed when a note is locked
    assert db_rows(app, "SELECT COUNT(*) FROM note_versions WHERE note_id = ?", (nid,)) == [(0,)]
    # while the vault is open, the owner can still read it
    assert "zebracorn" in client.get(f"/notes/{nid}").get_data(as_text=True)


def test_locked_note_needs_the_pin(app, client, auth):
    login(auth)
    nid = make_note(client, "Private", SECRET)
    setup_vault(client)
    post(client, f"/notes/{nid}/lock")
    post(client, "/vault/lock")
    page = client.get(f"/notes/{nid}")
    assert page.status_code == 403 and "zebracorn" not in page.get_data(as_text=True)
    assert client.get(f"/notes/{nid}/edit").status_code == 403
    single = client.get(f"/notes/{nid}/export/md")
    assert b"zebracorn" not in single.data
    archive = zipfile.ZipFile(io.BytesIO(client.get("/export?format=md").data))
    assert all(b"zebracorn" not in archive.read(name) for name in archive.namelist())
    # search must not find (or show) the encrypted text
    assert "zebracorn" not in client.get("/notes/?q=zebracorn").get_data(as_text=True).split("</form>")[-1]
    assert client.get("/notes/search.json?q=zebracorn").get_data(as_text=True).count("zebracorn") <= 1

    wrong = post(client, "/vault/unlock", {"pin": "0000", "next": f"/notes/{nid}"})
    assert "Incorrect vault PIN" in wrong.get_data(as_text=True)
    ok = post(client, "/vault/unlock", {"pin": "2468", "next": f"/notes/{nid}"})
    assert ok.status_code == 200 and "zebracorn" in ok.get_data(as_text=True)


def test_vault_relocks_after_inactivity(client, auth):
    login(auth)
    nid = make_note(client, "Private", SECRET)
    setup_vault(client)
    post(client, f"/notes/{nid}/lock")
    with client.session_transaction() as sess:
        sess["vault"]["seen"] -= 6 * 60                  # 6 minutes ago; the limit is 5
    assert client.get(f"/notes/{nid}").status_code == 403


def test_too_many_wrong_pins_are_blocked(client, auth):
    login(auth)
    setup_vault(client)
    post(client, "/vault/lock")
    for _ in range(5):
        post(client, "/vault/unlock", {"pin": "0000"})
    blocked = post(client, "/vault/unlock", {"pin": "2468"}).get_data(as_text=True)
    assert "Too many wrong PINs" in blocked


def test_changing_the_pin_reencrypts_and_unlock_removes_lock(app, client, auth):
    login(auth)
    nid = make_note(client, "Private", SECRET)
    setup_vault(client)
    post(client, f"/notes/{nid}/lock")
    before = db_rows(app, "SELECT content FROM notes WHERE id = ?", (nid,))
    post(client, "/vault/setup", {"current_pin": "2468", "pin": "13579", "confirm_pin": "13579"})
    assert db_rows(app, "SELECT content FROM notes WHERE id = ?", (nid,)) != before
    post(client, "/vault/lock")
    post(client, "/vault/unlock", {"pin": "13579"})
    post(client, f"/notes/{nid}/unlock")
    assert db_rows(app, "SELECT content, locked FROM notes WHERE id = ?", (nid,)) == [(SECRET, 0)]


def test_other_users_cannot_lock_or_unlock(client, auth):
    login(auth)
    nid = make_note(client)
    auth.logout()
    login(auth, "bob")
    setup_vault(client)
    assert post(client, f"/notes/{nid}/lock", follow_redirects=False).status_code == 404
    assert post(client, f"/notes/{nid}/unlock", follow_redirects=False).status_code == 404


# ---------- reminders ----------

def test_reminder_create_due_snooze_dismiss(app, client, auth):
    login(auth)
    nid = make_note(client, "Call mum")
    soon = (datetime.now(timezone.utc) + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M")
    post(client, f"/notes/{nid}/reminders", {"remind_at": soon, "repeat": "none", "tz_offset": "0"})
    assert client.get("/reminders/due.json").get_json()["count"] == 0        # not due yet
    assert "Call mum" in client.get("/reminders").get_data(as_text=True)      # but upcoming

    with app.app_context():
        from notes_app.db import get_db
        get_db().execute("UPDATE reminders SET remind_at = datetime('now', '-1 minute')")
        get_db().commit()
    data = client.get("/reminders/due.json").get_json()
    assert data["count"] == 1 and data["reminders"][0]["title"] == "Call mum"
    rid = data["reminders"][0]["id"]

    post(client, f"/reminders/{rid}/snooze", {"for": "10"})
    assert client.get("/reminders/due.json").get_json()["count"] == 0
    with app.app_context():
        get_db().execute("UPDATE reminders SET remind_at = datetime('now', '-1 minute')")
        get_db().commit()
    post(client, f"/reminders/{rid}/dismiss")
    assert client.get("/reminders/due.json").get_json()["count"] == 0
    assert db_rows(app, "SELECT dismissed_at IS NOT NULL FROM reminders") == [(1,)]


def test_repeating_reminder_moves_to_next_time(app, client, auth):
    login(auth)
    nid = make_note(client)
    post(client, f"/notes/{nid}/reminders",
         {"remind_at": "2030-01-31T09:00", "repeat": "monthly", "tz_offset": "0"})
    (rid,) = db_rows(app, "SELECT id FROM reminders")[0]
    post(client, f"/reminders/{rid}/dismiss")
    assert db_rows(app, "SELECT remind_at, dismissed_at FROM reminders") == [("2030-02-28 09:00:00", None)]


def test_reminder_validation_and_privacy(app, client, auth):
    login(auth)
    nid = make_note(client)
    past = post(client, f"/notes/{nid}/reminders", {"remind_at": "2020-01-01T09:00", "tz_offset": "0"})
    assert "must be in the future" in past.get_data(as_text=True)
    post(client, f"/notes/{nid}/reminders", {"remind_at": "2030-01-01T09:00", "repeat": "yearly"})
    assert db_rows(app, "SELECT COUNT(*) FROM reminders") == [(0,)]
    post(client, f"/notes/{nid}/reminders", {"remind_at": "2030-01-01T09:00", "repeat": "daily"})
    (rid,) = db_rows(app, "SELECT id FROM reminders")[0]
    auth.logout()
    login(auth, "bob")
    assert client.get("/reminders/due.json").get_json()["count"] == 0
    for action in ("snooze", "dismiss", "delete"):
        assert post(client, f"/reminders/{rid}/{action}", follow_redirects=False).status_code == 404


def test_due_reminders_cli(app, client, auth):
    login(auth)
    nid = make_note(client, "Pay rent")
    post(client, f"/notes/{nid}/reminders", {"remind_at": "2030-01-01T09:00", "repeat": "none"})
    with app.app_context():
        from notes_app.db import get_db
        get_db().execute("UPDATE reminders SET remind_at = datetime('now', '-1 minute')")
        get_db().commit()
    result = app.test_cli_runner().invoke(args=["due-reminders"])
    assert result.output.strip() == "alice: 1 due reminder(s)"         # no note text is printed


# ---------- export / import ----------

def test_export_single_note_formats(client, auth):
    login(auth)
    nid = make_note(client, "Exam: SQL / joins", "# Joins\n**inner** join", tags="sql")
    md = client.get(f"/notes/{nid}/export/md")
    assert md.mimetype == "text/markdown" and b"# Exam: SQL / joins" in md.data and b"#sql" in md.data
    disposition = md.headers["Content-Disposition"]
    assert "attachment" in disposition and "/" not in disposition.split("=")[1]    # safe file name
    txt = client.get(f"/notes/{nid}/export/txt").get_data(as_text=True)
    assert "inner join" in txt and "**" not in txt
    pdf = client.get(f"/notes/{nid}/export/pdf")
    assert pdf.mimetype == "application/pdf" and pdf.data.startswith(b"%PDF")
    assert client.get(f"/notes/{nid}/export/exe", follow_redirects=False).status_code in (302, 404)


def test_export_all_contains_only_own_notes(client, auth):
    login(auth, "bob")
    make_note(client, "Bob secret", "x")
    auth.logout()
    login(auth)
    make_note(client, "Mine", "hello")
    archive = zipfile.ZipFile(io.BytesIO(client.get("/export?format=md").data))
    content = " ".join(archive.read(n).decode() for n in archive.namelist())
    assert "Mine" in content and "Bob secret" not in content
    assert client.get("/export?format=pdf").data.startswith(b"%PDF")


def upload(client, files):
    return post(client, "/import", [("files", (io.BytesIO(body), name)) for name, body in files],
                content_type="multipart/form-data")


def test_import_markdown_and_text(app, client, auth):
    login(auth)
    text = upload(client, [("lecture.md", b"# Lecture 5\nRecursion and the call stack.\n"),
                           ("todo.txt", "Buy bread \u00e7".encode())]).get_data(as_text=True)
    assert "Imported 2 notes" in text
    rows = db_rows(app, "SELECT title, content FROM notes ORDER BY id")
    assert rows[0] == ("Lecture 5", "Recursion and the call stack.")
    assert rows[1][0] == "todo"
    assert "#imported" in client.get("/notes/?tag=imported").get_data(as_text=True)


def test_import_rejects_bad_files(app, client, auth):
    login(auth)
    cases = [("virus.exe", b"MZ"), ("big.md", b"a" * 210_000), ("bin.txt", b"abc\x00def"),
             ("latin.txt", "caf\u00e9".encode("latin-1")), ("empty.md", b"")]
    for name, body in cases:
        response = upload(client, [(name, body)])
        assert name in response.get_data(as_text=True)
    assert "Choose one or more" in post(client, "/import", {}).get_data(as_text=True)
    many = upload(client, [(f"n{i}.md", b"x") for i in range(21)]).get_data(as_text=True)
    assert "at most 20 files" in many
    assert db_rows(app, "SELECT COUNT(*) FROM notes") == [(0,)]


def test_too_large_request_is_refused(app, client, auth):
    app.config["MAX_CONTENT_LENGTH"] = 1000
    login(auth)
    response = upload(client, [("a.md", b"x" * 5000)])
    assert response.status_code == 413 and "too large" in response.get_data(as_text=True).lower()


# ---------- upgrade from the previous version ----------

def test_v5_database_gets_the_new_tables(tmp_path):
    import sqlite3

    from notes_app import create_app
    path = tmp_path / "v5.sqlite"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT,
                            weekly_goal INTEGER DEFAULT 5, failed_logins INTEGER DEFAULT 0,
                            locked_until TEXT);
        CREATE TABLE notes (id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT, content TEXT,
                            category TEXT DEFAULT 'personal', pinned INTEGER DEFAULT 0, deleted_at TEXT,
                            due_at TEXT, completed_at TEXT,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO users (id, username, password_hash) VALUES (1, 'old', 'x');
        INSERT INTO notes (user_id, title, content) VALUES (1, 'kept', 'yes');
    """)
    con.close()
    create_app({"TESTING": True, "DATABASE": str(path)})
    con = sqlite3.connect(path)
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    note = con.execute("SELECT title, favorite, priority, locked, archived_at FROM notes").fetchone()
    con.close()
    assert {"tags", "note_tags", "note_versions", "task_items", "reminders"} <= tables
    assert note == ("kept", 0, 0, 0, None)
