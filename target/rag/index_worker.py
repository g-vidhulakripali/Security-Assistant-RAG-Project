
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

