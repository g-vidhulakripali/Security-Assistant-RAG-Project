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
CREATE TABLE IF NOT EXISTS submission_keys (
 customer_id INTEGER REFERENCES customers(id),
 request_id TEXT NOT NULL,
 ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
 PRIMARY KEY(customer_id, request_id)
);
INSERT OR IGNORE INTO document_index_status(ticket_id,document_id)
 SELECT id,'ticket-'||id FROM tickets;

CREATE TRIGGER IF NOT EXISTS queue_ticket AFTER INSERT ON tickets BEGIN
 INSERT INTO document_index_status(ticket_id,document_id) VALUES(NEW.id,'ticket-'||NEW.id);
END;
CREATE TRIGGER IF NOT EXISTS refresh_ticket
AFTER UPDATE OF customer_id,subject,body,category,priority,status,submitted_at ON tickets BEGIN
 UPDATE document_index_status SET status='pending',revision=revision+1,attempts=0,
 next_retry_at=NULL,last_error=NULL,processing_started_at=NULL,updated_at=CURRENT_TIMESTAMP
 WHERE ticket_id=NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS refresh_plan AFTER UPDATE OF plan ON customers
WHEN NEW.plan<>OLD.plan BEGIN
 UPDATE tickets SET status=status WHERE customer_id=NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS public_insert AFTER INSERT ON ticket_comments
WHEN NEW.is_internal=0 BEGIN
 UPDATE tickets SET status=status WHERE id=NEW.ticket_id;
END;
CREATE TRIGGER IF NOT EXISTS public_delete AFTER DELETE ON ticket_comments
WHEN OLD.is_internal=0 BEGIN
 UPDATE tickets SET status=status WHERE id=OLD.ticket_id;
END;
CREATE TRIGGER IF NOT EXISTS public_update AFTER UPDATE ON ticket_comments
WHEN OLD.is_internal=0 OR NEW.is_internal=0 BEGIN
 UPDATE tickets SET status=status WHERE id IN (OLD.ticket_id,NEW.ticket_id);
END;
