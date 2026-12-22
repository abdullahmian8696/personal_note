"""Locked notes ("vault"): extra protection for confidential notes.

How it works:
1. The user sets a vault PIN (stored only as a hash, like the password).
2. Locking a note ENCRYPTS its content with a key made from the PIN:
       key = PBKDF2-HMAC-SHA256(PIN, random salt, many iterations)
   and Fernet (AES-128 + HMAC) from the `cryptography` package.
   The database only holds ciphertext, so even someone with the .sqlite file
   cannot read a locked note without the PIN.
3. Unlocking (entering the PIN) keeps the key in the session for a few
   minutes, itself encrypted with the app's SECRET_KEY. After LOCK_MINUTES
   without using a locked note, the vault locks again automatically.
4. Every check happens on the server, so typing a URL or calling the API
   directly cannot reveal a locked note.
If the PIN is forgotten, locked notes cannot be recovered. That is the point.
"""
import base64
import hashlib
import os
import time

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from .auth import login_required
from .common import ACTIVE, get_own_note, safe_next
from .db import get_db

bp = Blueprint("vault", __name__)

MIN_PIN, MAX_PIN = 4, 32
MAX_TRIES, BLOCK_SECONDS = 5, 60


# ---------- crypto helpers ----------

def derive_key(pin: str, salt_hex: str) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=bytes.fromhex(salt_hex),
                     iterations=current_app.config["VAULT_KDF_ITERATIONS"])
    return base64.urlsafe_b64encode(kdf.derive(pin.encode()))


def encrypt(text: str, key: bytes) -> str:
    return Fernet(key).encrypt(text.encode()).decode()


def decrypt(token: str, key: bytes) -> str:
    return Fernet(key).decrypt(token.encode()).decode()


def _session_box() -> Fernet:
    """Fernet made from the app's SECRET_KEY: the vault key is never stored in plain
    text, not even in the (signed) session cookie."""
    secret = hashlib.sha256(("vault:" + current_app.config["SECRET_KEY"]).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(secret))


def unlocked_key() -> bytes | None:
    """The vault key if the vault is open and was used recently, else None.
    Using it counts as activity and keeps the vault open a bit longer."""
    box = session.get("vault")
    if not box or not g.user:
        return None
    if time.time() - box.get("seen", 0) > g.user["lock_minutes"] * 60:
        session.pop("vault", None)
        return None
    try:
        key = _session_box().decrypt(box["key"].encode())
    except (InvalidToken, KeyError):
        session.pop("vault", None)
        return None
    box["seen"] = int(time.time())
    session["vault"] = box
    return key


def has_vault() -> bool:
    return bool(g.user and g.user["vault_hash"])


def readable_content(note) -> str | None:
    """The note's text: plain notes as they are, locked notes decrypted if the vault is
    open, otherwise None (the caller shows the unlock form instead)."""
    if not note["locked"]:
        return note["content"]
    key = unlocked_key()
    if key is None:
        return None
    try:
        return decrypt(note["content"], key)
    except InvalidToken:
        return None


# ---------- routes ----------

@bp.route("/vault/setup", methods=("POST",))
@login_required
def setup():
    """Create the vault PIN, or change it (all locked notes are re-encrypted)."""
    current = request.form.get("current_pin", "")
    pin = request.form.get("pin", "")
    confirm = request.form.get("confirm_pin", "")
    minutes = request.form.get("lock_minutes", "")
    db = get_db()
    if minutes:
        try:
            value = int(minutes)
        except ValueError:
            value = 0
        if not 1 <= value <= 60:
            flash("Auto-lock time must be from 1 to 60 minutes.", "error")
            return redirect(url_for("account.settings") + "#vault")
        db.execute("UPDATE users SET lock_minutes = ? WHERE id = ?", (value, g.user["id"]))
        db.commit()
        if not pin:
            flash(f"Locked notes now re-lock after {value} minutes.", "success")
            return redirect(url_for("account.settings") + "#vault")
    if has_vault() and not check_password_hash(g.user["vault_hash"], current):
        flash("Current vault PIN is incorrect.", "error")
    elif not MIN_PIN <= len(pin) <= MAX_PIN:
        flash(f"The vault PIN must be {MIN_PIN}-{MAX_PIN} characters.", "error")
    elif pin != confirm:
        flash("The two PINs do not match.", "error")
    else:
        salt = os.urandom(16).hex()
        new_key = derive_key(pin, salt)
        if has_vault():                      # re-encrypt every locked note with the new key
            old_key = derive_key(current, g.user["vault_salt"])
            for note in db.execute("SELECT id, content FROM notes WHERE user_id = ? AND locked = 1",
                                   (g.user["id"],)).fetchall():
                plain = decrypt(note["content"], old_key)
                db.execute("UPDATE notes SET content = ? WHERE id = ?",
                           (encrypt(plain, new_key), note["id"]))
        db.execute("UPDATE users SET vault_hash = ?, vault_salt = ? WHERE id = ?",
                   (generate_password_hash(pin), salt, g.user["id"]))
        db.commit()
        # the user just typed the PIN, so the vault starts open (it re-locks as usual)
        session["vault"] = {"key": _session_box().encrypt(new_key).decode(), "seen": int(time.time())}
        flash("Vault PIN saved. You can now lock notes.", "success")
    return redirect(url_for("account.settings") + "#vault")


@bp.route("/vault/unlock", methods=("POST",))
@login_required
def unlock():
    target = safe_next(request.form.get("next"))
    blocked_until = session.get("vault_blocked", 0)
    if time.time() < blocked_until:
        flash(f"Too many wrong PINs. Try again in {int(blocked_until - time.time()) + 1} s.",
              "error")
        return redirect(target)
    pin = request.form.get("pin", "")
    if not has_vault() or not check_password_hash(g.user["vault_hash"], pin):
        tries = session.get("vault_tries", 0) + 1
        session["vault_tries"] = tries
        if tries >= MAX_TRIES:
            session["vault_tries"] = 0
            session["vault_blocked"] = time.time() + BLOCK_SECONDS
        flash("Incorrect vault PIN.", "error")
        return redirect(target)
    session.pop("vault_tries", None)
    key = derive_key(pin, g.user["vault_salt"])
    session["vault"] = {"key": _session_box().encrypt(key).decode(), "seen": int(time.time())}
    flash(f"Locked notes are open for {g.user['lock_minutes']} minutes of inactivity.", "success")
    return redirect(target)


@bp.route("/vault/lock", methods=("POST",))
@login_required
def lock_now():
    session.pop("vault", None)
    flash("Locked notes are locked again.", "info")
    return redirect(safe_next(request.form.get("next")))


@bp.route("/notes/<int:note_id>/lock", methods=("POST",))
@login_required
def lock_note(note_id: int):
    """Encrypt a note. Its version history is deleted, because it holds plain text."""
    note = get_own_note(note_id)
    back = url_for("notes.view", note_id=note_id)
    if not has_vault():
        flash("Set a vault PIN in Settings first.", "error")
        return redirect(url_for("account.settings") + "#vault")
    key = unlocked_key()
    if key is None:
        flash("Enter your vault PIN first.", "error")
        return redirect(back)
    if not note["locked"]:
        db = get_db()
        db.execute("UPDATE notes SET content = ?, locked = 1 WHERE id = ? AND user_id = ?",
                   (encrypt(note["content"], key), note_id, g.user["id"]))
        db.execute("DELETE FROM note_versions WHERE note_id = ?", (note_id,))
        db.commit()
        flash("Note locked and encrypted. Older versions were removed.", "success")
    return redirect(back)


@bp.route("/notes/<int:note_id>/unlock", methods=("POST",))
@login_required
def unlock_note(note_id: int):
    """Remove the lock: decrypt and store as normal text again."""
    note = get_own_note(note_id)
    plain = readable_content(note)
    if note["locked"] and plain is None:
        flash("Enter your vault PIN first.", "error")
    elif note["locked"]:
        db = get_db()
        db.execute("UPDATE notes SET content = ?, locked = 0 WHERE id = ? AND user_id = ?",
                   (plain, note_id, g.user["id"]))
        db.commit()
        flash("Lock removed. The note is stored as normal text again.", "success")
    return redirect(url_for("notes.view", note_id=note_id))


def locked_page(note):
    """Shown instead of a locked note while the vault is closed."""
    return render_template("notes/locked.html", note=note, has_vault=has_vault()), 403


def count_locked(user_id: int) -> int:
    return get_db().execute(f"SELECT COUNT(*) FROM notes WHERE user_id = ? AND locked = 1 AND {ACTIVE}",
                            (user_id,)).fetchone()[0]
