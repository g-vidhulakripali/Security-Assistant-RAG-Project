import json
import os
import sqlite3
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
