"""Turn a note's Markdown into safe HTML.

1. The `markdown` package converts Markdown to HTML.
2. `nh3` removes everything that is not on our allow-list (scripts, onclick=...,
   javascript: links, iframes...). This is what protects us from XSS, because a
   note could contain "<script>" typed by its author.
"""
import html
import re

import markdown as md
import nh3
from flask import Flask
from markupsafe import Markup

EXTENSIONS = ["fenced_code", "tables", "sane_lists", "nl2br"]

ALLOWED_TAGS = {
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "strong", "b", "em", "i", "u",
    "del", "s", "mark", "ul", "ol", "li", "a", "code", "pre", "blockquote",
    "table", "thead", "tbody", "tr", "th", "td",
}
ALLOWED_ATTRIBUTES = {"a": {"href", "title"}, "th": {"align"}, "td": {"align"}}


def to_html(text: str) -> str:
    raw = md.markdown(text or "", extensions=EXTENSIONS)
    safe = nh3.clean(raw, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES,
                     url_schemes={"http", "https", "mailto"}, link_rel="noopener noreferrer")
    # "- [ ] task" / "- [x] done" -> check boxes (added after cleaning, so this is safe)
    safe = re.sub(r"<li>\[ \]\s*", '<li class="check-item">☐ ', safe)
    return re.sub(r"<li>\[[xX]\]\s*", '<li class="check-item done">☑ ', safe)


def to_plain(text: str) -> str:
    """Markdown -> plain text (for previews, search snippets and word counts)."""
    raw = md.markdown(text or "", extensions=EXTENSIONS)
    plain = html.unescape(nh3.clean(raw, tags=set()))
    plain = re.sub(r"\[[ xX]\]\s*", "", plain)              # checklist boxes
    return re.sub(r"\s+", " ", plain).strip()


def init_app(app: Flask) -> None:
    app.jinja_env.filters["markdown"] = lambda text: Markup(to_html(text))
    app.jinja_env.filters["plain"] = to_plain
