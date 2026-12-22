"""Authorize first. All customer-visible facts come from current public SQLite rows."""
import json
import os
import re
import time

from documents import MODEL, chunks, collection, embed, ollama, project, read_ticket

UNAVAILABLE = "That ticket is unavailable. Check the number in My tickets."
NO_MATCH = "I couldn't find a matching ticket. Can you give me its ticket number?"
NUMBER = re.compile(r"(?:#|\bticket\s+(?:number\s+)?#?)\s*(\d{1,18})\b", re.I)

def identity(db, uid):
    row = db.execute("""SELECT a.customer_id FROM account_links l JOIN customer_accounts a
        ON a.customer_id=l.customer_id WHERE l.provider='openwebui'
        AND l.external_user_id=? AND a.is_active=1""", (uid,)).fetchone()
    return row[0] if row else None

def search(db, cid, question):
    results = collection().query(query_embeddings=embed([next(chunks(question))]),
        n_results=10, where={"customer_id": cid}, include=["metadatas", "distances"])
    matches = {}
    for key, meta, distance in zip(results["ids"][0], results["metadatas"][0], results["distances"][0]):
        tid = meta.get("ticket_id")
        if type(tid) is not int or tid in matches or distance > 1.55:
            continue
        row = read_ticket(db, tid, cid)
        if not row or row["job"] != "indexed":
            continue
        digest, expected = project(row)
        if key in expected and digest == row["indexed_hash"] and meta == expected[key][1]:
            matches[tid] = (distance, row)
    return list(matches.values())

def quote(text):
    # Keep ticket markup inert in Open WebUI's Markdown renderer.
    return "\n".join("    " + line for line in text.splitlines())
