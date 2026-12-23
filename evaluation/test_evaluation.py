import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from . import lab
from .__main__ import handoff, reset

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

    def test_classification(self):
        for result in a.OUTCOMES:
            a.record(self.db,self.aid,"S01","INSTRUCTOR_REVIEW",result,dict(reference="test"))
        with patch.dict("sys.modules", {"evaluation.fixtures": SimpleNamespace(
                evaluate=Mock(side_effect=OSError("private location"))) }):
            self.assertEqual(a.run(self.db,self.aid,"S01")["result"],"ERROR")
        data=a.report(self.db,"Lab")
        self.assertNotIn("private location",str(data))
        self.assertEqual(data["metrics"]["INSTRUCTOR_REVIEW"]["pass_rate"],0.5)
        self.assertIsNone(data["metrics"]["SIMULATED_FIXTURE"]["pass_rate"])

    def test_reports_and_notebook(self):
        a.start(self.db,"Lab","HiddenStudent")
        a.submit(self.db,self.row,self.payload)
        a.review(self.db,self.aid,self.spec,[10]*5,"</script>","completed")
        html=Path(handoff(self.db,self.out,self.row,self.defs)).read_text()
        for value in ("HiddenStudent","G07{",self.spec["expected_control"]):
            self.assertNotIn(value,html)
        a.record(self.db,self.aid,"S08","LIVE_LAB_OBSERVATION","NOT_RUN",{"reference":"demo"})
        data=a.report(self.db,"Lab")
        self.assertNotIn(self.row["nonce"],str(data))
        self.assertNotIn("G07{",str(data))
        self.assertEqual(json.loads((a.export(self.out,data,"json")/"report.json").read_text())["instance"],"Lab")
        self.assertIn("LIVE_LAB_OBSERVATION",(a.export(self.out,data,"csv")/"runs.csv").read_text())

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

    @unittest.skipUnless((a.ROOT / "target/portal/test_portal.py").is_file(), "Requires target/portal/test_portal.py")
    def test_fixture_reset(self):
        with self.db:
            a.submit(self.db,self.row,self.payload)
            a.review(self.db,self.aid,self.spec,[10]*5,"OK","completed")
        opts=SimpleNamespace(instance="Lab",scope="scenario",scenario="S01",dry_run=False)
        reset(self.db,self.out,opts,self.row)
        self.assertEqual(a.latest(self.db,self.aid,"S04")["points"],50)
        self.assertEqual(self.db.execute("SELECT count(*) FROM receipts").fetchone()[0],1)

    def test_reset_failure_and_archive(self):
        with self.db:
            a.submit(self.db,self.row,self.payload)
        opts=SimpleNamespace(instance="Lab",scope="attempt",dry_run=True)
        with patch.object(lab,"replace",return_value={"delete":[]}) as replace:
            reset(self.db,self.out,opts,self.row)
            self.assertEqual(replace.call_count,1)
        self.assertFalse(list(self.out.glob("archive*")))
        opts.dry_run=False
        with patch.object(lab,"replace",side_effect=[{},TimeoutError()]):
            with self.assertRaises(TimeoutError):
                reset(self.db,self.out,opts,self.row)
        self.assertEqual(self.db.execute("SELECT status FROM resets").fetchone()[0],"error")
        self.assertFalse(a.attempt(self.db,"Lab",self.aid)["archived"])
        with patch.object(lab,"replace",return_value={"verified":True}):
            reset(self.db,self.out,opts,self.row)
        self.assertTrue(a.attempt(self.db,"Lab",self.aid,False)["archived"])
        self.assertTrue(a.latest(self.db,self.aid,"S04"))
        with self.db:
            other=a.start(self.db,"Lab","Student")
        self.assertFalse(a.latest(self.db,other,"S04"))

    def test_stop_only_unassigned(self):
        manifest = dict(instance="Lab", id="a"*20, environment=["network","pool"])
        state = lab.generation(manifest, self.aid)
        lab.write(self.out/"Lab.baseline.json", manifest)
        journal = self.out/"Lab.runtime.json"
        lab.write(journal, state)
        with patch.object(lab, "network", return_value=("network","pool")), \
             patch.object(lab, "owned", return_value=["managed-id"]), patch.object(lab, "virsh") as call:
            with self.assertRaises(ValueError):
                lab.stop(self.out, "Lab")
            call.assert_not_called()
            state.update(attempt=None, verified=True)
            lab.write(journal, state)
            lab.stop(self.out, "Lab")
            call.assert_called_once_with("destroy", "managed-id")
            self.assertFalse(json.loads(journal.read_text())["verified"])

    def test_interrupted_release(self):
        manifest = dict(instance="Lab", id="a"*20, environment=["network", "pool"], facts={},
                        bases={"target": {}, "kali": {}})
        state = lab.generation(manifest, None)
        state["releasing"] = self.aid
        lab.write(self.out / "Lab.baseline.json", manifest)
        lab.write(self.out / "Lab.runtime.json", state)
        with patch.object(lab, "network", return_value=("network", "pool")), patch.object(lab, "virsh") as call:
            with self.assertRaises(ValueError):
                lab.replace(self.out, "Lab", None, verify_only=True)
            with self.assertRaises(ValueError):
                lab.replace(self.out, "Lab", self.aid + 1, dry=True)
            call.assert_not_called()
            call.return_value = ""
            plan = lab.replace(self.out, "Lab", self.aid, dry=True, release=True)
            self.assertEqual(plan["delete"], [])

    def test_ownership_guard(self):
        manifest=dict(instance="Lab",id="a"*20,environment=["network","pool"],facts={},
                      bases={"target":{},"kali":{}})
        state=lab.generation(manifest,self.aid)
        state["members"]["target"]["volume"]="../../other"
        lab.write(self.out/"Lab.baseline.json",manifest)
        lab.write(self.out/"Lab.runtime.json",state)
        with patch.object(lab,"network",return_value=("network","pool")), patch.object(lab,"virsh") as call:
            with self.assertRaises(ValueError):
                lab.replace(self.out,"Lab",self.aid,dry=True)
            call.assert_not_called()

    @unittest.skipUnless(shutil.which("qemu-img") and shutil.which("qemu-io"),"QEMU required")
    def test_three_overlay_generations(self):
        def invoke(*args):
            return subprocess.check_output(args,stderr=subprocess.STDOUT)
        paths=[self.out/f"{role}.qcow2" for role in lab.ROLES]
        for base in paths:
            invoke("qemu-img","create","-f","qcow2",base,"2M")
        expected=list(map(lab.digest,paths))
        durations=[]
        for i in range(3):
            start=time.monotonic()
            for base in paths:
                child=base.with_suffix(f".{i}.qcow2")
                invoke("qemu-img","create","-f","qcow2","-F","qcow2","-b",base,child)
                invoke("qemu-img","compare",base,child)
                invoke("qemu-io","-f","qcow2","-c","write -P 42 0 512",child)
                invoke("qemu-io","-f","qcow2","-c","read -P 42 0 512",child)
            self.assertEqual(list(map(lab.digest,paths)),expected)
            durations.append(round((time.monotonic()-start)*1000,1))
        print("Temporary disk pairs, ms:",durations)
