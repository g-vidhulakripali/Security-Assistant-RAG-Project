CREATE TABLE IF NOT EXISTS document_index_status (
 ticket_id INTEGER PRIMARY KEY REFERENCES tickets(id) ON DELETE CASCADE,
 document_id TEXT NOT NULL UNIQUE,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','processing','indexed','failed')),
 revision INTEGER NOT NULL DEFAULT 1,
 attempts INTEGER NOT NULL DEFAULT 0,
 indexed_hash TEXT,
 last_error TEXT,
 next_retry_at TEXT,
 processing_started_at TEXT,
 indexed_at TEXT,
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
