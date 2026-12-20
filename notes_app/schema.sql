DROP TABLE IF EXISTS focus_sessions;
DROP TABLE IF EXISTS notes;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL COLLATE NOCASE,  -- "Ali" and "ali" are the same user
    password_hash TEXT NOT NULL,                   -- only the hash, never the password
    weekly_goal INTEGER NOT NULL DEFAULT 5,        -- notes per week (dashboard goal)
    failed_logins INTEGER NOT NULL DEFAULT 0,      -- wrong passwords in a row
    locked_until TEXT                              -- UTC time; NULL = not locked
);

CREATE TABLE notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,                      -- owner of the note
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'personal',     -- personal / study / work / ideas
    pinned INTEGER NOT NULL DEFAULT 0,             -- 1 = shown at the top
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- stored in UTC
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
