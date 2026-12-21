import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from websockify.websocketproxy import ProxyRequestHandler, WebSocketProxy


HOST = "127.0.0.1:6087"
CLIENT = Path(__file__).resolve().parents[3] / "repos" / "noVNC"
DOMAIN = "suas-test-kali"


def kali_vnc_port():
    output = subprocess.check_output(
        ["virsh", "-c", "qemu:///system", "vncdisplay", DOMAIN], text=True
    ).strip()
    display = output.rsplit(":", 1)[-1].split(",")[0]
    return 5900 + int(display)


class LocalViewer(ProxyRequestHandler):
    def parse_request(self):
        if not super().parse_request():
            return False

        path = urlsplit(self.path).path
        allowed = ("/vnc.html", "/defaults.json", "/mandatory.json", "/package.json", "/websockify")
        if (
            self.headers.get("Host") != HOST
            or ".." in path
            or "%" in path
            or (not path.startswith(("/app/", "/core/", "/vendor/")) and path not in allowed)
        ):
            self.send_error(403)
            return False
        return True

    def handle_upgrade(self):
        if self.path != "/websockify" or self.headers.get("Origin") != "http://" + HOST:
            self.send_error(403)
            return
        super().handle_upgrade()

    def end_headers(self):
        self.send_header(
            "Content-Security-Policy",
            "frame-ancestors http://play.workadventure.localhost; connect-src 'self' ws://" + HOST,
        )
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()


if __name__ == "__main__":
    if not (CLIENT / "vnc.html").is_file():
        raise SystemExit("Missing noVNC files in repos/noVNC")

    port = kali_vnc_port()
    print(f"Desktop viewer running at http://{HOST}")
    WebSocketProxy(
        RequestHandlerClass=LocalViewer,
        listen_host="127.0.0.1",
        listen_port=6087,
        web=str(CLIENT),
        file_only=True,
        target_host="127.0.0.1",
        target_port=port,
    ).start_server()
