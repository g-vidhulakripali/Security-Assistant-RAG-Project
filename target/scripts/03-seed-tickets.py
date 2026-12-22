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


TICKETS = [
    (1, 1, 3, "Charged twice for October",
     "My card was billed twice for the Pro plan on Oct 3. Please refund the duplicate charge.",
     "billing", "high", "resolved", "2026-10-03 09:14:00"),
    (2, 3, 1, "Password reset email never arrives",
     "I requested a password reset three times but no email arrives, not even in spam.",
     "login", "normal", "pending", "2026-10-05 17:42:00"),
    (3, 2, 2, "CSV export times out on large reports",
     "Exporting the shipments report with more than 50k rows fails with a 504 after a minute.",
     "bug", "urgent", "open", "2026-10-07 08:01:00"),
    (4, 4, 1, "Add dark mode to the dashboard",
     "Our team works late shifts; a dark theme for the dashboard would really help.",
     "feature", "low", "open", "2026-10-08 21:30:00"),
    (5, 5, 2, "SSO login loops back to sign-in page",
     "After the SAML redirect users land on the sign-in page again. Started after Monday's update.",
     "login", "urgent", "pending", "2026-10-09 07:55:00"),
    (6, 1, 3, "How do I switch to annual billing?",
     "We would like to move from monthly to annual billing. Is there a discount and is it prorated?",
     "billing", "normal", "closed", "2026-10-10 11:20:00"),
    (7, 2, 1, "Package shows delivered but not received",
     "Tracking for order 88231 says delivered yesterday, but nothing arrived at our warehouse.",
     "shipping", "high", "open", "2026-10-11 13:05:00"),
