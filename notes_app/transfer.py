"""Import and export.

Export: one note or all notes as Markdown (.md), plain text (.txt) or PDF.
        Several notes are packed in a .zip (Markdown/TXT) or one PDF.
Import: .md / .txt files. Every upload is checked: extension, size, UTF-8 text,
        no binary data. Files are read in memory and never saved to disk, so a
        malicious file cannot be stored or run on the server.
Locked notes are only exported in readable form while the vault is open.
"""
import io
import os
import re
import zipfile
from datetime import datetime, timezone

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    request,
    send_file,
    url_for,
)
from fpdf import FPDF
from fpdf.fonts import FontFace

from .auth import login_required
from .categories import CATEGORIES, DEFAULT_CATEGORY
from .common import ACTIVE, PRIORITIES, get_own_note
from .db import get_db
from .markdown_render import to_html, to_plain
from .smart import suggest_category
from .tags import set_note_tags, tags_for_notes
from .vault import readable_content

bp = Blueprint("transfer", __name__)

FORMATS = {"md": "text/markdown", "txt": "text/plain", "pdf": "application/pdf"}
IMPORT_EXTENSIONS = {".md", ".markdown", ".txt"}
MAX_IMPORT_FILES = 20
MAX_IMPORT_BYTES = 200_000           # per file
LOCKED_TEXT = "[This note is locked. Unlock your locked notes in Notely to export it.]"
FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")


def slug(title: str) -> str:
    """'My first note!' -> 'My-first-note' (safe file name on every system)."""
    return re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:40] or "note"


def note_text(note) -> str:
    text = readable_content(note)
    return LOCKED_TEXT if text is None else text


def as_markdown(note, tags: list[str]) -> str:
    meta = [f"Category: {CATEGORIES.get(note['category'], note['category'])}"]
    if tags:
        meta.append("Tags: " + " ".join(f"#{t}" for t in tags))
    if note["priority"]:
        meta.append(f"Priority: {PRIORITIES[note['priority']]}")
    if note["due_at"]:
        meta.append(f"Due: {note['due_at']} UTC" + (" (done)" if note["completed_at"] else ""))
    meta.append(f"Created: {note['created_at']} UTC · Updated: {note['updated_at']} UTC")
    return f"# {note['title']}\n\n> " + "  \n> ".join(meta) + f"\n\n{note_text(note)}\n"


def as_text(note, tags: list[str]) -> str:
    lines = [note["title"], "=" * len(note["title"]),
             f"Category: {CATEGORIES.get(note['category'], note['category'])}",
             f"Pinned:   {'yes' if note['pinned'] else 'no'}"]
    if tags:
        lines.append(f"Tags:     {', '.join(tags)}")
    lines.append(f"Due:      {note['due_at'] + ' UTC' if note['due_at'] else '-'}"
                 f"{' (done)' if note['completed_at'] else ''}")
    lines += [f"Created:  {note['created_at']} UTC", f"Updated:  {note['updated_at']} UTC", ""]
    text = note_text(note)
    lines.append(text if note["locked"] and text == LOCKED_TEXT else to_plain_keep_lines(text))
    return "\n".join(lines) + "\n"


def to_plain_keep_lines(text: str) -> str:
    return "\n".join(to_plain(line) if line.strip() else "" for line in text.splitlines())


class NotesPDF(FPDF):
    def __init__(self):
        super().__init__()
        self.add_font("DejaVu", "", os.path.join(FONT_DIR, "DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf"))
        self.add_font("DejaVu", "I", os.path.join(FONT_DIR, "DejaVuSans-Oblique.ttf"))
        self.add_font("DejaVu", "BI", os.path.join(FONT_DIR, "DejaVuSans-BoldOblique.ttf"))
        self.add_font("DejaVuMono", "", os.path.join(FONT_DIR, "DejaVuSansMono.ttf"))
        self.set_auto_page_break(True, margin=18)
        self.set_title("Notely export")

    def footer(self):
        self.set_y(-12)
        self.set_font("DejaVu", "", 8)
        self.set_text_color(140)
        self.cell(0, 8, f"Notely · page {self.page_no()}", align="C")


GREEN, GREY = (31, 77, 58), (95, 108, 101)
CODE_STYLES = {                 # how Markdown elements look in the PDF (fpdf2 tag styles)
    "code": FontFace(family="DejaVuMono"), "pre": FontFace(family="DejaVuMono"),
    "h1": FontFace(color=GREEN, size_pt=17, emphasis="BOLD"),
    "h2": FontFace(color=GREEN, size_pt=14, emphasis="BOLD"),
    "h3": FontFace(color=GREEN, size_pt=12, emphasis="BOLD"),
    "blockquote": FontFace(color=GREY, emphasis="ITALICS"),
}


def build_pdf(notes, tags: dict[int, list[str]]) -> bytes:
    pdf = NotesPDF()
    for note in notes:
        pdf.add_page()
        pdf.set_font("DejaVu", "B", 18)
        pdf.set_text_color(15, 30, 25)
        pdf.multi_cell(0, 9, note["title"], new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("DejaVu", "", 9)
        pdf.set_text_color(110)
        meta = CATEGORIES.get(note["category"], note["category"])
        if tags.get(note["id"]):
            meta += " · " + " ".join(f"#{t}" for t in tags[note["id"]])
        meta += f" · updated {note['updated_at'][:16]} UTC"
        pdf.multi_cell(0, 6, meta, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
        pdf.set_text_color(20)
        pdf.set_font("DejaVu", "", 11)
        html = to_html(note_text(note))
        try:
            pdf.write_html(html, font_family="DejaVu", tag_styles=CODE_STYLES,
                           li_prefix_color=GREEN)
        except Exception:                          # unusual HTML: fall back to plain text
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 6, to_plain_keep_lines(note_text(note)), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def send(data: bytes | str, filename: str, mimetype: str):
    payload = data.encode("utf-8") if isinstance(data, str) else data
    return send_file(io.BytesIO(payload), mimetype=mimetype, as_attachment=True,
                     download_name=filename)


@bp.route("/notes/<int:note_id>/export/<fmt>")
@login_required
def export_one(note_id: int, fmt: str):
    note = get_own_note(note_id)
    if fmt not in FORMATS:
        flash("Unknown export format.", "error")
        return redirect(url_for("notes.view", note_id=note_id))
    tags = tags_for_notes([note_id])
    name = f"{slug(note['title'])}.{fmt}"
    if fmt == "pdf":
        return send(build_pdf([note], tags), name, FORMATS[fmt])
    body = as_markdown(note, tags.get(note_id, [])) if fmt == "md" else as_text(note, tags.get(note_id, []))
    return send(body, name, FORMATS[fmt] + "; charset=utf-8")


@bp.route("/export")
@login_required
def export_all():
    """All active notes: .zip of .md or .txt files, or a single PDF."""
    return export_everything(request.args.get("format", "md"))


def export_everything(fmt: str):
    """Build the download for every active note of the current user."""
    if fmt not in FORMATS:
        fmt = "md"
    notes = get_db().execute(f"SELECT * FROM notes WHERE user_id = ? AND {ACTIVE}"
                             " ORDER BY created_at, id", (g.user["id"],)).fetchall()
    tags = tags_for_notes([n["id"] for n in notes])
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    base = f"notely-{g.user['username']}-{today}"
    if fmt == "pdf":
        if not notes:
            flash("You have no notes to export yet.", "info")
            return redirect(url_for("account.settings"))
        return send(build_pdf(notes, tags), f"{base}.pdf", FORMATS["pdf"])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for number, note in enumerate(notes, start=1):
            body = as_markdown(note, tags.get(note["id"], [])) if fmt == "md" \
                else as_text(note, tags.get(note["id"], []))
            zf.writestr(f"{number:03d}-{slug(note['title'])}.{fmt}", body)
    return send(buffer.getvalue(), f"{base}-{fmt}.zip", "application/zip")


def read_upload(upload) -> tuple[str | None, str | None]:
    """Validate one uploaded file. Returns (text, error)."""
    name = upload.filename or "file"
    ext = os.path.splitext(name)[1].lower()
    if ext not in IMPORT_EXTENSIONS:
        return None, f"{name}: only .md and .txt files can be imported."
    data = upload.read(MAX_IMPORT_BYTES + 1)
    if len(data) > MAX_IMPORT_BYTES:
        return None, f"{name}: file is larger than {MAX_IMPORT_BYTES // 1000} KB."
    if b"\x00" in data:
        return None, f"{name}: this looks like a binary file, not text."
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, f"{name}: the file is not UTF-8 text."
    if not text.strip():
        return None, f"{name}: the file is empty."
    return text, None


def title_and_body(text: str, filename: str) -> tuple[str, str]:
    """Use the first '# Heading' as the title (removed from the body), else the file name."""
    lines = text.strip().splitlines()
    if lines and re.match(r"^#\s+\S", lines[0]):
        return lines[0].lstrip("#").strip()[:120], "\n".join(lines[1:]).strip() or lines[0]
    stem = os.path.splitext(os.path.basename(filename or ""))[0]
    title = re.sub(r"[_-]+", " ", stem).strip() or "Imported note"
    return title[:120], text.strip()


@bp.route("/import", methods=("POST",))
@login_required
def import_notes():
    from .notes import MAX_CONTENT
    files = [f for f in request.files.getlist("files") if f and f.filename]
    if not files:
        flash("Choose one or more .md or .txt files to import.", "error")
        return redirect(url_for("account.settings") + "#import")
    if len(files) > MAX_IMPORT_FILES:
        flash(f"You can import at most {MAX_IMPORT_FILES} files at once.", "error")
        return redirect(url_for("account.settings") + "#import")
    db = get_db()
    imported, errors = 0, []
    for upload in files:
        text, error = read_upload(upload)
        if error:
            errors.append(error)
            continue
        title, body = title_and_body(text, upload.filename)
        if len(body) > MAX_CONTENT:
            errors.append(f"{upload.filename}: longer than {MAX_CONTENT:,} characters.")
            continue
        category = suggest_category(f"{title} {body}")[0] or DEFAULT_CATEGORY
        cur = db.execute("INSERT INTO notes (user_id, title, content, category) VALUES (?, ?, ?, ?)",
                         (g.user["id"], title, body, category))
        set_note_tags(cur.lastrowid, g.user["id"], ["imported"])
        imported += 1
    db.commit()
    if imported:
        flash(f"Imported {imported} note{'' if imported == 1 else 's'} (tagged #imported).",
              "success")
    for error in errors[:5]:
        flash(error, "error")
    current_app.logger.info("user %s imported %s file(s)", g.user["id"], imported)
    return redirect(url_for("notes.list_notes", tag="imported") if imported
                    else url_for("account.settings") + "#import")
