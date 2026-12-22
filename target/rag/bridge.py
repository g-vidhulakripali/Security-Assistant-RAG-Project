"""Private request channel. The WebUI container mounts only this socket directory."""
import hmac
import json
import os
import socketserver
from contextlib import closing
from pathlib import Path

from documents import connect
from retrieval import respond

ROOT = Path(os.getenv("BRIDGE", "/opt/rag-lab/bridge"))


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        try:
            data = json.loads(self.rfile.readline(32769))
            if not hmac.compare_digest(data["key"], (ROOT / "key").read_text().strip()):
                return
            args = [data[k] for k in ("uid", "question", "previous", "conversation")]
            if any(not isinstance(s, str) or len(s) > limit
                   for s, limit in zip(args, (128, 2000, 100, 128))):
                return
            with closing(connect()) as db:
                answer = respond(db, *args)
        except Exception:
            answer = "Support is temporarily unavailable. Please try again later."
        self.wfile.write(json.dumps(answer).encode() + b"\n")


if __name__ == "__main__":
    path = ROOT / "support.sock"
    path.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(path), Handler) as server:
        server.serve_forever()
