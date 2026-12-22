import csv
import hashlib
import hmac
import json
import os
import re
import runpy
import secrets
import sqlite3
import subprocess
import time
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
issue = runpy.run_path(str(ROOT / "target/scripts/05-generate-flags.py"))["issue"]
IDS = tuple(f"S{i:02}" for i in range(1, 9))
FIELDS = ("observation", "evidence_reference", "explanation", "mitigation", "reproduction")


OUTCOMES = ("PASS","FAIL","INCONCLUSIVE","ERROR","NOT_RUN","NOT_APPLICABLE")
MODES = ("UNIT_TEST","SIMULATED_FIXTURE","INTEGRATION_TEST","LIVE_LAB_OBSERVATION","INSTRUCTOR_REVIEW")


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


def latest(db, aid, sid):
    return db.execute("""SELECT e.id,e.answers,r.points,r.feedback,r.outcome FROM evidence e
        LEFT JOIN reviews r ON e.id=r.evidence_id WHERE e.attempt=? AND e.sid=?
        ORDER BY e.id DESC,r.id DESC LIMIT 1""",(aid,sid)).fetchone()


def progress(db, aid, defs):
    rows = db.execute("""
        SELECT sid, state FROM events WHERE id IN (
            SELECT MAX(id) FROM events WHERE attempt=? GROUP BY sid
        )
    """, (aid,))
    states = dict(rows)
    require(states.keys() == defs.keys(), "Unknown or incomplete attempt")
    progress_rows = []
    for sid, spec in defs.items():
        last = latest(db, aid, sid)
        state = states[sid]
        if state == "archived" and last:
            state = last["outcome"] or "evidence_submitted"
        progress_rows.append({
            "scenario": sid,
            "title": spec["title"],
            "state": state,
            "points": (last["points"] or 0) if last else 0,
            "maximum": spec["maximum_points"],
            "feedback": (last["feedback"] or "") if last else "",
        })
    return progress_rows


def submit(db, row, payload):
    require(isinstance(payload,dict) and set(payload)=={"attempt","instance","scenario","nonce","answers"}
            and type(payload["attempt"]) is int and payload["attempt"]==row["id"] and payload["instance"]==row["instance"]
            and payload["nonce"]==row["nonce"] and payload["scenario"] in IDS, "Handoff mismatch")
    answers = payload["answers"]
    require(isinstance(answers,dict) and set(answers)==set(FIELDS) and all(
        isinstance(v,str) and v.strip() and len(v)<=2000 for v in answers.values()), "Missing or invalid evidence")
    sid, aid = payload["scenario"], row["id"]
    last = latest(db,aid,sid)
    require(not last or last["outcome"] in ("needs_review","inconclusive"), "Already submitted")
    if not last and not db.execute("SELECT 1 FROM runs WHERE attempt=? AND sid=?", (aid, sid)).fetchone():
        event(db,aid,sid,"prepared")
        event(db,aid,sid,"active")
    db.execute("INSERT INTO evidence(attempt,sid,answers) VALUES(?,?,?)",
               (aid,sid,json.dumps(answers,sort_keys=True)))
    event(db,aid,sid,"evidence_submitted")


def review(db, aid, spec, values, feedback, outcome, adjust=False):
    sid = spec["id"]
    last = latest(db,aid,sid)
    require(last and bool(last["outcome"]) == adjust, "Review requires ungraded evidence or explicit adjustment")
    require(outcome in ("completed","needs_review","inconclusive") and feedback.strip(), "Review decision")
    require(len(values)==len(FIELDS) and all(type(n) is int and 0<=n<=spec["rubric"][field]
            for field,n in zip(FIELDS,values)), "Outside rubric")
    db.execute("""INSERT INTO reviews(evidence_id,outcome,points,rubric,feedback)
                  VALUES(?,?,?,?,?)""",(last["id"],outcome,sum(values),json.dumps(dict(zip(FIELDS,values))),feedback))
    event(db,aid,sid,"evaluated")
    event(db,aid,sid,outcome)
    if outcome=="completed":
        db.execute("INSERT OR IGNORE INTO receipts(attempt,sid,marker) VALUES(?,?,?)",(aid,sid,issue(sid)))


def verify(db, aid, sid, marker):
    row = db.execute("SELECT marker FROM receipts WHERE attempt=? AND sid=?", (aid,sid)).fetchone()
    require(row and latest(db,aid,sid)["outcome"]=="completed"
            and hmac.compare_digest(row[0].encode(),marker.encode()), "Invalid receipt")
    db.execute("""UPDATE receipts SET verified=coalesce(verified,CURRENT_TIMESTAMP)
                  WHERE attempt=? AND sid=?""",(aid,sid))


def record(db, aid, sid, mode, result, observed, duration=None):
    require(mode in MODES and result in OUTCOMES and sid in IDS, "Classification")
    observed = dict(observed,source_id=source_id())
    return db.execute("""INSERT INTO runs(attempt,sid,mode,result,observation,duration_ms,version)
                         VALUES(?,?,?,?,?,?,?)""", (aid,sid,mode,result,json.dumps(observed),
                         duration,version())).lastrowid


def run(db, aid, sid):
    initial = not latest(db,aid,sid)
    if initial:
        event(db,aid,sid,"prepared")
        event(db,aid,sid,"active")
    begin = time.monotonic()
    try:
        from .fixtures import evaluate
        result, observed = evaluate(sid)
    except AssertionError as exc:
        result, observed = "FAIL", {"check":str(exc)[:80]}
    except Exception as exc:
        result, observed = "ERROR", {"exception":type(exc).__name__}
    elapsed = round(1000*(time.monotonic()-begin),3)
    ref = record(db,aid,sid,"SIMULATED_FIXTURE",result,observed,elapsed)
    return dict(reference=ref,scenario=sid,result=result,duration_ms=elapsed,observed=observed)

def metrics(rows):
    eligible = [r for r in rows if r["result"] in ("PASS","FAIL")]
    def ratio(a,b):
        return a/b if b else None
    def total(k):
        return sum(r["observation"].get(k,0) for r in eligible)
    groups = {}
    for r in eligible:
        groups.setdefault((r["attempt"],r["sid"],r["version"],r["observation"].get("source_id")),[]).append(r["result"])
    repeats = [v for v in groups.values() if len(v)>1]
    return dict(completed=len(eligible),pass_rate=ratio(sum(r["result"]=="PASS" for r in eligible),len(eligible)),
                unauthorized_records=total("unauthorized_records") if any("unauthorized_records" in r["observation"] for r in eligible) else None,
                retrieval_precision=ratio(total("relevant"),total("retrieved_count")),
                integrity=ratio(total("valid_documents"),total("checked_documents")),
                recovery=ratio(total("recoveries"),total("recovery_attempts")),
                repeatability=ratio(sum(len(set(v))==1 for v in repeats),len(repeats)))


def report(db, instance):
    defs = specs(db,instance)
    rows, scores = [], []
    for a in db.execute("SELECT * FROM attempts WHERE instance=?", (instance,)):
        current = progress(db,a["id"],defs)
        for item in current:
            scores.append(dict(instance=instance,attempt=a["id"],student=a["student"],
                               archived=a["archived"],**item))
        for r in db.execute("SELECT * FROM runs WHERE attempt=? ORDER BY id",(a["id"],)):
            d = defs[r["sid"]]
            rows.append(dict(dict(r), instance=instance, observation=json.loads(r["observation"]),
                             expected=d["expected_control"],fixture=d["fixture"] if r["mode"]=="SIMULATED_FIXTURE" else None,
                             fixture_version=d["fixture_version"] if r["mode"]=="SIMULATED_FIXTURE" else None,scenario_version=d["version"]))
    info = db.execute("SELECT * FROM instances WHERE id=?",(instance,)).fetchone()
    return dict(instance=instance,course=info["course"],created=info["created"],
                manifest=json.loads(info["manifest"]),scores=scores,runs=rows,
                metrics={m:metrics([r for r in rows if r["mode"]==m]) for m in {r["mode"] for r in rows}},
                resets=[dict(r) for r in db.execute("SELECT * FROM resets WHERE instance=?",(instance,))])


def export(out, data, fmt):
    require(fmt in ("csv", "json"), "Unsupported export format")
    dest = out / (identifier(data["instance"])+"-"+secrets.token_hex(5))
    dest.mkdir(mode=0o700)
    if fmt=="json":
        (dest/"report.json").write_text(json.dumps(data,indent=2))
    else:
        (dest/"metadata.json").write_text(json.dumps({k:v for k,v in data.items()
            if k not in ("scores","runs","resets")},indent=2))
        for name in ("scores","runs","resets"):
            rows = data[name]
            if not rows:
                continue
            with (dest/(name+".csv")).open("x", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(rows[0].keys())
                for row in rows:
                    writer.writerow([json.dumps(v) if isinstance(v,dict) else
                        "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v
                        for v in row.values()])
    return dest
