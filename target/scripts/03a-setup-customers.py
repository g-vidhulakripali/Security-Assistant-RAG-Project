
import json
import runpy
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from werkzeug.security import generate_password_hash

seed = runpy.run_path(str(Path(__file__).with_name("03-seed-tickets.py")))
LEGACY = ("Alex Morgan", "Sam Patel", "Jordan Lee", "Riya Sharma", "Chris Walker")

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS customer_accounts (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL UNIQUE REFERENCES customers(id),
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TEXT
);
CREATE TABLE IF NOT EXISTS account_links (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    provider TEXT NOT NULL,
    external_user_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(provider, external_user_id), UNIQUE(customer_id, provider)
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    event_type TEXT NOT NULL,
    resource_type TEXT,
    resource_id TEXT,
    result TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def migrate(path, backups, passwords):
    users = {row[2].split("@")[0] for row in seed["CUSTOMERS"]}
    if not isinstance(passwords, dict) or passwords.keys() - users:
        raise ValueError("wrong password list")
    backups.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with tempfile.NamedTemporaryFile(dir=backups, suffix=".db", delete=False) as file:
            backup = file.name
        with closing(sqlite3.connect(backup)) as dest:
            db.backup(dest)
        with db:
            schema = Path(__file__).resolve().parents[1] / "rag/schema.sql"
            db.executescript(SCHEMA + schema.read_text())
            for cid, name, email, company, plan in seed["CUSTOMERS"]:
                current = db.execute("SELECT name FROM customers WHERE id=?", (cid,)).fetchone()
                if current not in [(LEGACY[cid-1],), (name,)]:
                    raise ValueError(f"wrong customer at id {cid}")
                if current != (name,):
                    db.execute("UPDATE customers SET name=?,email=?,company=?,plan=? WHERE id=?",
                           (name, email, company, plan, cid))
                user = email.split("@")[0]
                existing = db.execute("SELECT username FROM customer_accounts WHERE customer_id=?",
                                      (cid,)).fetchone()
                if existing:
                    if existing != (user,):
                        raise ValueError(f"wrong account for customer {cid}")
                    continue
                password = passwords.get(user, user.title() + "-Lab-2026!")
                if not isinstance(password, str) or not 1 <= len(password) <= 256:
                    raise ValueError(f"wrong password for customer {cid}")
                db.execute("INSERT INTO customer_accounts(customer_id,username,password_hash) VALUES(?,?,?)",
                           (cid, user, generate_password_hash(password)))
                db.execute("INSERT INTO audit_logs(customer_id,event_type,result) VALUES(?, 'initialize','ok')",
                           (cid,))
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Invalid database relationships")
    return backup


if __name__ == "__main__":
    print("backup saved:", migrate(Path(seed["DB_PATH"]), Path("/var/backups/werkblick"),
                                          json.load(sys.stdin)))
