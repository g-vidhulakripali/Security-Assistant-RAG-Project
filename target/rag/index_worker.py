
import argparse
import fcntl
import os
import signal
import time
from contextlib import closing

from documents import InvalidEmbedding, collection, connect, embed, project, read_ticket


def audit(db, event, result, tid=None):
    db.execute("""INSERT INTO audit_logs(event_type,result,resource_type,resource_id)
                  VALUES(?,?,'ticket',?)""", (event, result, tid))


def reconcile(db):
    with db:
        db.execute("""INSERT OR IGNORE INTO document_index_status(ticket_id,document_id)
                      SELECT id,'ticket-'||id FROM tickets""")
    store = collection()
    rows = db.execute("SELECT id,customer_id FROM tickets").fetchall()
    queued = 0
    for tid, cid in rows:
        ticket = read_ticket(db, tid, cid)
        if not ticket or ticket["job"] != "indexed":
            continue
        digest, expected = project(ticket)
        result = store.get(where={"ticket_id": tid}, include=["metadatas", "documents"])
        actual = dict(zip(result["ids"], zip(result["documents"], result["metadatas"])))
        if expected != actual or digest != ticket["indexed_hash"]:
            with db:
                queued += db.execute("""UPDATE document_index_status SET status='pending',
                    attempts=0,next_retry_at=NULL,updated_at=CURRENT_TIMESTAMP
                    WHERE ticket_id=? AND revision=? AND status='indexed'""",
                    (tid, ticket["revision"])).rowcount
    with db:
        audit(db, "reconcile", "queued" if queued else "checked")
    return queued


def recover(db):

    with db:
        db.execute("""UPDATE document_index_status SET status='pending',processing_started_at=NULL
                      WHERE status='processing'""")


def process(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT ticket_id,revision,attempts,customer_id
            FROM document_index_status JOIN tickets ON tickets.id=ticket_id
            WHERE document_index_status.status='pending'
               OR (document_index_status.status='failed' AND next_retry_at<=CURRENT_TIMESTAMP)
            ORDER BY document_index_status.updated_at,ticket_id LIMIT 1""").fetchone()
        if not row:
            return False
        tid, rev, attempts, customer = row
        db.execute("""UPDATE document_index_status SET status='processing',
            processing_started_at=CURRENT_TIMESTAMP,attempts=attempts+1 WHERE ticket_id=?""", (tid,))
        ticket = read_ticket(db, tid, customer)
    try:
        digest, docs = project(ticket)
        store = collection()
        old = store.get(where={"ticket_id": tid}, include=[])["ids"]
        texts = [v[0] for v in docs.values()]
        vectors = embed(texts)
        store.upsert(ids=list(docs), documents=texts, embeddings=vectors,
                     metadatas=[v[1] for v in docs.values()])
        obsolete = set(old) - docs.keys()
        if obsolete:
            store.delete(ids=list(obsolete))
    except Exception as exc:
        collection.cache_clear()
        reason = "invalid_embedding_dimension_or_values" if isinstance(exc, InvalidEmbedding) else "index_unavailable"
        with db:
            changed = db.execute("""UPDATE document_index_status SET status='failed',
                processing_started_at=NULL,last_error=?,next_retry_at=datetime('now',?),
                updated_at=CURRENT_TIMESTAMP WHERE ticket_id=? AND revision=? AND status='processing'""",
                (reason, f"+{min(300, 2 ** min(attempts+1, 9))} seconds", tid, rev)).rowcount
            if changed:
                audit(db, "index", reason, tid)
        return True
    with db:
        changed = db.execute("""UPDATE document_index_status SET status='indexed', indexed_hash=?,
            indexed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP,attempts=0,
            last_error=NULL,next_retry_at=NULL,processing_started_at=NULL
            WHERE ticket_id=? AND revision=? AND status='processing'""", (digest, tid, rev)).rowcount
        if changed:
            audit(db, "index", "ok", tid)
    return True


def retry(db):
    with db:
        db.execute("""UPDATE document_index_status SET status='pending',next_retry_at=NULL,
                      attempts=0 WHERE status='failed'""")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["serve", "sync", "status", "reconcile", "retry-failed"])
    cmd = parser.parse_args().command
    with closing(connect()) as db:
        if cmd == "status":
            for row in db.execute("""SELECT ticket_id,status,revision,attempts,last_error,next_retry_at
                                      FROM document_index_status ORDER BY ticket_id"""):
                print(*row)
            return
        if cmd == "retry-failed":
            return retry(db)
        if cmd == "reconcile":
            print("repairs:", reconcile(db))
            return
        lock = os.path.join(os.path.dirname(db.execute("PRAGMA database_list").fetchone()[2]), ".index.lock")
        with open(lock, "a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            recover(db)
            if cmd == "sync":
                retry(db)
                reconcile(db)
                while process(db):
                    if db.execute("SELECT 1 FROM document_index_status WHERE status='failed'").fetchone():
                        raise SystemExit("sync failed. Check ollama and chroma.")
                if reconcile(db) or db.execute(
                    "SELECT 1 FROM document_index_status WHERE status!='indexed'"
                ).fetchone():
                    raise SystemExit("Index changed, run sync again.")
                print("all tickets indexed.")
                return
            check_at = 0
            while True:

                signal.alarm(180)
                if time.monotonic() >= check_at:
                    try:
                        reconcile(db)
                    except Exception:
                        collection.cache_clear()
                        with db:
                            audit(db, "reconcile", "unavailable")
                    check_at = time.monotonic() + 300
                if not process(db):
                    time.sleep(2)


if __name__ == "__main__":
    main()
