import json
import shutil
import tempfile
import unittest
from pathlib import Path

from . import assessment as a


class Assessment(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out=Path(tmp.name)
        self.db=a.connect(self.out)
        self.addCleanup(self.db.close)
        with self.db:
            a.create(self.db,"Lab")
            self.aid=a.start(self.db,"Lab","Student")
        self.row=a.attempt(self.db,"Lab",self.aid)
        self.defs=a.specs(self.db,"Lab")
        self.spec=self.defs["S04"]
        self.payload=dict(attempt=self.aid,instance="Lab",scenario="S04",nonce=self.row["nonce"],
                          answers={k:"synthetic evidence" for k in a.FIELDS})

    def test_definitions(self):
        self.assertEqual(len(self.defs), 8)
        self.assertEqual(sum(spec["maximum_points"] for spec in self.defs.values()), 800)
        files = self.out / "specs"
        shutil.copytree(a.HERE / "scenarios", files)
        for key, value in (("id", "S01"), ("objective", ""), ("maximum_points", 1)):
            with self.subTest(field=key):
                (files / "S04.json").write_text(json.dumps(self.spec | {key: value}))
                with self.assertRaises(ValueError):
                    a.definitions(files)

    @unittest.skipUnless((a.ROOT / "target/portal/test_portal.py").is_file(), "Requires target/portal/test_portal.py")
    def test_all_controls(self):
        from .fixtures import evaluate

        for sid in a.IDS:
            with self.subTest(scenario=sid):
                result, observed = evaluate(sid)
                self.assertEqual(result, "PASS", observed)
                if sid == "S04":
                    self.assertEqual(observed["unauthorized_records"], 0)

    def test_scoring(self):
        a.submit(self.db,self.row,self.payload)
        for invalid in [[-1,0,0,0,0],[20,30,25,15,11]]:
            with self.assertRaises(ValueError):
                a.review(self.db,self.aid,self.spec,invalid,"reason","completed")
        a.review(self.db,self.aid,self.spec,[15,20,20,10,5],"draft","completed")
        self.assertEqual(a.latest(self.db,self.aid,"S04")["points"],70)
        with self.assertRaises(ValueError):
            a.submit(self.db,self.row,self.payload)
        with self.assertRaises(ValueError):
            a.review(self.db,self.aid,self.spec,[0]*5,"duplicate","completed")
        a.review(self.db,self.aid,self.spec,[20,30,25,15,10],"corrected","completed",True)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],2)
        self.assertEqual(sum(r["points"] for r in a.progress(self.db,self.aid,self.defs)),100)

    def test_scope_and_receipts(self):
        a.create(self.db,"Other")
        markers=[]
        for instance,student in [("Lab","Student"),("Lab","Student"),("Lab","Second"),("Other","Student")]:
            aid=a.start(self.db,instance,student)
            row=a.attempt(self.db,instance,aid)
            with self.assertRaises(ValueError):
                a.submit(self.db,row,self.payload)
            a.submit(self.db,row,self.payload|dict(instance=instance,attempt=aid,nonce=row["nonce"]))
            a.review(self.db,aid,self.spec,[10]*5,"valid","completed")
            marker=self.db.execute("SELECT marker FROM receipts WHERE attempt=?",(aid,)).fetchone()[0]
            markers.append(marker)
            for _ in range(2):
                a.verify(self.db,aid,"S04",marker)
            self.assertEqual(a.latest(self.db,aid,"S04")["points"],50)
            with self.assertRaises(ValueError):
                a.verify(self.db,aid,"S04","invalid")
        self.assertEqual(len(set(markers)),4)
        with self.assertRaises(ValueError):
            a.verify(self.db,aid,"S04",markers[0])
        with self.assertRaises(ValueError):
            a.attempt(self.db,"Other",self.aid)

    def test_resubmission(self):
        a.submit(self.db, self.row, self.payload)
        a.review(self.db, self.aid, self.spec, [0] * 5, "Add detail", "needs_review")
        self.payload["answers"]["observation"] = "Updated evidence"
        a.submit(self.db, self.row, self.payload)
        current = a.progress(self.db, self.aid, self.defs)[3]
        self.assertEqual(current["state"], "evidence_submitted")
        self.assertEqual(current["points"], 0)
        self.assertEqual(current["feedback"], "")
