PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS instances (
    id TEXT PRIMARY KEY NOT NULL,
    course TEXT NOT NULL,
    manifest TEXT NOT NULL,
    created TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS definitions (
    instance TEXT NOT NULL REFERENCES instances(id),
    sid TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (instance, sid)
);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY,
    instance TEXT NOT NULL REFERENCES instances(id),
    student TEXT NOT NULL,
    number INTEGER NOT NULL CHECK (number > 0),
    nonce TEXT UNIQUE NOT NULL,
    archived TEXT,
    created TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (instance, student, number)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    attempt INTEGER NOT NULL REFERENCES attempts(id),
    sid TEXT NOT NULL,
    state TEXT NOT NULL,
    created TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS history ON events(attempt, sid, id);

PRAGMA user_version = 1;
