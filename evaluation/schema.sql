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

CREATE TABLE IF NOT EXISTS evidence(
 id INTEGER PRIMARY KEY, attempt INTEGER REFERENCES attempts, sid TEXT, answers TEXT,
 created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(attempt,sid,answers));
CREATE TABLE IF NOT EXISTS reviews(
 id INTEGER PRIMARY KEY, evidence_id INTEGER REFERENCES evidence, outcome TEXT, points INTEGER,
 rubric TEXT, feedback TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS receipts(
 attempt INTEGER REFERENCES attempts, sid TEXT, marker TEXT UNIQUE,
 created TEXT DEFAULT CURRENT_TIMESTAMP, verified TEXT, PRIMARY KEY(attempt,sid));

CREATE TABLE IF NOT EXISTS resets (
    id INTEGER PRIMARY KEY,
    instance TEXT NOT NULL REFERENCES instances(id),
    attempt INTEGER NOT NULL REFERENCES attempts(id),
    scope TEXT NOT NULL,
    status TEXT NOT NULL,
    details TEXT,
    duration_ms REAL,
    created TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY, attempt INTEGER REFERENCES attempts, sid TEXT, mode TEXT,
 result TEXT, observation TEXT, duration_ms REAL, version TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);

PRAGMA user_version = 1;
