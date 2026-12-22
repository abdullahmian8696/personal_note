"""AI note assistant.

Two engines:
- "built-in": writing.py, plain Python, always available, free and offline.
- "claude":   Anthropic's Claude API, used only when ANTHROPIC_API_KEY is set
              (better quality). If the API fails, we fall back to built-in.

The assistant never changes a note by itself: it returns a suggestion that the
user previews and then applies, copies or discards in the editor.
"""
import json
import urllib.error
import urllib.request

from flask import Blueprint, current_app, g, jsonify, request

from . import writing
from .auth import login_required
from .db import get_db

bp = Blueprint("assistant", __name__, url_prefix="/assistant")

LABELS = {
    "summarize": "Summarise", "key_points": "Key points", "grammar": "Fix grammar",
    "improve": "Improve writing", "expand": "Expand", "bullets": "Bullet points",
    "questions": "Study questions", "explain": "Explain concepts", "titles": "Suggest titles",
    "structure": "Structure note",
}
PROMPTS = {
    "summarize": "Summarise this note in 2-4 sentences.",
    "key_points": "List the most important points of this note as a Markdown bullet list.",
    "grammar": "Correct grammar, spelling and punctuation. Keep the meaning, wording, "
               "language and Markdown formatting. Return only the corrected text.",
    "improve": "Rewrite this note to be clearer and more concise. Keep the meaning and "
               "the Markdown formatting. Return only the rewritten text.",
    "expand": "Expand this note with more detail, explanations and an example. Use Markdown.",
    "bullets": "Convert this text into a clear Markdown bullet list.",
    "questions": "Write 5 study questions (numbered list) that test understanding of this note.",
    "explain": "Explain the difficult concepts in this note simply, as a short Markdown list "
               "with one bold term per item.",
    "titles": "Suggest 4 short, descriptive titles for this note as a Markdown bullet list.",
    "structure": "Reorganise this note into a well-structured Markdown document with a title, "
                 "headings, a short summary and bullet points. Keep all the information.",
}
MAX_TEXT = 20_000


def ai_enabled() -> bool:
    return bool(current_app.config.get("ANTHROPIC_API_KEY"))


def ask_claude(action: str, text: str, title: str) -> str:
    """Call the Claude Messages API with only the standard library (no extra package)."""
    body = {
        "model": current_app.config["AI_MODEL"],
        "max_tokens": 1500,
        "system": "You are a writing assistant inside a personal notes app. "
                  "Follow the instruction exactly and reply with the result only, in Markdown, "
                  "in the same language as the note. No introduction, no closing remarks.",
        "messages": [{"role": "user",
                      "content": f"{PROMPTS[action]}\n\nTitle: {title}\n\nNote:\n{text}"}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(), method="POST",
        headers={"x-api-key": current_app.config["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as response:
        data = json.loads(response.read())
    return "".join(part.get("text", "") for part in data.get("content", [])).strip()


def over_limit(user_id: int) -> bool:
    """At most AI_HOURLY_LIMIT AI-service requests per user per hour (protects your API bill)."""
    db = get_db()
    used = db.execute("SELECT COUNT(*) FROM ai_requests WHERE user_id = ?"
                      " AND created_at > datetime('now', '-1 hour')", (user_id,)).fetchone()[0]
    return used >= current_app.config["AI_HOURLY_LIMIT"]


@bp.route("", methods=("POST",))
@login_required
def run():
    action = request.form.get("action", "")
    text = request.form.get("text", "").strip()
    title = request.form.get("title", "").strip()[:200]
    if action not in LABELS:
        return jsonify(ok=False, error="Unknown assistant action."), 400
    if not text:
        return jsonify(ok=False, error="Write something first, then ask the assistant."), 400
    if len(text) > MAX_TEXT:
        return jsonify(ok=False, error=f"Text is too long (max {MAX_TEXT:,} characters)."), 400

    note = ""
    if ai_enabled() and not over_limit(g.user["id"]):
        try:
            db = get_db()
            db.execute("INSERT INTO ai_requests (user_id) VALUES (?)", (g.user["id"],))
            db.commit()
            result = ask_claude(action, text, title)
            if result:
                return jsonify(ok=True, result=result, mode="claude", label=LABELS[action])
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            note = "The AI service was not reachable, so the built-in assistant was used."
    elif ai_enabled():
        note = "Hourly AI limit reached, so the built-in assistant was used."
    result = writing.run(action, text, title)
    if not result.strip():
        return jsonify(ok=False, error="Not enough text for this action yet."), 400
    return jsonify(ok=True, result=result, mode="built-in", label=LABELS[action], note=note)
