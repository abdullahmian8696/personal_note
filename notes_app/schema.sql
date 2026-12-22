-- Notely database. Run "flask --app notes_app init-db" to reset everything.
DROP TABLE IF EXISTS ai_requests;
DROP TABLE IF EXISTS reminders;
DROP TABLE IF EXISTS task_items;
DROP TABLE IF EXISTS note_versions;
DROP TABLE IF EXISTS note_tags;
DROP TABLE IF EXISTS tags;
DROP TABLE IF EXISTS focus_sessions;
DROP TABLE IF EXISTS notes;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL COLLATE NOCASE,  -- "Ali" and "ali" are the same user
    password_hash TEXT NOT NULL,                   -- only the hash, never the password
    weekly_goal INTEGER NOT NULL DEFAULT 5,        -- notes per week (dashboard goal)
    failed_logins INTEGER NOT NULL DEFAULT 0,      -- wrong passwords in a row
    locked_until TEXT,                             -- UTC time; NULL = not locked
    vault_hash TEXT,                               -- hash of the PIN for locked notes
    vault_salt TEXT,                               -- salt used to turn the PIN into a key
    lock_minutes INTEGER NOT NULL DEFAULT 5,       -- locked notes re-lock after this idle time
    notify_browser INTEGER NOT NULL DEFAULT 1,     -- show browser notifications for reminders
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,                      -- owner of the note
    title TEXT NOT NULL,
    content TEXT NOT NULL,                         -- Markdown (or ciphertext when locked = 1)
    category TEXT NOT NULL DEFAULT 'personal',     -- personal / study / work / ideas
    pinned INTEGER NOT NULL DEFAULT 0,             -- 1 = shown at the top
    favorite INTEGER NOT NULL DEFAULT 0,           -- 1 = starred
    priority INTEGER NOT NULL DEFAULT 0,           -- 0 none, 1 low, 2 medium, 3 high
    locked INTEGER NOT NULL DEFAULT 0,             -- 1 = content is encrypted
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- stored in UTC
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    archived_at TIMESTAMP,                         -- NULL = not archived
    deleted_at TIMESTAMP,                          -- NULL = active, set = in Trash
    due_at TEXT,                                   -- deadline in UTC; NULL = no deadline
    completed_at TEXT,                             -- when the task was marked done
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE focus_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    minutes INTEGER NOT NULL,                      -- length of the finished focus session
    completed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE,
    UNIQUE (user_id, name),                        -- no duplicate tags per user
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE note_tags (                           -- many-to-many: notes <-> tags
    note_id INTEGER NOT NULL,
    tag_id INTEGER NOT NULL,
    PRIMARY KEY (note_id, tag_id),
    FOREIGN KEY (note_id) REFERENCES notes (id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES tags (id) ON DELETE CASCADE
);

CREATE TABLE note_versions (                       -- earlier versions of a note
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT 'edit',           -- edit / autosave / restore
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (note_id) REFERENCES notes (id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE task_items (                          -- tasks extracted from / added to a note
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 0,
    due_at TEXT,
    done_at TEXT,
    position INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (note_id) REFERENCES notes (id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE reminders (                           -- stored on the server, not in the browser
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    remind_at TEXT NOT NULL,                       -- next time it fires (UTC)
    repeat TEXT NOT NULL DEFAULT 'none',           -- none / daily / weekly / monthly
    dismissed_at TEXT,                             -- set when a one-off reminder is dismissed
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (note_id) REFERENCES notes (id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE ai_requests (                         -- used to rate-limit the AI assistant
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
