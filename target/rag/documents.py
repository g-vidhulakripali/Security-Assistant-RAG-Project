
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


