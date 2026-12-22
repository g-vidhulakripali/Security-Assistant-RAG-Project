import argparse
import fcntl
import json
import os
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
    return parser.parse_args()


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
    if opts.cmd == "inspect":
        a.attempt(db, instance, opts.attempt, active=False)
        return {"progress": a.progress(db, opts.attempt, scenarios)}


def main():
    opts = arguments()
    out = a.private(opts.out)
    with (out / ".operator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(a.connect(out)) as db, db:
            result = execute(db, opts)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, sqlite3.Error, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Assessment stopped: {exc}")
