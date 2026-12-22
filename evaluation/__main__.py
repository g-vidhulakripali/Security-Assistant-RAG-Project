import argparse
import fcntl
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

from . import assessment as a
from . import lab


def arguments():
    parser = argparse.ArgumentParser(description="Manage G07 evaluation sessions")
    parser.add_argument("--out", type=Path, default=os.getenv("G07_OUTPUT", "~/.local/state/g07"))
    parser.add_argument("--instance", default=os.getenv("G07_INSTANCE", "G07-001"))
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("list", help="List evaluation instances")
    commands.add_parser("preflight", help="Check that the instance and lab network are unused")
    baseline = commands.add_parser("baseline", help="Prepare and verify the lab VM pair")
    mode = baseline.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fresh-build", action="store_true")
    mode.add_argument("--resume", action="store_true")
    assign = commands.add_parser("assign", help="Give an attempt a fresh pair of VMs")
    assign.add_argument("attempt", type=int)
    commands.add_parser("verify-reset", help="Verify the current VM pair against its baseline")
    restore = commands.add_parser("reset", help="Reset a scenario or release a lab assignment")
    restore.add_argument("attempt", type=int)
    restore.add_argument("scope", choices=("scenario", "attempt", "full"))
    restore.add_argument("--scenario", choices=a.IDS)
    restore.add_argument("--dry-run", action="store_true")
    commands.add_parser("stop", help="Stop an unassigned pair of lab VMs")
    create = commands.add_parser("create", help="Create an instance with the current scenarios")
    create.add_argument("--course", default="G07")
    start = commands.add_parser("start", help="Start a new student attempt")
    start.add_argument("student")
    commands.add_parser("status", help="List attempts for this instance")
    commands.add_parser("results", help="Show scores and evaluation results")
    export = commands.add_parser("export", help="Save the evaluation report")
    export.add_argument("--format", choices=("json", "csv"), default="json")
    run = commands.add_parser("run", help="Run isolated scenario checks")
    run.add_argument("attempt", type=int)
    run.add_argument("--scenario", choices=a.IDS)
    run.add_argument("--repeat", type=int, default=1)
    observe = commands.add_parser("observe", help="Record a reference to external evidence")
    observe.add_argument("attempt", type=int)
    observe.add_argument("scenario", choices=a.IDS)
    observe.add_argument("mode", choices=[m for m in a.MODES if m != "SIMULATED_FIXTURE"])
    observe.add_argument("result", choices=a.OUTCOMES)
    observe.add_argument("reference")
    for name in ("receipt", "verify"):
        command = commands.add_parser(name)
        command.add_argument("attempt", type=int)
        command.add_argument("scenario", choices=a.IDS)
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


def archive(db,out,row):
    a.require(not db.in_transaction, "Commit pending changes before archiving")
    path=out/("archive-"+secrets.token_hex(8)+".db")
    with closing(sqlite3.connect(path)) as copy:
        copy.row_factory = sqlite3.Row
        db.backup(copy)
        a.require(copy.execute("PRAGMA integrity_check").fetchone()[0]=="ok","Archive integrity")
        a.attempt(copy,row["instance"],row["id"],False)
    return path.name


def reset(db,out,opts,row):
    instance,aid,scope=opts.instance,row["id"],opts.scope
    if scope=="scenario":
        a.require(opts.scenario,"Specify --scenario")
        if opts.dry_run:
            return dict(recreate=opts.scenario,preserved="all submissions and scores")
    else:
        plan=lab.replace(out,instance,aid,dry=True,release=True)
        if opts.dry_run:
            return plan
    started=time.monotonic()
    backup=archive(db,out,row)
    with db:
        rid=db.execute("""INSERT INTO resets(instance,attempt,scope,status,details)
            VALUES(?,?,?,'started',?)""",(instance,aid,scope,backup)).lastrowid
    try:
        if scope=="scenario":
            from .fixtures import isolated
            with isolated() as f:
                a.require(len(f.before[0])==15,"Fixture restoration")
            result=dict(scenario=opts.scenario,fixture="fresh disposable seed",archive=backup)
            a.event(db,aid,opts.scenario,"reset")
            previous=a.latest(db,aid,opts.scenario)
            a.event(db,aid,opts.scenario,(previous["outcome"] or "evidence_submitted") if previous else "prepared")
        else:
            result=lab.replace(out,instance,aid,release=True)
            result["archive"]=backup
            db.execute("UPDATE attempts SET archived=CURRENT_TIMESTAMP WHERE id=?",(aid,))
            for sid in a.IDS:
                a.event(db,aid,sid,"archived")
        duration=round((time.monotonic()-started)*1000,3)
        db.execute("""UPDATE resets SET status='verified',details=?,duration_ms=? WHERE id=?""",
                   (json.dumps(result),duration,rid))
        db.commit()
        return dict(result,reset_ms=duration)
    except Exception:
        db.rollback()
        with db:
            db.execute("UPDATE resets SET status='error' WHERE id=?",(rid,))
        raise


def execute(db, opts):
    if opts.cmd == "list":
        rows = db.execute("SELECT id, course, created FROM instances ORDER BY id")
        return [dict(row) for row in rows]

    instance = a.identifier(opts.instance)
    if opts.cmd == "preflight":
        a.definitions()
        existing = db.execute("SELECT 1 FROM instances WHERE id=?", (instance,)).fetchone()
        a.require(not existing, "Instance already exists")
        lab.preflight()
        return "Preflight passed"
    if opts.cmd == "create":
        a.create(db, instance, opts.course)
        return {"instance": instance}
    if opts.cmd == "start":
        return {"attempt": a.start(db, instance, opts.student)}

    scenarios = a.specs(db, instance)
    out = a.private(opts.out)
    baseline = out / f"{instance}.baseline.json"
    if opts.cmd == "baseline":
        if opts.fresh_build:
            lab.capture(out, instance)
        else:
            a.require("facts" not in json.loads(baseline.read_text()), "Baseline already verified")
        return lab.replace(out, instance, None, initial=True)
    if opts.cmd == "verify-reset":
        state = json.loads((out / f"{instance}.runtime.json").read_text())
        return lab.replace(out, instance, state["attempt"], verify_only=True)
    if opts.cmd == "stop":
        return lab.stop(out, instance)
    if opts.cmd in ("results", "export", "status"):
        report = a.report(db, instance)
        if baseline.exists():
            report["baseline"] = json.loads(baseline.read_text())
        if opts.cmd == "results":
            return report
        if opts.cmd == "export":
            return str(a.export(out, report, opts.format))
        rows = db.execute("""
            SELECT id, student, number, created, archived
            FROM attempts WHERE instance=? ORDER BY id
        """, (instance,))
        return {"instance": instance, "baseline": "facts" in report.get("baseline", {}),
                "attempts": [dict(row) for row in rows], "metrics": report["metrics"]}
    aid = opts.attempt
    row = a.attempt(db, instance, aid, active=opts.cmd not in ("inspect", "handoff", "receipt", "verify"))
    if opts.cmd == "run":
        a.require(1 <= opts.repeat <= 100, "Use 1 to 100 repetitions")
        results = []
        for _ in range(opts.repeat):
            for sid in ([opts.scenario] if opts.scenario else a.IDS):
                with db:
                    results.append(a.run(db, aid, sid))
        return results
    if opts.cmd == "observe":
        reference = a.identifier(opts.reference)
        return a.record(db, aid, opts.scenario, opts.mode, opts.result, {"reference": reference})
    if opts.cmd == "receipt":
        receipt = db.execute("SELECT marker FROM receipts WHERE attempt=? AND sid=?",
                             (aid, opts.scenario)).fetchone()
        a.require(receipt and a.latest(db, aid, opts.scenario)["outcome"] == "completed",
                  "No validated receipt")
        return receipt[0]
    if opts.cmd == "verify":
        a.verify(db, aid, opts.scenario, opts.marker)
        return "Verified"
    if opts.cmd == "reset":
        a.require(opts.scope == "scenario" or not opts.scenario, "--scenario requires scenario scope")
        return reset(db, out, opts, row)
    if opts.cmd == "assign":
        state = json.loads((out / f"{instance}.runtime.json").read_text())
        retry = not state["verified"] and state["attempt"] == aid
        a.require(state["attempt"] is None or retry, "End the active attempt before assigning")
        return lab.replace(out, instance, aid)
    if opts.cmd == "handoff":
        return handoff(db, out, row, scenarios)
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
    if opts.cmd == "verify":
        opts.marker = sys.stdin.readline(256).strip()
    out = a.private(opts.out)
    with (out / ".operator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(a.connect(out)) as db, db:
            result = execute(db, opts)
    print(result if isinstance(result, str) else json.dumps(result, indent=2))
    if opts.cmd == "run":
        if any(row["result"] == "ERROR" for row in result):
            return 2
        return int(any(row["result"] == "FAIL" for row in result))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, ImportError, sqlite3.Error, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Assessment stopped: {exc}")
