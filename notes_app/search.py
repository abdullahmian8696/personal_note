"""Ranked search with "related terms" (simple semantic search, works offline).

1. The query is split into words; "#tag" words filter by tag.
2. Each word is expanded with RELATED terms ("backend" -> api, server, database...).
3. Candidate notes are found with SQL (LIKE, so partial words match: "prog" finds
   "programming"), then each is SCORED in Python:
       title match 10, tag match 8, text matches up to 10, related word = half,
       +5 if every query word matched, small bonus for recent and pinned notes.
4. Results are sorted by score, and matches are highlighted with <mark>.
"""
import difflib
import re
from datetime import datetime

from markupsafe import Markup, escape

from .common import ACTIVE
from .db import get_db
from .deadlines import utc_now
from .markdown_render import to_plain

RELATED_GROUPS = [
    {"backend", "server", "api", "apis", "database", "sql", "node", "express", "flask",
     "django", "rest", "endpoint"},
    {"frontend", "react", "html", "css", "javascript", "ui", "component", "vite", "bootstrap"},
    {"database", "sql", "sqlite", "mysql", "postgres", "mongodb", "query", "table"},
    {"exam", "test", "quiz", "midterm", "final", "revision", "study"},
    {"meeting", "call", "standup", "sync", "discussion"},
    {"bug", "error", "issue", "fix", "debug", "crash"},
    {"money", "budget", "bill", "payment", "invoice", "rent", "pay"},
    {"ai", "machine", "learning", "model", "neural", "ml"},
    {"security", "password", "hash", "encryption", "csrf", "xss", "login"},
    {"travel", "trip", "flight", "hotel", "holiday"},
]


def related_terms(word: str) -> set[str]:
    out: set[str] = set()
    for group in RELATED_GROUPS:
        if word in group:
            out |= group
    out.discard(word)
    return out


def parse_query(q: str) -> tuple[list[str], list[str]]:
    """'#python flask api' -> (words=['flask', 'api'], tags=['python'])."""
    words, tags = [], []
    for token in re.findall(r"#?[\w-]+", (q or "").lower()):
        if token.startswith("#") and len(token) > 1:
            tags.append(token[1:])
        elif len(token) >= 2:
            words.append(token)
    return words[:8], tags[:5]


def search_notes(user_id: int, q: str, extra_sql: str = "", extra_params: list | None = None,
                 limit: int = 200) -> list[dict]:
    """Returns [{'note': row, 'score': float, 'terms': [...], 'related': [...]}], best first."""
    words, tags = parse_query(q)
    related = {w: related_terms(w) for w in words}
    all_terms = set(words) | {r for rs in related.values() for r in rs}
    if not all_terms and not tags:
        return []
    sql = f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}{extra_sql}"
    params: list = [user_id, *(extra_params or [])]
    for tag in tags:
        sql += (" AND id IN (SELECT note_tags.note_id FROM note_tags JOIN tags"
                " ON tags.id = note_tags.tag_id WHERE tags.name = ?)")
        params.append(tag)
    if all_terms:
        conditions = []
        for term in sorted(all_terms):
            conditions.append("title LIKE ? OR (locked = 0 AND content LIKE ?) OR id IN ("
                              "SELECT note_tags.note_id FROM note_tags JOIN tags ON tags.id ="
                              " note_tags.tag_id WHERE tags.name LIKE ?)")
            params += [f"%{term}%", f"%{term}%", f"%{term}%"]
        sql += " AND (" + " OR ".join(conditions) + ")"
    rows = get_db().execute(sql, params).fetchall()

    from .tags import tags_for_notes
    note_tags = tags_for_notes([r["id"] for r in rows])
    now = utc_now()
    results = []
    for note in rows:
        title = note["title"].lower()
        text = "" if note["locked"] else to_plain(note["content"]).lower()
        names = note_tags.get(note["id"], [])
        score, hit_words, hit_related = 0.0, [], []
        for word in words:
            s = _score(word, title, text, names)
            if s:
                hit_words.append(word)
            else:
                best = max(((_score(r, title, text, names), r) for r in related[word]),
                           default=(0, ""))
                if best[0]:
                    s = best[0] / 2
                    hit_related.append(best[1])
            score += s
        if words and len(hit_words) == len(words):
            score += 5
        if not words:
            score = 1
        if score <= 0:
            continue
        age_days = (now - datetime.strptime(note["updated_at"][:19], "%Y-%m-%d %H:%M:%S")).days
        score += max(0, 2 - age_days / 7) + (1 if note["pinned"] else 0)
        results.append({"note": note, "score": round(score, 2), "terms": hit_words,
                        "related": hit_related, "tags": names})
    results.sort(key=lambda r: r["note"]["updated_at"], reverse=True)    # newest first...
    results.sort(key=lambda r: -r["score"])                              # ...then by score
    return results[:limit]


def _score(term: str, title: str, text: str, tags: list[str]) -> float:
    s = 0.0
    if re.search(rf"\b{re.escape(term)}\b", title):
        s += 10
    elif term in title:
        s += 6
    if any(term == t or t.startswith(term) for t in tags):
        s += 8
    count = text.count(term)
    if count:
        s += min(count, 5) * 2
    return s


def highlight(text: str, terms: list[str]) -> Markup:
    """HTML-escape the text, then wrap the matching words in <mark> (safe against XSS)."""
    safe = str(escape(text))
    for term in sorted(set(terms), key=len, reverse=True):
        if len(term) >= 2:
            safe = re.sub(rf"({re.escape(str(escape(term)))})", r"<mark>\1</mark>", safe,
                          flags=re.I)
    return Markup(safe)


def snippet(note, terms: list[str], size: int = 180) -> Markup:
    if note["locked"]:
        return Markup("🔒 Locked note")
    text = to_plain(note["content"])
    low = text.lower()
    pos = min((low.find(t) for t in terms if low.find(t) >= 0), default=0)
    start = max(0, pos - size // 3)
    part = ("…" if start else "") + text[start:start + size] + ("…" if len(text) > start + size else "")
    return highlight(part, terms)


def did_you_mean(user_id: int, q: str) -> str | None:
    """When nothing matched: the closest word from the user's titles and tags."""
    words, _ = parse_query(q)
    if not words:
        return None
    db = get_db()
    vocab: set[str] = set()
    for row in db.execute(f"SELECT title FROM notes WHERE user_id = ? AND {ACTIVE}", (user_id,)):
        vocab |= set(re.findall(r"[\w-]{3,}", row["title"].lower()))
    vocab |= {r["name"] for r in db.execute("SELECT name FROM tags WHERE user_id = ?", (user_id,))}
    fixed, changed = [], False
    for word in words:
        match = difflib.get_close_matches(word, vocab, n=1, cutoff=0.75)
        if match and match[0] != word:
            fixed.append(match[0])
            changed = True
        else:
            fixed.append(word)
    return " ".join(fixed) if changed else None
