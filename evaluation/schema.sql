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

PRAGMA user_version = 1;
