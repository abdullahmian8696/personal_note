"""Smart suggestions, note-to-task extraction, task CRUD and the AI assistant."""
from notes_app import assistant, smart, writing
from tests.conftest import db_rows, make_note, post

SHORT = "Flask is small. It is fast."


def login(auth, name="alice"):
    auth.register(name)
    auth.login(name)


# ---------- suggestions (pure functions) ----------

def test_suggest_category_tags_title_priority():
    s = smart.suggest("", "Urgent: revise SQL joins and indexes for the database exam tomorrow. "
                          "The exam covers joins, indexes and normal forms.", ["database"])
    assert s["category"] == "study"
    assert "database" in s["tags"]            # existing tag is reused
    assert s["priority"] == 3
    assert s["title"]


def test_extract_tasks_from_the_spec_example():
    text = ("Tomorrow I need to complete Python assignment, prepare presentation, "
            "and submit the project report.")
    tasks = [t["text"] for t in smart.extract_tasks(text)]
    assert tasks == ["Complete Python assignment", "Prepare presentation", "Submit the project report"]


def test_extract_tasks_cleans_markdown_and_labels():
    note = "- [ ] **Write** the README\nUrgent: email the professor!\nNice weather today."
    tasks = smart.extract_tasks(note)
    assert [t["text"] for t in tasks] == ["Write the README", "Email the professor"]
    assert tasks[1]["priority"] == 3


def test_suggest_endpoint_needs_some_text(client, auth):
    login(auth)
    assert post(client, "/notes/suggest", {"title": "", "content": "hi"}).status_code == 400
    data = post(client, "/notes/suggest", {"title": "", "content": "Meeting with the client about the "
                                           "project deadline and the budget"}).get_json()
    assert data["ok"] and data["category"] == "work" and data["category_label"] == "Work"


# ---------- tasks ----------

def test_extract_and_create_tasks(app, client, auth):
    login(auth)
    nid = make_note(client, "Plan", "Prepare the slides.\nBuy milk.")
    found = post(client, f"/notes/{nid}/tasks/extract").get_json()["tasks"]
    assert [t["text"] for t in found] == ["Prepare the slides", "Buy milk"]
    post(client, f"/notes/{nid}/tasks", [
        ("text", "Prepare the slides"), ("priority", "2"), ("due_at", ""),
        ("text", "Buy milk"), ("priority", "0"), ("due_at", "2030-01-02T09:00"),
        ("tz_offset", "-180")])
    rows = db_rows(app, "SELECT text, priority, due_at FROM task_items"
                        " WHERE note_id = ? ORDER BY position", (nid,))
    assert rows == [("Prepare the slides", 2, None), ("Buy milk", 0, "2030-01-02 06:00:00")]
    board = client.get("/tasks").get_data(as_text=True)
    assert "Prepare the slides" in board and "Plan" in board


def test_toggle_edit_delete_task(app, client, auth):
    login(auth)
    nid = make_note(client)
    post(client, f"/notes/{nid}/tasks", [("text", "Read chapter 3"), ("priority", "0"), ("due_at", "")])
    (tid,) = db_rows(app, "SELECT id FROM task_items")[0]
    post(client, f"/tasks/{tid}/toggle")
    assert db_rows(app, "SELECT done_at IS NOT NULL FROM task_items") == [(1,)]
    assert "Read chapter 3" in client.get("/tasks?show=done").get_data(as_text=True)
    post(client, f"/tasks/{tid}/edit", {"text": "Read chapter 4", "priority": "1", "due_at": ""})
    assert db_rows(app, "SELECT text, priority FROM task_items") == [("Read chapter 4", 1)]
    post(client, f"/tasks/{tid}/delete")
    assert db_rows(app, "SELECT COUNT(*) FROM task_items") == [(0,)]


def test_empty_task_is_rejected(app, client, auth):
    login(auth)
    nid = make_note(client)
    response = post(client, f"/notes/{nid}/tasks", [("text", "   "), ("priority", "0"), ("due_at", "")])
    assert "Choose at least one task" in response.get_data(as_text=True) \
        or "cannot be empty" in response.get_data(as_text=True)
    assert db_rows(app, "SELECT COUNT(*) FROM task_items") == [(0,)]


def test_tasks_are_private(app, client, auth):
    login(auth)
    nid = make_note(client)
    post(client, f"/notes/{nid}/tasks", [("text", "Mine"), ("priority", "0"), ("due_at", "")])
    (tid,) = db_rows(app, "SELECT id FROM task_items")[0]
    auth.logout()
    login(auth, "bob")
    assert post(client, f"/notes/{nid}/tasks/extract").status_code == 404
    assert post(client, f"/notes/{nid}/tasks", [("text", "x")], follow_redirects=False).status_code == 404
    for action in ("toggle", "edit", "delete"):
        response = post(client, f"/tasks/{tid}/{action}", {"text": "hacked"}, follow_redirects=False)
        assert response.status_code == 404
    assert "Mine" not in client.get("/tasks").get_data(as_text=True)
    assert db_rows(app, "SELECT text, done_at FROM task_items") == [("Mine", None)]


# ---------- AI assistant ----------

def test_builtin_writing_actions_produce_text():
    text = "flask is a micro web framework. it uses jinja for templates. i think its quite simple to learn."
    for action in writing.ACTIONS:
        assert writing.run(action, text, "Flask").strip(), action
    assert writing.run("grammar", "i has  a idea", "").startswith("I ")


def test_assistant_built_in_mode(client, auth):
    login(auth)
    data = post(client, "/assistant", {"action": "summarize", "text": SHORT}).get_json()
    assert data["ok"] and data["mode"] == "built-in" and data["result"]


def test_assistant_validation(client, auth):
    login(auth)
    assert post(client, "/assistant", {"action": "hack", "text": "x"}).status_code == 400
    assert post(client, "/assistant", {"action": "summarize", "text": "  "}).status_code == 400
    assert post(client, "/assistant", {"action": "summarize", "text": "x" * 20001}).status_code == 400


def test_assistant_requires_login(client):
    assert post(client, "/assistant", {"action": "summarize", "text": "x"},
                follow_redirects=False).status_code in (302, 401)


def test_assistant_uses_claude_when_configured(app, client, auth, monkeypatch):
    app.config["ANTHROPIC_API_KEY"] = "test-key"
    monkeypatch.setattr(assistant, "ask_claude", lambda action, text, title: "AI answer")
    login(auth)
    data = post(client, "/assistant", {"action": "improve", "text": "hello"}).get_json()
    assert data == {"ok": True, "result": "AI answer", "mode": "claude", "label": "Improve writing"}


def test_assistant_falls_back_when_ai_fails(app, client, auth, monkeypatch):
    import urllib.error
    app.config["ANTHROPIC_API_KEY"] = "test-key"

    def broken(*args):
        raise urllib.error.URLError("offline")
    monkeypatch.setattr(assistant, "ask_claude", broken)
    login(auth)
    data = post(client, "/assistant", {"action": "summarize", "text": SHORT}).get_json()
    assert data["ok"] and data["mode"] == "built-in" and "not reachable" in data["note"]


def test_assistant_hourly_limit(app, client, auth, monkeypatch):
    app.config.update(ANTHROPIC_API_KEY="test-key", AI_HOURLY_LIMIT=2)
    calls = []
    monkeypatch.setattr(assistant, "ask_claude", lambda *a: calls.append(1) or "AI")
    login(auth)
    modes = [post(client, "/assistant", {"action": "summarize", "text": "One. Two."}).get_json()["mode"]
             for _ in range(3)]
    assert modes == ["claude", "claude", "built-in"] and len(calls) == 2
