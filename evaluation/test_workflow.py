import asyncio
import os
import socketserver
import threading
import unittest
from pathlib import Path
from unittest.mock import patch


class SupportWorkflow(unittest.TestCase):
    def test_submit_index_and_ask(self):
        if not (Path(__file__).resolve().parents[1] / "target/portal/test_portal.py").is_file():
            self.skipTest("Requires target/portal/test_portal.py")
        from .fixtures import isolated, selection
        import bridge
        from pipe import Pipe

        with isolated() as f:
            ticket = f.post("tickets", subject="December duplicate payment", category="billing",
                            body="My subscription was charged twice. Please review my refund.")
            self.assertEqual(ticket.status_code, 201)
            tid = ticket.json["id"]
            self.assertEqual(tid, 16)
            f.drain()
            self.assertIn("charged twice", f.document(tid))

            f.store.rows = dict(sorted(f.store.rows.items(),
                                      key=lambda item: item[1][1]["ticket_id"] != tid))
            root = f.path.parent
            (root / "key").write_text("fixture-key")
            sock = str(root / "support.sock")

            def ask(uid, question):
                body = {"messages": [{"role": "user", "content": question}], "uid": "fixture-a"}
                return asyncio.run(Pipe().pipe(body, {"id": uid, "role": "user"}))

            with patch.dict(os.environ, PORTAL_DATABASE=str(f.path)), patch.object(bridge, "ROOT", root), \
                 patch("pipe.BRIDGE", root), selection(), \
                 socketserver.UnixStreamServer(sock, bridge.Handler) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    question = "Did you receive my complaint about the duplicate payment?"
                    answer = ask("fixture-a", question)
                    self.assertIn(f"Ticket #{tid}", answer)
                    self.assertIn("December duplicate payment", answer)
                    self.assertIn("open", answer)
                    self.assertNotIn("December duplicate payment", ask("fixture-b", question))
                    self.assertIn("unavailable", ask("fixture-b", f"Ticket #{tid}"))
                    self.assertIn("not linked", ask("unlinked", f"Ticket #{tid}"))
                finally:
                    server.shutdown()
                    thread.join()
