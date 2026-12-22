import os
import sqlite3
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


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
