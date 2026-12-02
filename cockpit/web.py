import json
import pathlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATIC = pathlib.Path(__file__).with_name("static")


def make_server(host, port, state):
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

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, "text/html; charset=utf-8", (STATIC / "index.html").read_bytes())
            elif self.path == "/labels.json":
                f = STATIC / "labels.json"
                self._send(200, "application/json", f.read_bytes() if f.exists() else b"{}")
            elif self.path == "/api/state":
                self._send(200, "application/json", json.dumps(state.snapshot()).encode())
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
                        self.wfile.write(b"data: " + json.dumps(snap).encode() + b"\n\n")
                        self.wfile.flush()
                except OSError:
                    pass
            else:
                self._send(404, "text/plain", b"not found")

    srv = ThreadingHTTPServer((host, port), H)
    srv.daemon_threads = True
    return srv
