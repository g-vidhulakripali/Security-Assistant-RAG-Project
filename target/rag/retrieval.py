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
