"""Tags: free-form labels such as #python or #exam (many-to-many with notes)."""
import re

from .db import get_db

MAX_TAGS = 10
TAG_RULE = re.compile(r"^[\w-]{1,24}$")


def parse_tags(raw: str | None) -> tuple[list[str], str | None]:
    """'Python, #flask exam' -> (['python', 'flask', 'exam'], None).

    Commas, spaces and '#' all separate tags. Returns (tags, error)."""
    names: list[str] = []
    for part in re.split(r"[,\s#]+", raw or ""):
        name = part.strip().lower()
        if not name:
            continue
        if not TAG_RULE.match(name):
            return [], f"Tag “{name[:30]}” is not valid: use up to 24 letters, numbers, - or _."
        if name not in names:
            names.append(name)
    if len(names) > MAX_TAGS:
        return [], f"A note can have at most {MAX_TAGS} tags."
    return names, None


def set_note_tags(note_id: int, user_id: int, names: list[str]) -> None:
    """Replace the note's tags with `names` and delete tags nobody uses any more."""
    db = get_db()
    db.execute("DELETE FROM note_tags WHERE note_id = ?", (note_id,))
    for name in names:
        db.execute("INSERT OR IGNORE INTO tags (user_id, name) VALUES (?, ?)", (user_id, name))
        tag_id = db.execute("SELECT id FROM tags WHERE user_id = ? AND name = ?",
                            (user_id, name)).fetchone()["id"]
        db.execute("INSERT OR IGNORE INTO note_tags (note_id, tag_id) VALUES (?, ?)",
                   (note_id, tag_id))
    db.execute("DELETE FROM tags WHERE user_id = ? AND id NOT IN (SELECT tag_id FROM note_tags)",
               (user_id,))


def tags_for_notes(note_ids: list[int]) -> dict[int, list[str]]:
    """{note_id: ['exam', 'python']} for many notes in ONE query."""
    if not note_ids:
        return {}
    marks = ",".join("?" * len(note_ids))
    rows = get_db().execute(
        f"SELECT note_tags.note_id, tags.name FROM note_tags JOIN tags ON tags.id = note_tags.tag_id"
        f" WHERE note_tags.note_id IN ({marks}) ORDER BY tags.name", note_ids,
    ).fetchall()
    result: dict[int, list[str]] = {}
    for row in rows:
        result.setdefault(row["note_id"], []).append(row["name"])
    return result


def popular_tags(user_id: int, limit: int = 8) -> list[tuple[str, int]]:
    """The user's most used tags on active notes: [('python', 4), ...]."""
    rows = get_db().execute(
        "SELECT tags.name, COUNT(*) AS n FROM tags"
        " JOIN note_tags ON note_tags.tag_id = tags.id JOIN notes ON notes.id = note_tags.note_id"
        " WHERE tags.user_id = ? AND notes.deleted_at IS NULL"
        " GROUP BY tags.id ORDER BY n DESC, tags.name LIMIT ?", (user_id, limit),
    ).fetchall()
    return [(row["name"], row["n"]) for row in rows]


def all_tag_names(user_id: int) -> list[str]:
    rows = get_db().execute("SELECT name FROM tags WHERE user_id = ? ORDER BY name", (user_id,))
    return [row["name"] for row in rows]
