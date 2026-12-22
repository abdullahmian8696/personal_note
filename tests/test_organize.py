"""Tags, favourites, archive, priority, Markdown, ranked search, pagination, versions."""
from tests.conftest import db_rows, make_note, post


def login(auth, name="alice"):
    auth.register(name)
    auth.login(name)


# ---------- tags, favourites, archive, priority ----------

def test_tags_are_saved_cleaned_and_filterable(app, client, auth):
    login(auth)
    nid = make_note(client, "Flask", "routes", tags="#Python, flask  python")
    names = db_rows(app, "SELECT tags.name FROM tags JOIN note_tags ON tags.id = note_tags.tag_id"
                         " WHERE note_id = ?", (nid,))
    assert sorted(n.lower() for (n,) in names) == ["flask", "python"]     # "#", spaces, duplicates
    make_note(client, "Other", "x", tags="exam")
    page = client.get("/notes/?tag=flask").get_data(as_text=True)
    assert "Flask" in page and "Other" not in page


def test_invalid_tags_are_rejected(client, auth):
    login(auth)
    for bad in ["x" * 40, "ok, no!way"]:
        response = post(client, "/notes/new", {"title": "T", "content": "c", "tags": bad})
        assert "tag" in response.get_data(as_text=True).lower()
        assert response.request.path == "/notes/new"                    # not saved


def test_favourite_archive_and_priority(app, client, auth):
    login(auth)
    nid = make_note(client, "Important", "body", priority="3")
    make_note(client, "Normal", "body")
    post(client, f"/notes/{nid}/favorite")
    assert db_rows(app, "SELECT favorite, priority FROM notes WHERE id = ?", (nid,)) == [(1, 3)]
    assert "Normal" not in client.get("/notes/?favorites=1").get_data(as_text=True)

    post(client, f"/notes/{nid}/archive")
    assert "Important" not in client.get("/notes/").get_data(as_text=True)          # hidden
    assert "Important" in client.get("/notes/?archived=1").get_data(as_text=True)   # but kept
    post(client, f"/notes/{nid}/archive")                                             # un-archive
    assert "Important" in client.get("/notes/").get_data(as_text=True)

    page = client.get("/notes/?sort=priority").get_data(as_text=True)
    assert page.index("Important") < page.index("Normal")


def test_toggles_only_work_on_own_notes(client, auth):
    login(auth)
    nid = make_note(client)
    auth.logout()
    login(auth, "bob")
    for action in ("favorite", "archive"):
        assert post(client, f"/notes/{nid}/{action}", follow_redirects=False).status_code == 404


# ---------- Markdown ----------

def test_markdown_is_rendered_and_sanitised(client, auth):
    login(auth)
    nid = make_note(client, "MD", "# Title\n**bold** [ok](https://x.org) [bad](javascript:alert(1))\n"
                                  "<script>alert('x')</script><img src=x onerror=alert(1)>\n\n- [ ] todo")
    page = client.get(f"/notes/{nid}").get_data(as_text=True)
    assert "<strong>bold</strong>" in page and "<h1>Title</h1>" in page
    assert 'href="https://x.org"' in page
    assert "javascript:alert" not in page and "<script>alert" not in page and "onerror" not in page
    assert "☐ todo" in page


def test_preview_endpoint(client, auth):
    login(auth)
    response = post(client, "/notes/preview", {"content": "*hi*"})
    assert response.get_json()["html"].strip() == "<p><em>hi</em></p>"


# ---------- search ----------

def test_ranked_search_with_related_terms_and_highlight(client, auth):
    login(auth)
    make_note(client, "Shopping", "buy an api book maybe")
    make_note(client, "API design", "REST endpoints and the database layer")
    page = client.get("/notes/?q=api").get_data(as_text=True)
    assert page.index("API design") < page.index("Shopping")        # title match ranks higher
    assert "<mark>" in page
    related = client.get("/notes/?q=backend").get_data(as_text=True)
    assert "API design" in related                                   # found through related terms


def test_search_suggests_a_spelling(client, auth):
    login(auth)
    make_note(client, "Python decorators", "functions that wrap functions")
    page = client.get("/notes/?q=pyhton").get_data(as_text=True)
    assert "Did you mean" in page and "python" in page.lower()


def test_search_by_tag_token(client, auth):
    login(auth)
    make_note(client, "A", "x", tags="exam")
    make_note(client, "B", "x")
    page = client.get("/notes/?q=%23exam").get_data(as_text=True)
    assert ">A<" in page.replace("\n", "").replace(" ", "") or "A</h2>" in page
    assert "B</h2>" not in page


def test_pagination(client, auth):
    login(auth)
    for i in range(30):
        make_note(client, f"Note {i:02d}", "x")
    first = client.get("/notes/?sort=title").get_data(as_text=True)
    second = client.get("/notes/?sort=title&page=2").get_data(as_text=True)
    assert "Note 00" in first and "Note 29" not in first
    assert "Note 29" in second and "Page 2 of 2" in second


# ---------- version history ----------

def test_versions_are_saved_compared_and_restored(app, client, auth):
    login(auth)
    nid = make_note(client, "Essay", "first draft")
    post(client, f"/notes/{nid}/edit", {"title": "Essay", "content": "second draft"})
    versions = db_rows(app, "SELECT id, content FROM note_versions WHERE note_id = ?", (nid,))
    assert versions and versions[-1][1] == "first draft"
    vid = versions[-1][0]
    compare = client.get(f"/notes/{nid}/history/{vid}").get_data(as_text=True)
    assert "first draft" in compare and "second draft" in compare
    post(client, f"/notes/{nid}/history/{vid}/restore")
    assert db_rows(app, "SELECT content FROM notes WHERE id = ?", (nid,)) == [("first draft",)]
    # the text that was replaced is kept too, so a restore can be undone
    assert ("second draft",) in db_rows(app, "SELECT content FROM note_versions WHERE note_id = ?", (nid,))


def test_unchanged_save_creates_no_version(app, client, auth):
    login(auth)
    nid = make_note(client, "Same", "text")
    post(client, f"/notes/{nid}/edit", {"title": "Same", "content": "text"})
    assert db_rows(app, "SELECT COUNT(*) FROM note_versions WHERE note_id = ?", (nid,)) == [(0,)]


def test_versions_are_private(client, auth):
    login(auth)
    nid = make_note(client, "Secret", "v1")
    post(client, f"/notes/{nid}/edit", {"title": "Secret", "content": "v2"})
    auth.logout()
    login(auth, "bob")
    assert client.get(f"/notes/{nid}/history").status_code == 404
    assert client.get(f"/notes/{nid}/history/1").status_code == 404
    assert post(client, f"/notes/{nid}/history/1/restore", follow_redirects=False).status_code == 404
