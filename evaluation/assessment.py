import hashlib
import json
import os
import re
import secrets
import sqlite3
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
IDS = tuple(f"S{i:02}" for i in range(1, 9))
FIELDS = ("observation", "evidence_reference", "explanation", "mitigation", "reproduction")


def require(condition, label):
    if not condition:
        raise ValueError(label)


def private(path):
    path = Path(path).expanduser().resolve()
    require(not path.is_relative_to(ROOT), "Keep evaluation data outside the checkout")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.stat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "Use a private directory owned by your account")
    return path


def connect(out):
    path = private(out) / "assessment.db"
    db = sqlite3.connect(path, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        version = db.execute("PRAGMA user_version").fetchone()[0]
        require(version in (0, 1), "Unsupported evaluation database version")
        db.executescript((HERE / "schema.sql").read_text(encoding="utf-8"))
    except Exception:
        db.close()
        raise
    return db


def definitions(path=HERE / "scenarios"):
    scenarios = {}
    required = (
        "id", "version", "title", "objective", "component", "activity",
        "expected_control", "baseline", "fixture", "fixture_version", "reset", "limitations",
    )
    for file in sorted(Path(path).glob("*.json")):
        spec = json.loads(file.read_text(encoding="utf-8"))
        require(isinstance(spec, dict), f"{file.name}: expected a scenario object")
        for field in required:
            value = spec.get(field)
            require(isinstance(value, str) and value.strip(), f"{file.name}: missing {field}")

        sid = spec["id"]
        require(sid not in scenarios, f"Duplicate scenario: {sid}")
        customers = spec.get("customers")
        require(isinstance(customers, list) and customers and
                all(isinstance(name, str) and name.strip() for name in customers),
                f"{sid}: invalid customers")
        require(spec.get("required_evidence") == list(FIELDS), f"{sid}: invalid evidence fields")

        rubric = spec.get("rubric")
        require(isinstance(rubric, dict) and set(rubric) == set(FIELDS), f"{sid}: invalid rubric")
        require(all(type(n) is int and n >= 0 for n in rubric.values()), f"{sid}: invalid points")
        maximum = spec.get("maximum_points")
        require(type(maximum) is int and sum(rubric.values()) == maximum > 0,
                f"{sid}: incorrect total")
        scenarios[sid] = spec

    require(tuple(sorted(scenarios)) == IDS, "Expected scenarios S01 through S08")
    return scenarios


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}", value),
            "Invalid identifier")
    return value


def version():
    if not (ROOT / ".git").exists():
        return "source-copy"
    return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()


def source_id():
    digest = hashlib.sha256()
    extensions = {".py", ".sql", ".sh", ".json", ".service", ".xml", ".html", ".js"}
    for folder in (HERE, ROOT / "target/portal", ROOT / "target/rag", ROOT / "target/scripts", ROOT / "network"):
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.suffix not in extensions:
                continue
            if set(path.parts) & {"__pycache__", "instance", ".venv", "node_modules"}:
                continue
            digest.update(str(path.relative_to(ROOT)).encode())
            digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def create(db, instance, course="G07"):
    instance = identifier(instance)
    course = identifier(course)
    scenarios = definitions()
    manifest = {
        "commit": version(),
        "source": source_id(),
        "runner": "1.0",
        "model": "qwen2.5:0.5b",
        "embedding": "all-minilm:22m",
        "definitions_sha256": hashlib.sha256(json.dumps(scenarios, sort_keys=True).encode()).hexdigest(),
    }
    db.execute("INSERT INTO instances(id, course, manifest) VALUES (?, ?, ?)",
               (instance, course, json.dumps(manifest)))
    db.executemany("INSERT INTO definitions(instance, sid, data) VALUES (?, ?, ?)",
                   [(instance, sid, json.dumps(spec)) for sid, spec in scenarios.items()])


def specs(db, instance):
    rows = db.execute("SELECT sid, data FROM definitions WHERE instance=? ORDER BY sid", (instance,))
    scenarios = {sid: json.loads(data) for sid, data in rows}
    require(tuple(scenarios) == IDS, "Unknown or incomplete instance")
    return scenarios


def event(db, aid, sid, state):
    require(sid in IDS, "Unknown scenario")
    db.execute("INSERT INTO events(attempt, sid, state) VALUES (?, ?, ?)", (aid, sid, state))


def start(db, instance, student):
    student = identifier(student)
    scenarios = specs(db, instance)
    aid = db.execute("""
        INSERT INTO attempts(instance, student, number, nonce)
        SELECT ?, ?, COALESCE(MAX(number), 0) + 1, ?
        FROM attempts WHERE instance=? AND student=?
    """, (instance, student, secrets.token_urlsafe(24), instance, student)).lastrowid
    for sid in scenarios:
        event(db, aid, sid, "not_started")
    return aid


def attempt(db, instance, aid, active=True):
    row = db.execute("SELECT * FROM attempts WHERE id=? AND instance=?", (aid, instance)).fetchone()
    require(row and (not active or not row["archived"]), "Unknown, mismatched or archived attempt")
    return row


def progress(db, aid, defs):
    rows = db.execute("""
        SELECT sid, state FROM events WHERE id IN (
            SELECT MAX(id) FROM events WHERE attempt=? GROUP BY sid
        )
    """, (aid,))
    states = dict(rows)
    require(states.keys() == defs.keys(), "Unknown or incomplete attempt")
    return [
        {"scenario": sid, "title": spec["title"], "state": states[sid],
         "points": 0, "maximum": spec["maximum_points"], "feedback": ""}
        for sid, spec in defs.items()
    ]
