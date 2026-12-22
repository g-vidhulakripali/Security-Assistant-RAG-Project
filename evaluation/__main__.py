import argparse
import fcntl
import json
import os
import secrets
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from . import assessment as a


def arguments():
    parser = argparse.ArgumentParser(description="Manage G07 evaluation sessions")
    parser.add_argument("--out", type=Path, default=os.getenv("G07_OUTPUT", "~/.local/state/g07"))
    parser.add_argument("--instance", default=os.getenv("G07_INSTANCE", "G07-001"))
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("list", help="List evaluation instances")
    create = commands.add_parser("create", help="Create an instance with the current scenarios")
    create.add_argument("--course", default="G07")
    start = commands.add_parser("start", help="Start a new student attempt")
    start.add_argument("student")
    commands.add_parser("status", help="List attempts for this instance")
    inspect = commands.add_parser("inspect", help="Show progress for one attempt")
    inspect.add_argument("attempt", type=int)
    notebook = commands.add_parser("handoff", help="Create an offline student notebook")
    notebook.add_argument("attempt", type=int)
    submit = commands.add_parser("submit", help="Record a JSON evidence submission")
    submit.add_argument("attempt", type=int)
    submit.add_argument("file", type=Path)
    review = commands.add_parser("review", help="Score the latest submission")
    review.add_argument("attempt", type=int)
    review.add_argument("scenario", choices=a.IDS)
    review.add_argument("scores", type=int, nargs=len(a.FIELDS), help=", ".join(a.FIELDS))
    review.add_argument("--feedback", required=True)
    review.add_argument("--outcome", choices=("completed", "needs_review", "inconclusive"), default="completed")
    review.add_argument("--adjust", action="store_true")
    return parser.parse_args()


def handoff(db, out, row, defs):
    data = {key: row[key] for key in ("instance", "student", "nonce")}
    data["attempt"] = row["id"]
    data["course"] = db.execute(
        "SELECT course FROM instances WHERE id=?", (row["instance"],)
    ).fetchone()[0]
    data["rows"] = a.progress(db, row["id"], defs)
    for item in data["rows"]:
        spec = defs[item["scenario"]]
        for field in ("activity", "objective", "rubric"):
            item[field] = spec[field]

    template = (a.HERE / "student.html").read_text(encoding="utf-8")
    payload = json.dumps(data).replace("<", "\\u003c")
    path = out / f"notebook-{row['id']}-{secrets.token_hex(4)}.html"
    with path.open("x", encoding="utf-8") as file:
        file.write(template.replace("__STUDENT_DATA__", payload))
    return str(path)


def execute(db, opts):
    if opts.cmd == "list":
        rows = db.execute("SELECT id, course, created FROM instances ORDER BY id")
        return [dict(row) for row in rows]

    instance = a.identifier(opts.instance)
    if opts.cmd == "create":
        a.create(db, instance, opts.course)
        return {"instance": instance}
    if opts.cmd == "start":
        return {"attempt": a.start(db, instance, opts.student)}

    scenarios = a.specs(db, instance)
    if opts.cmd == "status":
        rows = db.execute("""
            SELECT id, student, number, created, archived
            FROM attempts WHERE instance=? ORDER BY id
        """, (instance,))
        return {"instance": instance, "attempts": [dict(row) for row in rows]}
    aid = opts.attempt
    row = a.attempt(db, instance, aid, active=opts.cmd not in ("inspect", "handoff"))
    if opts.cmd == "handoff":
        return handoff(db, a.private(opts.out), row, scenarios)
    if opts.cmd == "submit":
        a.require(opts.file.stat().st_size <= 65536, "Submission too large")
        a.submit(db, row, json.loads(opts.file.read_text(encoding="utf-8")))
        return {"attempt": aid, "state": "evidence_submitted"}
    if opts.cmd == "review":
        a.review(db, aid, scenarios[opts.scenario], opts.scores, opts.feedback, opts.outcome, opts.adjust)
        return {"points": a.latest(db, aid, opts.scenario)["points"]}
    if opts.cmd == "inspect":
        submissions = db.execute("SELECT * FROM evidence WHERE attempt=? ORDER BY id", (aid,))
        history = db.execute("""
            SELECT e.sid, r.* FROM reviews r JOIN evidence e ON e.id=r.evidence_id
            WHERE e.attempt=? ORDER BY r.id
        """, (aid,))
        return {"progress": a.progress(db, aid, scenarios),
                "submissions": [dict(item) for item in submissions],
                "history": [dict(item) for item in history]}


def main():
    opts = arguments()
    out = a.private(opts.out)
    with (out / ".operator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(a.connect(out)) as db, db:
            result = execute(db, opts)
    print(result if isinstance(result, str) else json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, sqlite3.Error, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Assessment stopped: {exc}")
