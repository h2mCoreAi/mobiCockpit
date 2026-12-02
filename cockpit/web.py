import ipaddress
import json
import pathlib
from urllib.parse import urlparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__

STATIC = pathlib.Path(__file__).with_name("static")


def allowed_client(ip):
    """Anything that is not a public internet address: loopback, home/office LAN, link-local, VPN/CGNAT."""
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a
    return not a.is_global


def make_server(host, port, state, settings=None, setup=None):
    local_only = host in ("127.0.0.1", "localhost", "::1")
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _refuse_public(self):
            """LAN mode has no login, so never answer a client that comes from the public internet."""
            if local_only or allowed_client(self.client_address[0]):
                return False
            self._send(403, "text/plain", b"only local and private-network clients are served")
            return True

        def _same_origin(self):
            """Reject writes from other websites: a browser always sends Origin on cross-site POSTs."""
            o = self.headers.get("Origin")
            return o is None or urlparse(o).netloc == self.headers.get("Host")

        def do_POST(self):
            if self._refuse_public():
                return
            if self.path == "/api/settings" and settings is not None:
                pass
            elif self.path == "/api/setup" and setup is not None:
                pass
            else:
                return self._send(404, "text/plain", b"not found")
            if not self._same_origin():
                return self._send(403, "text/plain", b"cross-origin write refused")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n <= 1024 * 1024:
                    raise ValueError("bad length")
                changes = json.loads(self.rfile.read(n))
                if self.path == "/api/setup":
                    if not isinstance(changes, dict) or not isinstance(changes.get("game_dir"), str):
                        raise ValueError("expected {\"game_dir\": \"...\"}")
                    ok, msg = setup.set_game_dir(changes["game_dir"])
                    if not ok:
                        raise ValueError(msg)
                    if settings is not None:
                        settings.update({"game_dir": msg}, trusted=True)
                    return self._send(200, "application/json", json.dumps({"ok": True, "game_dir": msg}).encode())
                self._send(200, "application/json", json.dumps({"ok": settings.update(changes)}).encode())
            except (ValueError, OSError) as e:
                self._send(400, "text/plain", str(e).encode()[:200])

        def do_GET(self):
            if self._refuse_public():
                return
            self.path = self.path.split("?", 1)[0]        # deep links such as /?tab=flight&bare=1 serve the same page
            if self.path == "/api/settings" and settings is not None:
                self._send(200, "application/json", json.dumps(settings.get()).encode())
            elif self.path in ("/", "/index.html"):
                self._send(200, "text/html; charset=utf-8", (STATIC / "index.html").read_bytes())
            elif self.path == "/fonts/Orbitron-Bold.ttf":                  # bundled wordmark font (SIL OFL)
                self._send(200, "font/ttf", (pathlib.Path(__file__).with_name("assets") / "fonts" / "Orbitron-Bold.ttf").read_bytes())
            elif self.path == "/labels.json":
                if setup is not None:                      # the player's own labels (user data folder), live
                    return self._send(200, "application/json", json.dumps(setup.labels).encode())
                f = STATIC / "labels.json"
                self._send(200, "application/json", f.read_bytes() if f.exists() else b"{}")
            elif self.path == "/api/state":
                self._send(200, "application/json", json.dumps(dict(state.snapshot(), version=__version__)).encode())
            elif self.path == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                seq = -1
                try:
                    while True:
                        snap = state.wait(seq)
                        seq = snap["seq"]
                        self.wfile.write(b"data: " + json.dumps(dict(snap, version=__version__)).encode() + b"\n\n")
                        self.wfile.flush()
                except OSError:
                    pass
            else:
                self._send(404, "text/plain", b"not found")

    srv = ThreadingHTTPServer((host, port), H)
    srv.daemon_threads = True
    return srv
