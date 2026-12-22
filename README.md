# Notely — Personal Notes Web App (Flask)

![tests](https://github.com/abdullahmian8696/personal_note/actions/workflows/tests.yml/badge.svg)
![coverage](https://img.shields.io/badge/coverage-93%25-brightgreen)
![tests](https://img.shields.io/badge/tests-114%20passed-brightgreen)
![python](https://img.shields.io/badge/python-3.10%2B-blue)

**Course:** SE307 Programming With Python (Instructor: Selma Güzel) — Topic SE307-80
**Group:** Mian Muhamad Abdullah (260201602) · Taniya Rehman (260201603)

A web app where every user keeps **private notes**, and a small personal knowledge
manager around them. Users create an account, log in, and then write notes in
Markdown, organise them with categories, tags, favourites and an archive, find them
with ranked search, turn them into tasks, get reminders, lock private notes with an
encrypted vault, and ask a writing assistant for summaries and study questions.
Nobody else can see or change their notes.

**Live demo:** _add your PythonAnywhere link here after deploying (see [DEPLOY.md](DEPLOY.md))_

| Light | Dark |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Dashboard dark](docs/screenshots/dashboard-dark.png) |

## Features

### New in version 6: knowledge management

| Feature | What it does | Where |
|---|---|---|
| **Markdown editor** | Toolbar (headings, bold, italic, underline, lists, checklists, links, code, quotes, tables), Ctrl+B / I / U / K shortcuts, lists continue on Enter, **Write / Preview / Split** view, distraction-free mode, live word / character / reading-time count | `templates/notes/form.html`, `markdown_render.py` |
| **Smart organisation** | Suggests a category, tags, a title and a priority from the note's text (keyword scoring + TF-IDF over your own notes). Nothing changes until you click *Apply* or *Accept all*. Tags, favourites, priority (None/Low/Medium/High) and an archive | `smart.py`, `tags.py` |
| **Writing assistant** | Summarise, key points, fix grammar, improve writing, bullet points, structure, study questions, explain concepts, expand, suggest titles. Works on the selection or the whole note and shows a **preview** first (Replace / Insert below / Copy / Discard). Built-in Python mode works offline; set `ANTHROPIC_API_KEY` to use Claude instead | `assistant.py`, `writing.py` |
| **Ranked search** | Results sorted by relevance (title > tags > content, all words > some words, recent and pinned first on ties), matches highlighted, related terms (search *backend* also finds *API*, *database*), `#tag` in the search box, "Did you mean …?", pagination (24 per page) | `search.py` |
| **Version history** | The previous text is saved before every change (autosaves grouped per 10 minutes, max 50 per note). Compare any version line-by-line with the current one and restore it; the restore itself can be undone | `versions.py` |
| **Note to tasks** | *Extract tasks* finds action items ("Tomorrow I need to complete the assignment, prepare the slides…") and shows them in a dialog where you tick, edit, prioritise and date them. Task lists with progress bar per note, plus a **Tasks** board (to do / completed + note deadlines) | `smart.py`, `tasks.py` |
| **Locked notes** | Lock a note with a separate PIN. The text is **encrypted in the database** (Fernet = AES-128 + HMAC, key from the PIN with PBKDF2-SHA256, 300,000 rounds). The vault re-locks after 1–60 minutes without use; 5 wrong PINs block for 1 minute | `vault.py` |
| **Server-side reminders** | One-off or repeating (daily / weekly / monthly) reminders per note, stored in the database. A bell shows due reminders on every page, with *snooze 10 min / 1 hour / tomorrow* and *done*. The browser checks every minute and can show a notification | `reminders.py` |
| **Dashboard insights** | Overview strip (favourites, pinned, archived, locked, categories, tags), a 7-day / 6-month chart (notes created + tasks completed) where every bar opens those notes, recently edited / created tabs, most used tags, and plain-English insights ("You write most on Tuesdays") | `stats.py`, `dashboard.html` |
| **Export & import** | Export one note or all notes as **PDF**, **Markdown** or **plain text**; import up to 20 `.md` / `.txt` files (checked for type, size, UTF-8 and binary content; tagged `#imported`) | `transfer.py` |

All new pages work in dark mode and on phones, and every new route checks that the
note, task, version or reminder belongs to the logged-in user (404 otherwise).

### Earlier features

**Notes (core)**
- Create, view, edit and delete notes (title + content)
- Categories: Personal, Study, Work, Ideas, with colour labels and filters
- Search notes by title or content; sort by last edited, newest, oldest, or title A–Z
- Pin important notes to the top
- **Trash:** deleted notes can be restored for 30 days, then they are removed automatically
- Word count and reading time for every note
- Times shown in each visitor's own time zone ("5 minutes ago")
- Notes saved in SQLite, so they survive a restart

**Tasks and timers**
- **Due dates:** any note can get a deadline (with quick presets like "Tomorrow 09:00"),
  which turns it into a task. Times are stored in UTC and shown in each user's own time zone.
- **Live countdowns:** task cards show "Due in 2h 15m" / "Overdue by 3h", updated every
  second; the note page shows a days : hours : minutes : seconds countdown.
- **Mark as done**, a **Tasks** view sorted by deadline, and a red overdue badge in the sidebar.
- **Reminders:** a browser notification 15 minutes before and at the deadline (while Notely is open).
- **Focus (Pomodoro) timer** in the top bar: 25 min focus, 5 min short break, 15 min long
  break every 4th round. It keeps running between pages and tabs, shows the time in the
  browser tab, plays a sound at the end, and saves finished sessions so the dashboard can
  show focus minutes per week.
- **Autosave:** the edit page saves automatically 1.5 s after you stop typing
  ("Saving… / Saved just now", Ctrl+S saves instantly). New notes keep a draft in the
  browser that can be restored after closing the tab.
- **Session timeout:** after 30 minutes without activity the server logs you out; one
  minute before, a countdown asks "Are you still there?" with a "Stay logged in" button.
- **Command palette:** press **Ctrl+K** (or `/`) to search notes and jump to any page or action.

**Dashboard**
- Stat cards: total notes and words, notes this week (vs last week), open/overdue tasks, focus minutes
- Upcoming deadlines with live countdowns and a done checkbox, plus a focus timer summary
- Bar chart of notes created in the last 7 days
- Weekly writing goal with a progress ring (goal can be changed, 1–50)
- Category breakdown with progress bars
- Recent notes list
- All numbers are calculated in Python (`notes_app/stats.py`); charts are plain HTML/CSS, no chart library

**Interface**
- Sidebar navigation with live counts; collapses to icons on desktop (remembered), slides in as a menu on mobile
- Split-screen login and register pages
- Deep green + lime theme with **dark mode** (Light / Dark / System), Inter font bundled locally
- Warning before leaving a note with unsaved changes; styled confirmation pop-ups
- Responsive from phone to wide desktop, keyboard focus styles, `/` shortcut to search

**Extra feature: user accounts**
- Register, log in and log out (Flask `session`)
- Passwords stored only as hashes (`werkzeug.security`)
- Private notes: other users' notes return **404**
- Clear error messages for every invalid input
- **Login protection:** an account is locked for 5 minutes after 5 wrong passwords
- **Settings page:** change password (needs the current one), export all notes as a
  `.zip`, delete the account and all its notes (needs the password)

**Quality**
- 114 automated tests, 93% code coverage
- Database indexes on every common lookup (notes by user and date, tags, versions,
  tasks, reminders) and pagination, so lists stay fast with thousands of notes
- An older database is upgraded automatically (new tables, columns and indexes)
- CSRF protection on every form, hardened session cookie
- GitHub Actions runs lint + tests on every push (Python 3.10, 3.12, 3.13)

## Setup and run

```bash
python -m venv venv
venv\Scripts\activate             # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
flask --app notes_app run --debug
```

Open http://127.0.0.1:5000 and create an account. The database
(`instance/notes.sqlite`) is created automatically on first start, and a database
from an older version of the app is upgraded automatically without losing notes.

To delete all data and start again: `flask --app notes_app init-db`.

**Demo the session timeout quickly** (log out after 2 minutes instead of 30):

```powershell
$env:IDLE_TIMEOUT_MINUTES = "2"            # macOS/Linux: export IDLE_TIMEOUT_MINUTES=2
flask --app notes_app run --debug
```
For a real deployment, set a secret key first: `SECRET_KEY=some-long-random-string`.

### Optional settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `SECRET_KEY` | dev key | Signs the session cookie. **Always set it in production.** |
| `ANTHROPIC_API_KEY` | *(empty)* | If set, the writing assistant uses Claude. Without it, the built-in assistant is used. Never put the key in the code or on GitHub. |
| `NOTELY_AI_MODEL` | `claude-haiku-5-5` | Which Claude model the assistant calls |
| `AI_HOURLY_LIMIT` | `40` | Max AI requests per user per hour (after that, built-in mode) |
| `VAULT_KDF_ITERATIONS` | `300000` | PBKDF2 rounds used to turn a vault PIN into a key |
| `IDLE_TIMEOUT_MINUTES` | `30` | Log out after this much inactivity |

Reminders are shown inside the app. To check them from a scheduled job (for example a
PythonAnywhere task), run `flask --app notes_app due-reminders`: it prints how many
reminders are due per user, never the note text.

## How accounts work

- **Registration** (`/auth/register`): the username must be 3–20 characters
  (letters, numbers or `_`), the password at least 6 characters, and both password
  fields must match. Usernames are unique and case-insensitive (`Ali` = `ali`): the
  database column is `UNIQUE COLLATE NOCASE`, and if it is violated we catch the
  error and show *"Username is already taken"* instead of crashing.
- **Password safety:** the password itself is never saved. We store
  `generate_password_hash(password)` (salted scrypt), and at login we check it with
  `check_password_hash`. Even if someone stole the database, they would not see
  any passwords.
- **Login / logout:** after a correct login, the user's id is stored in Flask's
  `session`, a cookie signed with `SECRET_KEY` so the user cannot change it.
  Logout clears the session. Before every request the app loads the current user
  into `g.user`, and the `@login_required` decorator protects every notes page.
- **Login protection:** each wrong password adds 1 to `users.failed_logins`. At 5,
  `users.locked_until` is set to 5 minutes from now and even the correct password is
  refused until then. A successful login resets the counter.
- **Changing or deleting:** changing the password or deleting the account asks for
  the current password again. Deleting the account removes all its notes through
  `ON DELETE CASCADE`.
- **Private notes:** every note has a `user_id`. Every query uses
  `WHERE id = ? AND user_id = ?`. If a user changes the id in the URL to someone
  else's note, the query finds nothing and the app answers **404 Not Found** for
  view, edit, pin and delete.

### Security decisions

| Decision | Why |
|---|---|
| Same message for "unknown user" and "wrong password" | Attackers cannot find out which usernames exist |
| 404 (not 403) for another user's note | Does not even confirm that the note exists |
| CSRF token in every form (`notes_app/csrf.py`) | Another website cannot submit forms using a logged-in user's cookie |
| `HttpOnly` + `SameSite=Lax` session cookie | JavaScript cannot read the cookie; other sites cannot send it |
| Inactivity timeout checked on the server | Even if JavaScript is off or edited, an idle session ends after 30 minutes |
| Autosave and focus logging use the same CSRF token and ownership checks | JSON endpoints are as protected as normal forms |
| Sort options and categories from fixed lists | User input never goes into SQL `ORDER BY` or invents new categories |
| All SQL uses `?` placeholders | No SQL injection in any query |
| Pin redirect only to our own paths | No "open redirect" to other websites |
| Lock after 5 wrong passwords | Stops password guessing (brute force). Trade-off: the lock message shows the username exists, which is normal for this protection |
| Current password needed for sensitive changes | Someone using a logged-in computer cannot take over or delete the account |
| Secret key from an environment variable | The real key never goes into the code or GitHub |
| Markdown is cleaned with an allow-list (`nh3`) after rendering | A note containing `<script>`, `onerror=` or `javascript:` links cannot run code in the browser |
| Locked notes are encrypted, not just hidden | Even someone who copies the database file cannot read them. Their old versions are deleted when locking, because versions are not encrypted |
| The vault key is kept in the session only while unlocked, encrypted with `SECRET_KEY`, and expires after the chosen idle time | The PIN itself is never stored (only its hash) |
| Assistant results are previews | The AI never changes a note on its own; the user decides |
| API key only from the environment, per-user hourly limit | No secret on GitHub; one user cannot run up the AI bill |
| Upload checks (extension, 200 KB per file, 20 files, UTF-8, no NUL bytes) and a 5 MB request limit | Bad or huge files are refused with a clear message |
| Search, export and the dashboard skip locked text | Encrypted content never leaks through another page |

## Deploying

See **[DEPLOY.md](DEPLOY.md)** for step-by-step instructions to push the code to GitHub
and run it online for free on PythonAnywhere.

## Tests

```bash
pytest -v                                  # run all tests
pytest --cov=notes_app --cov-report=term   # with coverage report
```

The three tests required by the assignment:
- `test_wrong_password_is_refused` (tests/test_auth.py)
- `test_duplicate_username_is_rejected` (tests/test_auth.py)
- `test_user_cannot_open_another_users_note` (tests/test_notes.py)

Other tests cover password hashing, every validation rule, login/logout, the
session cookie flags, CSRF refusal, create/edit/delete, search, sorting, pinning,
categories and filters, the Trash (restore, purge, 30-day clean-up, privacy),
login lockout, change password, delete account, export, the dashboard numbers (including a pure-Python test of
`compute_dashboard`), the weekly goal, the safe redirect, the 404 page, and
upgrading an old database. `tests/test_timers.py` covers time-zone conversion of due
dates, deadline status, done/undo, the Tasks view, autosave (success, validation, CSRF,
privacy), focus-session logging, the inactivity timeout and the Ctrl+K search API.

Version 6 tests:
- `tests/test_organize.py`: tags, favourites, archive, priority sort, Markdown
  rendering and XSS cleaning, ranked and related search, "did you mean", `#tag` search,
  pagination, version history (save, compare, restore, privacy)
- `tests/test_smart.py`: suggestions, task extraction (including the example from the
  project brief), task create / toggle / edit / delete and privacy, the assistant in
  built-in mode, with Claude (mocked), falling back when the AI fails, and the hourly limit
- `tests/test_vault_reminders.py`: the vault (no plain text in the database, PIN
  needed, auto re-lock, wrong-PIN block, PIN change, privacy), reminders (due, snooze,
  dismiss, monthly repeat, validation, privacy, CLI), export (PDF / MD / TXT, only own
  notes, locked text never exported), import validation, the 5 MB limit, and upgrading
  a version-5 database

## Screenshots

| Markdown editor (split view) + suggestions | Writing assistant |
|---|---|
| ![Editor](docs/screenshots/editor.png) | ![Assistant](docs/screenshots/assistant.png) |

| Note with tasks and reminders | Extract tasks |
|---|---|
| ![Note](docs/screenshots/view.png) | ![Extract tasks](docs/screenshots/extract-tasks.png) |

| Ranked search with highlights | Reminder bell |
|---|---|
| ![Search](docs/screenshots/search.png) | ![Bell](docs/screenshots/reminder-bell.png) |

| Version history | Compare versions |
|---|---|
| ![History](docs/screenshots/history.png) | ![Compare](docs/screenshots/compare.png) |

| Locked note | Note (dark) | Mobile |
|---|---|---|
| ![Locked](docs/screenshots/locked-note.png) | ![Dark](docs/screenshots/note-dark.png) | ![Mobile](docs/screenshots/mobile-note.png) |

| Reminders | Tasks board |
|---|---|
| ![Reminders](docs/screenshots/reminders.png) | ![Tasks](docs/screenshots/tasks.png) |

| Task countdown | Settings (vault, import, export) |
|---|---|
| ![Countdown](docs/screenshots/note-countdown.png) | ![Settings](docs/screenshots/settings.png) |

| Focus timer | Command palette (Ctrl+K) |
|---|---|
| ![Focus timer](docs/screenshots/focus-panel.png) | ![Palette](docs/screenshots/palette.png) |

| Session timeout warning | Autosave |
|---|---|
| ![Timeout](docs/screenshots/timeout.png) | ![Autosave](docs/screenshots/autosave.png) |

| Login | Notes |
|---|---|
| ![Login](docs/screenshots/login.png) | ![Notes](docs/screenshots/list.png) |

| Trash | |
|---|---|
| ![Trash](docs/screenshots/trash.png) | |

| Notes (dark) | Login lockout (dark) |
|---|---|
| ![Notes dark](docs/screenshots/list-dark.png) | ![Lockout](docs/screenshots/login-locked-dark.png) |

| Note | New note |
|---|---|
| ![Note](docs/screenshots/view.png) | ![New note](docs/screenshots/new.png) |

| Collapsed sidebar + category filter | Delete confirmation |
|---|---|
| ![Collapsed](docs/screenshots/collapsed.png) | ![Delete](docs/screenshots/delete-dialog.png) |

| Mobile dashboard | Mobile menu | Another user's note (404) |
|---|---|---|
| ![Mobile](docs/screenshots/mobile-dashboard.png) | ![Menu](docs/screenshots/mobile-menu.png) | ![404](docs/screenshots/404.png) |

## Project structure

```
notes_app/
  __init__.py     app factory, config, error pages
  db.py           SQLite connection, auto schema, init-db command
  schema.sql      all tables (users, notes, tags, versions, tasks, reminders...)
  auth.py         register, login, logout, lockout, inactivity timeout, validation
  notes.py        dashboard, notes CRUD, search, sort, filter, pin, tasks,
                  autosave and the Ctrl+K search API (owner-only)
  deadlines.py    due dates: local time -> UTC, deadline status (pure Python)
  focus.py        saves finished focus (Pomodoro) sessions
  account.py      settings: change password, export .zip, delete account
  stats.py        dashboard numbers, monthly chart, insights (pure Python)
  common.py       shared helpers: ownership check, safe redirect, time zone
  markdown_render.py  Markdown -> safe HTML (markdown + nh3 allow-list)
  tags.py         tag parsing and storage
  search.py       ranked search, related terms, highlights, "did you mean"
  smart.py        suggestions (category, tags, title, priority) + task extraction
  writing.py      the built-in writing assistant (plain Python)
  assistant.py    assistant API: Claude if configured, else built-in
  versions.py     version history, compare, restore
  tasks.py        task items and the Tasks board
  reminders.py    server-side reminders, bell, due-reminders command
  vault.py        locked notes: PIN, encryption, auto re-lock
  transfer.py     export (PDF / Markdown / text) and import
  fonts/          DejaVu fonts for PDF export (Turkish characters work)
  categories.py   the list of note categories
  csrf.py         CSRF protection
  filters.py      date formatting for templates
  templates/      Jinja2 pages (base, auth, notes, errors)
  static/         CSS, JavaScript, font, favicon
tests/            pytest tests
.github/workflows GitHub Actions (lint + tests)
wsgi.py           entry point for production servers
DEPLOY.md         how to put it on GitHub and online (PythonAnywhere)
```

**Tech:** Python 3.10+, Flask 3, SQLite (`sqlite3`, no ORM), Jinja2, Markdown + nh3,
cryptography (Fernet), fpdf2, pytest, ruff. No JavaScript framework: the editor,
charts and dialogs are plain JavaScript and CSS.
