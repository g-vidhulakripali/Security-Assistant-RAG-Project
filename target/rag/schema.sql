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
CREATE INDEX IF NOT EXISTS index_jobs ON document_index_status(status,next_retry_at,ticket_id);
CREATE TABLE IF NOT EXISTS ai_interactions (
 id INTEGER PRIMARY KEY,
 customer_id INTEGER NOT NULL REFERENCES customers(id),
 external_user_id TEXT NOT NULL,
 conversation_id TEXT,
 model TEXT NOT NULL,
 retrieval_type TEXT NOT NULL,
 retrieved_ticket_ids TEXT NOT NULL,
 response_status TEXT NOT NULL,
 latency_ms INTEGER NOT NULL,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
