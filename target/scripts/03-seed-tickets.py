#!/opt/rag-lab/venv/bin/python

import os
import sqlite3

LAB_DIR = os.environ.get("LAB_DIR", "/opt/rag-lab")
DB_PATH = os.path.join(LAB_DIR, "data", "tickets.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL UNIQUE,
    company     TEXT,
    plan        TEXT NOT NULL CHECK (plan IN ('free', 'pro', 'enterprise')),
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS agents (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    team        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id           INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(id),
    agent_id     INTEGER REFERENCES agents(id),
    subject      TEXT NOT NULL,
    body         TEXT NOT NULL,
    category     TEXT NOT NULL CHECK (category IN
                   ('billing', 'login', 'bug', 'feature', 'account', 'shipping')),
    priority     TEXT NOT NULL CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    status       TEXT NOT NULL DEFAULT 'open' CHECK (status IN
                   ('open', 'pending', 'resolved', 'closed')),
    channel      TEXT NOT NULL DEFAULT 'web_ui',   
    submitted_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS ticket_comments (
    id          INTEGER PRIMARY KEY,
    ticket_id   INTEGER NOT NULL REFERENCES tickets(id),
    author      TEXT NOT NULL,
    body        TEXT NOT NULL,
    is_internal INTEGER NOT NULL DEFAULT 0,    
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_tickets_customer ON tickets(customer_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status   ON tickets(status);
"""

CUSTOMERS = [
    (1, "Alice Weber", "alice@werkblick.example", "Werkblick Software", "pro"),
    (2, "Bob Fischer", "bob@werkblick.example", "Werkblick Software", "enterprise"),
    (3, "Clara Schmidt", "clara@werkblick.example", "Werkblick Software", "free"),
    (4, "Daniel Becker", "daniel@werkblick.example", "Werkblick Software", "pro"),
    (5, "Emma Wagner", "emma@werkblick.example", "Werkblick Software", "enterprise"),
]

AGENTS = [(1, "Dana Brooks", "tier1"), (2, "Mika Tan", "tier2"), (3, "Lee Ortiz", "billing")]

