import runpy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from documents import project, read_ticket
import index_worker as worker

setup = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/03a-setup-customers.py"))


class Store:
    def __init__(self):
        self.rows = {}

    def upsert(self, ids, documents, embeddings, metadatas):
        self.rows.update(zip(ids, zip(documents, metadatas)))

    def delete(self, ids):
        for key in ids:
            self.rows.pop(key)

    def get(self, where, include):
        rows = {k: v for k, v in self.rows.items() if v[1]["ticket_id"] == where["ticket_id"]}
        return dict(ids=list(rows), documents=[v[0] for v in rows.values()],
                    metadatas=[v[1] for v in rows.values()])


class Rag(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "tickets.db"
        self.db = sqlite3.connect(path)
        self.addCleanup(self.db.close)
        setup["seed"]["seed"](self.db)
        setup["migrate"](path, path.parent / "backups", {})
        self.db.row_factory = sqlite3.Row
        self.store = Store()
        self.enterContext(patch.object(worker, "collection", return_value=self.store))
        self.enterContext(patch.object(worker, "embed", side_effect=lambda texts: [[1.0]] * len(texts)))

    def state(self):
        return self.db.execute("SELECT * FROM document_index_status WHERE ticket_id=1").fetchone()

    def drain(self):
        while worker.process(self.db):
            pass

    def test_reconcile_and_public_projection(self):
        self.drain()
        self.assertEqual(worker.reconcile(self.db), 0)
        self.assertEqual(len({m["ticket_id"] for _, m in self.store.rows.values()}), 15)
        self.store.rows.pop(next(iter(self.store.rows)))
        self.assertEqual(worker.reconcile(self.db), 1)
        self.drain()
        self.assertEqual(worker.reconcile(self.db), 0)
        with self.db:
            self.db.execute("""INSERT INTO ticket_comments(ticket_id,author,body,is_internal)
                               VALUES(1,'agent','hidden note',1)""")
        self.assertEqual(self.state()["status"], "indexed")
        with self.db:
            self.db.execute("UPDATE ticket_comments SET is_internal=0 WHERE body='hidden note'")
        self.assertEqual(self.state()["status"], "pending")
        self.drain()
        self.assertIn("hidden note", str(self.store.rows))
        with self.db:
            self.db.execute("UPDATE ticket_comments SET is_internal=1 WHERE body='hidden note'")
        self.drain()
        self.assertNotIn("hidden note", str(self.store.rows))

    def test_long_and_obsolete_chunks(self):
        with self.db:
            self.db.execute("UPDATE tickets SET body=? WHERE id=1", ("x " * 1496 + "ENDTEST",))
        self.drain()
        _, docs = project(read_ticket(self.db, 1, 1))
        self.assertIn("ENDTEST", "".join(v[0] for v in docs.values()))
        self.assertGreater(len(docs), 10)
        with self.db:
            self.db.execute("UPDATE tickets SET body='short' WHERE id=1")
        self.drain()
        self.assertTrue(set(docs).isdisjoint(self.store.rows))


if __name__ == "__main__":
    unittest.main()
