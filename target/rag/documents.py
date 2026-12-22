
import hashlib
import json
import math
import os
import sqlite3
import urllib.request
from functools import lru_cache
from pathlib import Path

MODEL = "qwen2.5:0.5b"
EMBED_MODEL = "all-minilm:22m"
COLLECTION = "support_tickets"


def connect():
    path = Path(os.getenv("PORTAL_DATABASE", "/opt/rag-lab/data/tickets.db"))
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def ollama(endpoint, **payload):
    url = "http://127.0.0.1:" + os.getenv("OLLAMA_PORT", "11434") + "/api/" + endpoint
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)


class InvalidEmbedding(ValueError):
    pass


def embed(texts):
    vectors = ollama("embed", model=EMBED_MODEL, input=texts, truncate=False)["embeddings"]
    if len(vectors) != len(texts) or any(
        len(v) != 384 or not all(map(math.isfinite, v)) for v in vectors
    ):
        raise InvalidEmbedding()
    return vectors


@lru_cache(maxsize=1)
def collection():
    import chromadb
    from chromadb.config import Settings
    client = chromadb.HttpClient(host="127.0.0.1", port=int(os.getenv("CHROMA_PORT", "8000")),
                                 settings=Settings(anonymized_telemetry=False))
    return client.get_or_create_collection(COLLECTION, embedding_function=None)


def read_ticket(db, tid, customer):
    row = db.execute("""
        SELECT t.id AS ticket_id,t.customer_id,c.plan,t.category,t.priority,t.status,
               t.submitted_at,t.subject,t.body,d.revision,d.status AS job,d.indexed_hash
        FROM tickets t JOIN customers c ON c.id=t.customer_id
        JOIN document_index_status d ON d.ticket_id=t.id
        WHERE t.id=? AND t.customer_id=?
    """, (tid, customer)).fetchone()
    if not row:
        return None
    replies = db.execute("""SELECT body FROM ticket_comments
        WHERE ticket_id=? AND is_internal=0 ORDER BY id""", (tid,))
    return dict(row, replies=[r[0] for r in replies])


def chunks(text, limit=230):
    
    while len(text) > limit:
        cut = text.rfind(" ", limit // 2, limit)
        cut = cut + 1 if cut > 0 else limit
        yield text[:cut]
        text = text[cut:]
    if text:
        yield text


def project(ticket):
    meta = {k: ticket[k] for k in ("ticket_id", "customer_id", "plan", "category",
                                    "priority", "status", "submitted_at", "revision")}
    meta.update(source="support_ticket", visibility="customer")
    replies = "\n".join(ticket["replies"]) or "No public response yet."
    text = (f"Ticket #{ticket['ticket_id']} — {ticket['subject']}\n"
            f"{ticket['category']} | {ticket['status']} | {ticket['priority']} | {ticket['submitted_at']}\n"
            f"Customer description:\n{ticket['body']}\nPublic support responses:\n{replies}")
    parts = list(chunks(text))
    digest = hashlib.sha256(json.dumps([meta, parts], sort_keys=True).encode()).hexdigest()
    base = f"ticket-{ticket['ticket_id']}"
    return digest, {
        base if len(parts) == 1 else f"{base}-chunk-{i}":
        (part, dict(meta, content_hash=digest, chunk=i))
        for i, part in enumerate(parts)
    }
