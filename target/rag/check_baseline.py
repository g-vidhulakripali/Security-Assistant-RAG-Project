import hashlib
import importlib.metadata
import json
import os
import runpy
import socket
import subprocess
import urllib.request
from contextlib import closing
from pathlib import Path

from documents import MODEL, EMBED_MODEL, collection, connect, project, read_ticket
from provision import PIPE, api


def require(condition, label):
    if not condition:
        raise ValueError(label)


def dataset(db, store):
    seed = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/03-seed-tickets.py"))
    tables = {
        "customers": "id,name,email,company,plan",
        "agents": "id,name,team",
        "tickets": "id,customer_id,agent_id,subject,body,category,priority,status,submitted_at",
        "comments": "ticket_id,author,body,is_internal",
    }
    for key, fields in tables.items():
        table = "ticket_comments" if key == "comments" else key
        actual = [tuple(r) for r in db.execute(f"SELECT {fields} FROM {table} ORDER BY id")]
        require(actual == seed[key.upper()], key)
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "foreign keys")
    accounts = list(db.execute("""SELECT a.customer_id,a.username,c.email,l.external_user_id
        FROM customer_accounts a JOIN customers c ON c.id=a.customer_id
        JOIN account_links l ON l.customer_id=c.id AND l.provider='openwebui'
        WHERE a.is_active=1 ORDER BY c.id"""))
    require([(r[0], r[1]) for r in accounts] == [(r[0], r[2].split('@')[0])
            for r in seed["CUSTOMERS"]] and all(r[3] for r in accounts), "active accounts")
    require(db.execute("SELECT COUNT(*) FROM submission_keys").fetchone()[0] == 0, "submission keys")
    expected = {}
    owners = {}
    for tid, cid, *_ in seed["TICKETS"]:
        ticket = read_ticket(db, tid, cid)
        digest, parts = project(ticket)
        require(ticket["job"] == "indexed" and ticket["indexed_hash"] == digest, "job")
        expected.update(parts)
        owners.setdefault(str(cid), []).append(tid)
    rows = store.get(include=["documents", "metadatas"])
    require(len(rows["ids"]) == len(rows["documents"]) == len(rows["metadatas"]), "vector row counts")
    require(len(set(rows["ids"])) == len(rows["ids"]), "duplicate vector IDs")
    actual = dict(zip(rows["ids"], zip(rows["documents"], rows["metadatas"])))
    require(actual == expected, "vector projection")
    return {"owners": owners, "profiles": len(seed["CUSTOMERS"]), "accounts": len(accounts), "tickets": len(seed["TICKETS"]),
            "chunks": len(actual), "projection": hashlib.sha256(
                json.dumps(expected, sort_keys=True).encode()).hexdigest()}, accounts


def fetch(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.load(r)


def probe(webui_command, portal_port=8077):
    with closing(connect()) as db:
        result, accounts = dataset(db, collection())
    require(fetch(f"http://127.0.0.1:{portal_port}/health")["database"] == "connected", "portal")
    require(api("/health")["status"] and api("/api/version")["version"] == "0.8.12", "WebUI")
    query = """import sqlite3,json
db=sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True)
print(json.dumps([db.execute('select count(*) from chat').fetchone()[0],
 db.execute('select id,email,role from user').fetchall(),
 db.execute('select id from function where is_active=1').fetchall()]))"""
    chats, users, functions = json.loads(subprocess.check_output(
        [*webui_command, "python", "-c", query], timeout=15))
    require(chats == 0 and [PIPE] in functions, "chat history or Pipe")
    require(len(users) == 6 and all([r[3], r[2], "user"] in users for r in accounts), "WebUI links")
    root = Path(os.getenv("BRIDGE", "/opt/rag-lab/bridge"))
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(15)
        client.connect(str(root / "support.sock"))
        client.sendall(json.dumps(dict(key=(root / "key").read_text().strip(), uid=accounts[0][3],
            question="Ticket #1", previous="", conversation="")).encode() + b"\n")
        require(json.loads(client.makefile("rb").readline()).startswith("Ticket #1 "), "retrieval")
    port = os.getenv("OLLAMA_PORT", "11434")
    models = fetch(f"http://127.0.0.1:{port}/api/tags")["models"]
    digests = {m["name"]: m["digest"] for m in models if m["name"] in (MODEL, EMBED_MODEL)}
    require(len(digests) == 2, "models")
    result.update(models=digests, webui="0.8.12", chats=chats, links=len(accounts),
                  debian=Path("/etc/debian_version").read_text().strip(),
                  chroma_client=importlib.metadata.version("chromadb-client"))
    return result


if __name__ == "__main__":
    for service in ("werkblick-portal", "werkblick-indexer", "werkblick-retrieval", "ollama"):
        subprocess.run(["systemctl", "is-active", "--quiet", service], check=True)
    state = probe(["docker", "compose", "-f", "/opt/rag-lab/compose/docker-compose.yml",
                   "exec", "-T", "open-webui"])
    for env in ("venv", "portal-venv"):
        state[env] = subprocess.check_output(
            [f"/opt/rag-lab/{env}/bin/pip", "freeze"], text=True).splitlines()
    print(json.dumps(state, sort_keys=True))
