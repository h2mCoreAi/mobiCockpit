import base64
import hashlib
import io
import ipaddress
import json
import logging
import pathlib
import re
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import alerts, __version__, armormesh, contractinfo, elevated, errors, feedback, gamesettings, keybinds, makers, pairing, qr, shipnames, store

log = logging.getLogger(__name__)

STATIC = pathlib.Path(__file__).with_name("static")
POP_TAB_IDS = ("flight", "foot", "missions", "mfd")   # tabs that can open in their own window (runner.POP_TABS; "mfd" opens an MFD window, see MFD_IDS)
MFD_IDS = ("mfd1", "mfd2", "mfd3", "mfd4")         # the MFD window instances (runner.MFD_IDS)
MFD_PANELS = ("flight", "power", "lights", "ifcs", "weapons", "cm", "gear")    # runner.MFD_PANELS
WINDOW_IDS = ("main", "flight", "foot", "missions") + MFD_IDS   # windows whose opacity / always-on-top the page may set
try:
    _HOSTNAME = socket.gethostname().lower()
except OSError:
    _HOSTNAME = "localhost"


def allowed_client(ip):
    """Anything that is not a public internet address: loopback, home/office LAN, link-local, VPN/CGNAT."""
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a
    return not a.is_global


# /api/hud keys that stay with the person at the PC, whatever a tablet sends: elevation, and the keys the app watches
HUD_PC_ONLY = frozenset(("restart_admin", "hotkey", "hotkey_mode", "hotkey_pause", "hotkey_g1", "hotkey_g2", "hotkey_g3"))
THROTTLE_PC_ONLY = frozenset(("hotkey_toggle", "hotkey_spot"))


def hud_pc_only(changes):
    thr = changes.get("throttle")
    return bool(HUD_PC_ONLY & changes.keys() or (isinstance(thr, dict) and THROTTLE_PC_ONLY & thr.keys()))


def hud_for_lan(out):
    """What a tablet may read: not the title of the window that was in front when the hotkey was pressed."""
    return {k: v for k, v in out.items() if k != "hotkey_last"}


def settings_for_lan(saved):
    """Not the game folder: a path can hold the user's name."""
    return {k: v for k, v in saved.items() if k != "game_dir"}


def state_for_lan(snap):
    """The same for what the page is sent all the time: the game folder and the place of Game.log."""
    out = dict(snap)
    for part, key in (("setup", "game_dir"), ("game", "path")):
        if isinstance(out.get(part), dict) and key in out[part]:
            out[part] = dict(out[part], **{key: None})
    return out


def cookie_of(headers, name):
    """The value of one cookie, or ""."""
    for line in headers.get_all("Cookie") or ():
        for part in line.split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
    return ""


LAN_SEEN = [0.0]      # when a paired tablet or other PC last talked to us (monotonic); the setup guide ticks on it


def is_loopback(ip):
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return False
    return (getattr(a, "ipv4_mapped", None) or a).is_loopback


def allowed_host(header):
    """The Host a browser asked for must be this PC by address or name. A website that points its own domain at
    127.0.0.1 or a LAN address (DNS rebinding) arrives with that domain here and is refused."""
    if not header:
        return True                                   # not a browser (HTTP/1.0 tools); nothing to rebind
    host = header.strip().lower()
    if host.startswith("["):                          # [::1]:8750
        host = host[1:].split("]")[0]
    elif host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    if host in ("localhost", _HOSTNAME, _HOSTNAME + ".local"):
        return True
    return allowed_client(host)                       # an address, and not a public one


MAX_BODY = 1024 * 1024                    # bytes: the largest POST that is read
REQUEST_SECONDS = 30.0                    # a whole request (first line, headers, body) has to be here by then
SEND_SECONDS = 30.0                       # and each CHUNK of an answer has to be taken in this time
CHUNK = 256 * 1024
# open connections and event streams: (from one address, from all others on the network together). This PC has its own count, so that nothing on the
# network can use up what the window needs. Normal use: 8 windows on the PC, at most 6 connections per browser on a tablet.
MAX_STREAMS, MAX_LINKS = (16, 48), (64, 128)
MAX_STREAMS_HERE = 64

# On every answer. Referrer-Policy is not stricter on purpose: with "no-referrer" the page's last save (sendBeacon) loses its Origin and is refused.
HEADERS = (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "same-origin"), ("Cross-Origin-Resource-Policy", "same-origin"))
CSP = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
_SCRIPT = re.compile(rb"<script>(.*?)</script>", re.S)


def dashboard():
    """index.html with the Deck tab's own style and script (deck.css, deck.js) put in at their marks. They are part of the page before its
    Content-Security-Policy is made, so the page still runs nothing but its own inline scripts."""
    html = (STATIC / "index.html").read_bytes()
    for name, tag in (("deck.css", b"style"), ("deck.js", b"script")):
        html = html.replace(b"<!--" + name.encode() + b"-->", b"<" + tag + b">\n" + (STATIC / name).read_bytes() + b"</" + tag + b">", 1)
    return html


def page_csp(html):
    """The Content-Security-Policy of the page: only its own script (by hash, so nothing slipped into the page runs), its own fonts and pictures, and
    connections to this server and the feedback address. Styles stay open: the page sets them in its markup."""
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(s.replace(b"\r\n", b"\n")).digest()).decode() for s in _SCRIPT.findall(html))
    to = urlparse(feedback.endpoint())
    away = " %s://%s" % (to.scheme, to.netloc) if to.scheme in ("http", "https") and re.fullmatch(r"[A-Za-z0-9.:\[\]-]+", to.netloc) else ""
    return CSP + "; script-src %s; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'%s" % (hashes or "'none'", away)


class _Request(io.RawIOBase):
    """The bytes a client sends, with one deadline for all of them: a timeout per read would let a client that sends a byte now and then stay forever."""

    def __init__(self, sock):
        self.sock = sock
        self.allow(REQUEST_SECONDS)

    def allow(self, seconds):
        self.end = time.monotonic() + seconds

    def readable(self):
        return True

    def readinto(self, b):
        left = self.end - time.monotonic()
        if left <= 0:
            raise TimeoutError()
        self.sock.settimeout(left)
        try:
            return self.sock.recv_into(b)
        finally:
            self.sock.settimeout(SEND_SECONDS)


class _Places:
    """How many of something each address holds, with a limit."""

    def __init__(self, limits, here=None):
        self.limits, self.here = limits, here              # here: the limit for this PC (None: none)
        self.held, self.lock = {}, threading.Lock()

    def take(self, ip):
        with self.lock:
            mine = self.held.get(ip, 0)
            if is_loopback(ip):
                full = self.here is not None and mine >= self.here
            else:
                full = mine >= self.limits[0] or sum(n for a, n in self.held.items() if not is_loopback(a)) >= self.limits[1]
            if not full:
                self.held[ip] = mine + 1
            return not full

    def give(self, ip):
        with self.lock:
            left = self.held.get(ip, 0) - 1
            if left > 0:
                self.held[ip] = left
            else:
                self.held.pop(ip, None)


DRAIN_SECONDS = 2.0                       # how long an answer waits for a body that is thrown away


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second program bind a port that is already in use, so two copies of the app
    # would silently share it. Without it the second bind fails, which is what we want.
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True

    def __init__(self, *a):
        self.links, self.streams = _Places(MAX_LINKS), _Places(MAX_STREAMS, MAX_STREAMS_HERE)
        self.closed = False
        super().__init__(*a)

    def server_close(self):
        self.closed = True                            # event streams that are open belong to threads of their own: they look at this
        super().server_close()

    def server_bind(self):
        if sys.platform == "win32":                   # fail if anyone has the port, and let nobody share ours
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def process_request(self, request, client_address):
        if not self.links.take(client_address[0]):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:                         # no thread was started, so nobody else gives the place back
            self.links.give(client_address[0])
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.links.give(client_address[0])

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), OSError):  # a client that went away is no error
            log.exception("a request could not be handled")


def make_server(host, port, state, settings=None, setup=None, hooks=None):
    """hooks: optional {"show": callable} run for POST /api/show (a second launch asking this one to come forward)."""
    local_only = host in ("127.0.0.1", "localhost", "::1")
    hooks = hooks or {}
    if setup is not None:                              # the player's own keybinds, read-only (rule 2); same in window and browser mode
        hooks.setdefault("keybinds", keybinds.Keybinds(lambda: setup.game_dir, data_dir=getattr(setup, "data", None)).snapshot)
        hooks.setdefault("gamesettings", gamesettings.GameSettings(lambda: setup.game_dir, data_dir=getattr(setup, "data", None)).snapshot)   # the game's own options, read-only (rule 2)
        hooks.setdefault("shipnames", shipnames.ShipNames(lambda: setup.game_dir, data_dir=getattr(setup, "data", None)).lookup)   # ship names from the game's own text file, read-only
        hooks.setdefault("contractinfo", contractinfo.ContractInfo(lambda: setup.game_dir, data_dir=getattr(setup, "data", None)).lookup)   # what a title's contracts can pay, read-only
        hooks.setdefault("mesh", armormesh.ArmorMesh(lambda: setup.game_dir, data_dir=getattr(setup, "data", None)).lookup)   # the worn armor's shape from the player's own Data.p4k, read-only
    pairs = hooks.setdefault("pairing", pairing.Pairing())                 # without one that is given, nothing on the network gets in
    cache = {}                                        # one JSON encoding per state change, shared by every client: one for this PC, one for the network
    saving = threading.Lock()                         # alert settings are read, merged and written as one step
    bundled = {}                                      # labels when there is no setup (the enum names the alerts need)
    if setup is None:
        try:
            bundled = json.loads((STATIC / "labels.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def labels():
        return setup.labels if setup is not None else bundled

    def blob(snap, lan=False):
        seq, said, body = cache.get(lan, (None, None, b""))
        saved = settings.get() if settings is not None else {}
        now, closed = alerts.ENGINE.evaluate(snap, saved, labels()), alerts.breakers(saved)
        if seq != snap["seq"] or said != (now, closed):          # alerts also change with time and settings, without a new frame
            body = json.dumps(dict(state_for_lan(snap) if lan else snap, version=__version__, app="mobiCockpit", alerts=now, breakers=closed)).encode()
            cache[lan] = (snap["seq"], (now, closed), body)
        return body

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        timeout = SEND_SECONDS
        _unread = 0                                   # bytes of a POST body that are still on the way
        _answered = False
        _csp = CSP

        def setup(self):
            super().setup()
            self.rfile.close()
            self._in = _Request(self.connection)
            self.rfile = io.BufferedReader(self._in)

        def end_headers(self):                        # every answer passes here, the ones Python makes for a broken request too
            for name, value in HEADERS + (("Content-Security-Policy", self._csp),):
                self.send_header(name, value)
            super().end_headers()

        def _drain(self):
            """Throw away a body nobody reads (at most MAX_BODY and DRAIN_SECONDS). Windows drops the connection when we close
            with unread data, and the client then sees a network error in place of our answer."""
            left, self._unread = min(self._unread, MAX_BODY), 0
            self._in.allow(DRAIN_SECONDS)
            try:
                while left > 0:
                    got = len(self.rfile.read1(min(left, 65536)))
                    if not got:
                        break
                    left -= got
            except OSError:                           # too slow, or gone: answer anyway
                pass

        def _send(self, code, ctype, body, extra=()):
            if self._unread:
                self._drain()
            self._answered = True
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for name, value in extra:
                self.send_header(name, value)
            try:
                self.end_headers()
                for i in range(0, len(body), CHUNK):
                    self.wfile.write(body[i:i + CHUNK])
            except OSError:                           # too slow, or gone: there is nobody to tell
                pass

        def _serve(self, handle):
            """Answer whatever happens. A client gets words of ours only: the text of an error can hold a folder with the user's name."""
            try:
                handle()
            except errors.Refused as e:
                self._fail(400, str(e))
            except store.Unreadable as e:                 # logged where the file was read
                self._fail(503, str(e))
            except Exception as e:                        # must answer, not drop the connection with a traceback nobody sees
                log.exception("a request from the page failed")
                self._fail(500, errors.plain(e))

        def _fail(self, code, text):
            if not self._answered:
                self._send(code, "text/plain", text.encode())

        def _body(self, n):
            self._unread = 0
            try:
                raw = self.rfile.read(n)
            except OSError:
                raw = b""
            if len(raw) < n:
                raise errors.Refused("the request did not arrive completely")
            try:
                return json.loads(raw)
            except (ValueError, RecursionError):
                raise errors.Refused("the request is not valid JSON") from None

        def _cookie_name(self):                      # with the port: a browser sends a cookie to every port of an address
            return "mobicockpit_%d" % self.server.server_address[1]

        def _token(self):
            return cookie_of(self.headers, self._cookie_name())

        def _keep(self, token):
            """The header that gives a device its key, or makes it last longer. Lax: a link from elsewhere may open the page, nothing else is sent along."""
            return (("Set-Cookie", "%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax" % (self._cookie_name(), token, pairing.COOKIE_SECONDS)),)

        def _pair_state(self):
            """What the PC shows: the code while tablet access is on, and the paired devices."""
            out = {"on": bool(hooks.get("lan_on", lambda: False)()), "code": None, "left": 0, "url": None, "qr": None, "devices": pairs.listed(),
                   "error": hooks.get("lan_error", lambda: None)()}
            urls = list(hooks.get("lan_urls", list)()) if out["on"] else []
            if urls:
                out["code"], out["left"] = pairs.show()
                out["url"], out["qr"] = urls[0], qr.matrix("%s/#pair=%s" % (urls[0].rstrip("/"), out["code"]))
            return json.dumps(out).encode()

        def _post_pair(self):
            """A device on the network sends the code; the PC forgets devices and switches tablet access on or off."""
            here = is_loopback(self.client_address[0])
            if not 0 < self._unread <= 1024:
                raise errors.Refused("bad length")
            want = self._body(self._unread)
            if here and "lan_set" in hooks and isinstance(want, dict) and set(want) == {"on"} and isinstance(want["on"], bool):
                hooks["lan_set"](want["on"])                   # happens after this answer: the page asks again until it shows
                return self._send(200, "application/json", self._pair_state())
            key = "forget" if here else "code"
            if not (isinstance(want, dict) and set(want) == {key} and isinstance(want[key], str) and len(want[key]) <= 32):
                raise errors.Refused("expected {\"%s\": text}" % key)
            if here:
                pairs.forget(want[key])
                return self._send(200, "application/json", self._pair_state())
            token = pairs.pair(want[key], self.client_address[0], self.headers.get("User-Agent"))
            self._send(200, "application/json", b'{"ok": true}', self._keep(token))

        def _events(self):
            ip = self.client_address[0]
            lan, token = not is_loopback(ip), self._token()
            if not self.server.streams.take(ip):
                return self._send(503, "text/plain", b"Too many open dashboards. Close one and this page connects by itself.")
            try:
                self._answered = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                seq = -1
                while True:                                    # state.wait comes back at least every 15 s, so a client that left is noticed
                    snap = state.wait(seq)
                    seq = snap["seq"]
                    if lan and (self.server.closed or not pairs.knows(token)):         # tablet access switched off, or forgotten on the PC, meanwhile
                        break
                    self.wfile.write(b"data: " + blob(snap, lan) + b"\n\n")
                    self.wfile.flush()
                    if lan:
                        LAN_SEEN[0] = time.monotonic()         # a tablet that stays open keeps counting
            except OSError:                                    # gone, or it did not take one update within SEND_SECONDS
                pass
            finally:
                self.server.streams.give(ip)

        def do_GET(self):
            self._serve(self._get)

        def do_POST(self):
            self._serve(self._post)

        def _refuse_public(self):
            """Who gets an answer: never a client from the public internet, and from the network only a paired device (others get the pairing page)."""
            if not (local_only or allowed_client(self.client_address[0])):
                self._send(403, "text/plain", b"only local and private-network clients are served")
                return True
            if not allowed_host(self.headers.get("Host")):
                self._send(403, "text/plain", b"open the dashboard by this PC's address, not through another site's name")
                return True
            if not is_loopback(self.client_address[0]):
                if not pairs.knows(self._token()):
                    if self.command == "POST" and self.path == "/api/pair":
                        return False
                    if self.command == "GET" and self.path.split("?", 1)[0] in ("/", "/index.html"):
                        html = (STATIC / "pair.html").read_bytes()
                        self._csp = page_csp(html)
                        self._send(200, "text/html; charset=utf-8", html)
                    else:
                        self._send(403, "text/plain", b"This device is not paired with mobiCockpit.")
                    return True
                LAN_SEEN[0] = time.monotonic()
            return False

        def _same_origin(self):
            """Reject writes from other websites: a browser always sends Origin on cross-site POSTs."""
            o = self.headers.get("Origin")
            return o is None or urlparse(o).netloc == self.headers.get("Host")

        def _post(self):
            size = self.headers.get("Content-Length") or "0"
            self._unread = int(size) if size.isascii() and size.isdigit() and len(size) < 16 else 0
            if self._refuse_public():
                return
            if self.path == "/api/settings" and settings is not None:
                pass
            elif self.path == "/api/pair":
                pass
            elif self.path == "/api/setup" and setup is not None:
                pass
            elif self.path == "/api/silence":
                pass
            elif self.path == "/api/fps" and "fps" in hooks:
                pass
            elif self.path == "/api/industry" and "industry" in hooks:
                pass
            elif self.path == "/api/show" and "show" in hooks:
                pass
            elif self.path == "/api/popout" and "popout" in hooks:
                pass
            elif self.path == "/api/window" and "window" in hooks:
                pass
            elif self.path == "/api/hud" and "hud" in hooks:
                pass
            elif self.path == "/api/textpack" and "textpack" in hooks:
                pass
            elif self.path == "/api/update" and "update" in hooks:
                pass
            elif self.path == "/api/launch" and "launch" in hooks:
                pass
            elif self.path == "/api/passphrase" and "passphrase" in hooks:
                pass
            elif self.path == "/api/hangar" and "hangar" in hooks:
                pass
            elif self.path == "/api/deaths" and "deaths" in hooks:
                pass
            elif self.path == "/api/action" and "action" in hooks:
                pass
            elif self.path == "/api/key" and "key" in hooks:
                pass
            elif self.path == "/api/control" and "control" in hooks:
                pass
            elif self.path == "/api/tapnote" and "tapnote" in hooks:
                pass
            elif self.path == "/api/optionedit" and "optionedit" in hooks:
                pass
            else:
                return self._send(404, "text/plain", b"not found")
            if not self._same_origin():
                return self._send(403, "text/plain", b"cross-origin write refused")
            if self.path == "/api/pair":
                return self._post_pair()
            lan_tap = self.path == "/api/action" and hooks.get("action_lan", lambda: False)()      # a tablet may tap only when the player turned that on
            lan_tap = lan_tap or (self.path == "/api/key" and hooks.get("key_lan", lambda: False)())        # its own switch
            if self.path not in ("/api/settings", "/api/silence", "/api/fps", "/api/industry", "/api/hud", "/api/tapnote") and not lan_tap and not is_loopback(self.client_address[0]):
                # choosing a folder to read, or opening windows, is for the person at the PC, never a LAN device
                return self._send(403, "text/plain", b"This can only be changed on the PC that runs mobiCockpit.")
            if self.path == "/api/silence":                        # quiets the alarms that are sounding now; a tablet may too
                alerts.ENGINE.silence()
                return self._send(200, "application/json", b'{"ok": true}')
            if self.path == "/api/show":
                try:
                    hooks["show"]()
                except Exception:
                    log.exception("the window could not be shown")
                return self._send(200, "application/json", b'{"ok": true}')
            n = self._unread
            if not 0 < n <= MAX_BODY:
                raise errors.Refused("bad length")
            changes = self._body(n)
            if self.path == "/api/fps":                         # a tablet may too; it only changes what we keep: the injury list and the standard loadout
                if changes not in ({"clear": "injuries"}, {"clear": "loadout"}, {"save": "loadout"}):
                    raise errors.Refused("expected {\"clear\": \"injuries\" or \"loadout\"} or {\"save\": \"loadout\"}")
                hooks["fps"](changes)
                return self._send(200, "application/json", b'{"ok": true}')
            if self.path == "/api/industry":                    # a tablet may too; it only changes what we keep: the ledger and the refinery orders
                return self._send(200, "application/json", json.dumps(hooks["industry"](changes)).encode())
            if self.path == "/api/hud":
                if not isinstance(changes, dict):
                    raise errors.Refused("expected a JSON object of HUD settings")
                if hud_pc_only(changes) and not is_loopback(self.client_address[0]):     # a tablet may change the HUD (owner, 2026-12-23)
                    return self._send(403, "text/plain", b"This can only be changed on the PC that runs mobiCockpit.")
                out = hooks["hud"](changes)
                return self._send(200, "application/json", json.dumps(out if is_loopback(self.client_address[0]) else hud_for_lan(out)).encode())
            if self.path == "/api/textpack":                    # loopback only (checked above); our own text pack: build, apply or restore, and its options
                opts = changes.get("options") if isinstance(changes, dict) else None
                if (not isinstance(changes, dict) or set(changes) - {"action", "options", "keep", "language", "starstrings"}
                        or changes.get("action") not in (None, "preview", "apply", "restore", "remove")
                        or not (opts is None or (isinstance(opts, dict) and len(opts) <= 16 and all(isinstance(k, str) and isinstance(v, bool) for k, v in opts.items())))
                        or any(k in changes and not isinstance(changes[k], bool) for k in ("keep", "language", "starstrings"))):
                    raise errors.Refused("expected {\"action\": preview, apply, restore or remove} and/or options (true or false each), keep, language, starstrings")
                return self._send(200, "application/json", json.dumps(hooks["textpack"](changes)).encode())
            if self.path == "/api/passphrase":                  # loopback only (checked above); sets what the app sends to the game, the answer never holds it
                if not (isinstance(changes, dict) and set(changes) == {"passphrase"} and isinstance(changes["passphrase"], str) and len(changes["passphrase"]) <= 128):
                    raise errors.Refused("expected {\"passphrase\": text of up to 128 characters}")
                return self._send(200, "application/json", json.dumps(hooks["passphrase"](changes)).encode())
            if self.path == "/api/deaths" and "deaths" in hooks:  # loopback only (checked above); the only change is emptying our own death log
                if not (isinstance(changes, dict) and set(changes) == {"clear"} and changes["clear"] is True):
                    raise errors.Refused("expected {\"clear\": true}")
                return self._send(200, "application/json", json.dumps(hooks["deaths"](changes)).encode())
            if self.path == "/api/hangar":                      # loopback only (checked above); the only change is removing a ship from our own list
                ok = isinstance(changes, dict) and (
                    (set(changes) == {"remove"} and isinstance(changes["remove"], str))
                    or (set(changes) == {"fav", "on"} and isinstance(changes["fav"], str) and isinstance(changes["on"], bool))
                    or (set(changes) == {"note", "text"} and isinstance(changes["note"], str) and isinstance(changes["text"], str) and len(changes["text"]) <= 200))
                if not ok:
                    raise errors.Refused("expected {\"remove\": class}, {\"fav\": class, \"on\": true or false} or {\"note\": class, \"text\": string}")
                return self._send(200, "application/json", json.dumps(hooks["hangar"](changes)).encode())
            if self.path == "/api/action":                      # rule 1 (owner 2026-12-19): one tap = one listed action; the switches are loopback only
                tap = isinstance(changes, dict) and set(changes) == {"press"} and isinstance(changes["press"], str) and len(changes["press"]) <= 64
                sw = (isinstance(changes, dict) and set(changes) == {"set"} and isinstance(changes["set"], dict) and set(changes["set"]) <= {"actions_on", "actions_lan"}
                      and all(isinstance(v, bool) for v in changes["set"].values()))
                if not (tap or sw):
                    raise errors.Refused("expected {\"press\": action name} or {\"set\": {\"actions_on\": bool, \"actions_lan\": bool}}")
                if sw and not is_loopback(self.client_address[0]):
                    return self._send(403, "text/plain", b"The action switches can only be changed on the PC that runs mobiCockpit.")
                res = hooks["action"](changes)
                if tap and "tap_sound" in hooks and not is_loopback(self.client_address[0]):
                    hooks["tap_sound"](bool(res.get("ok")))            # a tablet's tap is heard on the PC (in the player's headset), not on the tablet
                return self._send(200, "application/json", json.dumps(res).encode())
            if self.path == "/api/tapnote":                     # a tablet may too: it only adds a line of our own words to actions.log, and presses nothing
                if not (isinstance(changes, dict) and set(changes) == {"name", "why"} and all(isinstance(v, str) for v in changes.values())
                        and hooks["tapnote"](changes["name"], changes["why"])):
                    raise errors.Refused("expected {\"name\": a button, \"why\": one of the Deck's reasons}")
                return self._send(200, "application/json", b'{"ok": true}')
            if self.path == "/api/control":                     # the one switch for every button that acts: loopback only (checked above)
                if not (isinstance(changes, dict) and set(changes) == {"set"} and isinstance(changes["set"], bool)):
                    raise errors.Refused("expected {\"set\": true or false}")
                return self._send(200, "application/json", json.dumps(hooks["control"](changes["set"])).encode())
            if self.path == "/api/key":                         # rule 1 (owner 2026-12-21): one tap = one press of the player's own key for one of a few ids; the switches are loopback only
                tap = isinstance(changes, dict) and set(changes) == {"key"} and isinstance(changes["key"], str) and len(changes["key"]) <= 16
                sw = (isinstance(changes, dict) and set(changes) == {"set"} and isinstance(changes["set"], dict) and changes["set"]
                      and set(changes["set"]) <= {"keys_on", "keys_lan"} and all(isinstance(v, bool) for v in changes["set"].values()))
                if not (tap or sw):
                    raise errors.Refused("expected {\"key\": one of the Deck's key ids} or {\"set\": {\"keys_on\": bool, \"keys_lan\": bool}}")
                if sw and not is_loopback(self.client_address[0]):
                    return self._send(403, "text/plain", b"The key press switches can only be changed on the PC that runs mobiCockpit.")
                res = hooks["key"](changes)
                if tap and "tap_sound" in hooks and not is_loopback(self.client_address[0]):
                    hooks["tap_sound"](bool(res.get("ok")))
                return self._send(200, "application/json", json.dumps(res).encode())
            if self.path == "/api/optionedit":                  # rule 2 update 2026-12-21: loopback only (checked above); one option at a time, or a restore, or the switch
                ok = isinstance(changes, dict) and len(changes) == 1 and (
                    (isinstance(changes.get("set"), dict) and set(changes["set"]) == {"options_edit"} and isinstance(changes["set"]["options_edit"], bool))
                    or (isinstance(changes.get("change"), dict) and set(changes["change"]) == {"file", "name", "value"} and all(isinstance(v, str) for v in changes["change"].values()))
                    or (isinstance(changes.get("restore"), dict) and set(changes["restore"]) <= {"file", "backup"} and "file" in changes["restore"]
                        and all(isinstance(v, str) for v in changes["restore"].values())))
                if not ok:
                    raise errors.Refused("expected {\"set\": {\"options_edit\": bool}}, {\"change\": {file, name, value}} or {\"restore\": {file, backup?}}")
                return self._send(200, "application/json", json.dumps(hooks["optionedit"](changes)).encode())
            if self.path == "/api/launch":                      # rule 15: loopback only (checked above); the one thing it can do is start the RSI Launcher
                if not isinstance(changes, dict) or set(changes) - {"action"} or changes.get("action") != "launch":
                    raise errors.Refused("expected {\"action\": \"launch\"}")
                return self._send(200, "application/json", json.dumps(hooks["launch"](changes)).encode())
            if self.path == "/api/update":                      # rule 14: loopback only (checked above), the player's click is the only way to install
                if not isinstance(changes, dict) or set(changes) - {"action", "auto", "version"} or changes.get("action") not in (None, "check", "install", "skip") \
                        or ("auto" in changes and not isinstance(changes["auto"], bool)) or (changes.get("action") == "skip" and not isinstance(changes.get("version"), str)):
                    raise errors.Refused("expected {\"action\": \"check\" | \"install\" | \"skip\" (with \"version\")} and/or {\"auto\": true | false}")
                return self._send(200, "application/json", json.dumps(hooks["update"](changes)).encode())
            if self.path == "/api/window":
                wid = changes.get("win") if isinstance(changes, dict) else None
                if wid not in WINDOW_IDS:
                    raise errors.Refused("expected {\"win\": \"main\" | \"flight\" | \"foot\" | \"missions\"}")
                want = {k: changes[k] for k in ("opacity", "top") if k in changes}
                if "opacity" in want and (isinstance(want["opacity"], bool) or not isinstance(want["opacity"], (int, float))):
                    raise errors.Refused("opacity must be a number from 0.3 to 1")
                if "top" in want and not isinstance(want["top"], bool):
                    raise errors.Refused("top must be true or false")
                got = hooks["window"](wid, want)
                return self._send(200, "application/json", json.dumps(got if got is not None else {"ok": False}).encode())
            if self.path == "/api/popout":
                tab = changes.get("tab") if isinstance(changes, dict) else None
                if tab not in POP_TAB_IDS:
                    raise errors.Refused("expected {\"tab\": \"flight\" | \"foot\" | \"missions\" | \"mfd\"}")
                if tab != "mfd":
                    if set(changes) - {"tab"}:
                        raise errors.Refused("only the MFD takes more than a tab")
                    return self._send(200, "application/json", json.dumps({"ok": bool(hooks["popout"](tab))}).encode())
                # MFD windows: {"tab": "mfd", "panels": [...]} opens one; + "inst" changes the panels of an open one; {"action": "tile"} arranges them
                if set(changes) - {"tab", "panels", "inst", "action"} or changes.get("action") not in (None, "tile"):
                    raise errors.Refused("expected {\"tab\": \"mfd\", \"panels\": [...]} or {\"tab\": \"mfd\", \"action\": \"tile\"}")
                if changes.get("action") == "tile":
                    if "mfd_tile" not in hooks or set(changes) - {"tab", "action"}:
                        raise errors.Refused("nothing to tile")
                    return self._send(200, "application/json", json.dumps({"ok": True, "placed": int(hooks["mfd_tile"]())}).encode())
                panels = changes.get("panels")
                if not isinstance(panels, list) or not 1 <= len(panels) <= len(MFD_PANELS) or any(p not in MFD_PANELS for p in panels):
                    raise errors.Refused("panels must be a list of: " + ", ".join(MFD_PANELS))
                if "inst" in changes:
                    if changes["inst"] not in MFD_IDS or "mfd_set" not in hooks:
                        raise errors.Refused("unknown MFD window")
                    return self._send(200, "application/json", json.dumps({"ok": bool(hooks["mfd_set"](changes["inst"], panels))}).encode())
                return self._send(200, "application/json", json.dumps({"ok": bool(hooks["popout"](tab, panels))}).encode())
            if self.path == "/api/setup":
                if not isinstance(changes, dict) or not isinstance(changes.get("game_dir"), str):
                    raise errors.Refused("expected {\"game_dir\": \"...\"}")
                ok, msg = setup.set_game_dir(changes["game_dir"])
                if not ok:
                    raise errors.Refused(msg)
                if settings is not None:
                    settings.update({"game_dir": msg}, trusted=True)
                return self._send(200, "application/json", json.dumps({"ok": True, "game_dir": msg}).encode())
            with saving:
                if not settings.ready():                             # the change was made, and would be merged, without the saved settings in view
                    raise store.Unreadable()
                if isinstance(changes, dict) and ("alerts" in changes or "altitude" in changes):
                    # a tablet may change alerts, including what appears over the game (owner, 2026-12-23), but deletes nothing
                    changes = alerts.apply_post(settings.get(), changes, is_loopback(self.client_address[0]))
                n = settings.update(changes)
            self._send(200, "application/json", json.dumps({"ok": n}).encode())

        def _get(self):
            if self._refuse_public():
                return
            raw_path = self.path
            self.path = self.path.split("?", 1)[0]        # deep links such as /?tab=flight&bare=1 serve the same page
            if self.path == "/api/settings" and settings is not None:
                if not settings.ready():                                 # the page must not take "cannot be read" for "nothing saved" and write that back
                    return self._send(503, "text/plain", b"The saved settings cannot be read right now.")
                self._send(200, "application/json", json.dumps(settings.get() if is_loopback(self.client_address[0]) else settings_for_lan(settings.get())).encode())
            elif self.path == "/api/pair" and is_loopback(self.client_address[0]):      # the code and the paired devices: only for the person at the PC
                self._send(200, "application/json", self._pair_state())
            elif self.path == "/api/alerts" and settings is not None:      # the alert definitions and settings; any allowed client may read
                saved = settings.get()
                self._send(200, "application/json", json.dumps({"defs": alerts.REGISTRY, "ship": alerts.ship_class(state.snapshot()["fields"]),
                                                                "settings": {d["id"]: alerts.settings_for(saved, d["id"]) for d in alerts.REGISTRY}}).encode())
            elif self.path == "/api/hud" and "hud" in hooks:
                out = hooks["hud"](None)
                self._send(200, "application/json", json.dumps(out if is_loopback(self.client_address[0]) else hud_for_lan(out)).encode())
            elif self.path == "/api/textpack" and "textpack" in hooks and is_loopback(self.client_address[0]):
                self._send(200, "application/json", json.dumps(hooks["textpack"](None)).encode())
            elif self.path == "/api/update" and "update" in hooks and is_loopback(self.client_address[0]):
                self._send(200, "application/json", json.dumps(hooks["update"](None)).encode())
            elif self.path == "/api/launch" and "launch" in hooks and is_loopback(self.client_address[0]):
                self._send(200, "application/json", json.dumps(hooks["launch"](None)).encode())
            elif self.path == "/api/action" and "action" in hooks:          # which buttons the game allows (names only, no secrets); any allowed client may read
                self._send(200, "application/json", json.dumps(hooks["action"](None)).encode())
            elif self.path == "/api/key" and "key" in hooks:                # the two keys found and the counts left; any allowed client may read
                self._send(200, "application/json", json.dumps(hooks["key"](None)).encode())
            elif self.path == "/api/control" and "control" in hooks:        # whether buttons act at all; any allowed client may read
                self._send(200, "application/json", json.dumps(hooks["control"](None)).encode())
            elif self.path == "/keytest" and "key" in hooks and (STATIC / "keytest.html").is_file():      # the bare page for the first test in the game; goes when the Deck tab is built
                html = (STATIC / "keytest.html").read_bytes()
                self._csp = page_csp(html)
                self._send(200, "text/html; charset=utf-8", html)
            elif self.path == "/api/optionedit" and "optionedit" in hooks:      # whether editing is on, whether the game runs, the backups; any allowed client may read
                self._send(200, "application/json", json.dumps(hooks["optionedit"](None)).encode())
            elif self.path == "/api/mining":                                  # ores, places and refining methods from the game's files, read-only; any allowed client
                got = hooks["mining"]() if "mining" in hooks else {"state": "unavailable", "ores": [], "places": [], "refining": []}
                self._send(200, "application/json", json.dumps(got).encode())
            elif self.path == "/api/gamesettings" and "gamesettings" in hooks:      # the game's options with the player's values, read-only; secrets are never in it
                self._send(200, "application/json", json.dumps(hooks["gamesettings"]()).encode())
            elif self.path == "/api/keybinds" and "keybinds" in hooks:      # the player's own binds, read-only (rule 2); any allowed client may read, nothing can be written
                self._send(200, "application/json", json.dumps(hooks["keybinds"]()).encode())
            elif self.path == "/api/shipnames" and "shipnames" in hooks:     # read-only: names for the classes asked about (?c=A,B), from the game's text file on this PC
                q = parse_qs(urlparse(raw_path).query)
                asked = [c for c in q.get("c", [""])[0].split(",") if c]
                got = hooks["shipnames"](asked, items=True) if q.get("k", [""])[0] == "item" else hooks["shipnames"](asked)
                self._send(200, "application/json", json.dumps(got).encode())
            elif self.path == "/api/mesh":                                    # read-only: one armor item's mesh (docs/ARMOR3D_CONTRACT.md); any allowed client
                cls = parse_qs(urlparse(raw_path).query).get("c", [""])[0]
                got, body = hooks["mesh"](cls) if "mesh" in hooks and armormesh.CLASS_RE.fullmatch(cls) else ("none", None)
                if got == "ready":
                    self._send(200, "application/octet-stream", body)
                else:
                    self._send(202 if got == "building" else 404, "application/json", json.dumps({"state": got}).encode())
            elif self.path == "/api/contractinfo" and "contractinfo" in hooks:   # read-only: reputation, cooldown and blueprint ranges for the titles asked about (?t=A&t=B), and the facts of the contracts asked about by id (&id=GUID)
                q = parse_qs(urlparse(raw_path).query)
                asked = [t for t in q.get("t", []) if t]
                self._send(200, "application/json", json.dumps(hooks["contractinfo"](asked, q.get("id", []))).encode())
            elif self.path == "/api/window" and "window" in hooks and is_loopback(self.client_address[0]):
                wid = parse_qs(urlparse(raw_path).query).get("win", [""])[0]
                got = hooks["window"](wid, None) if wid in WINDOW_IDS else None
                self._send(200 if got is not None else 404, "application/json", json.dumps(got or {}).encode())
            elif self.path == "/api/app":                    # what this page may offer (Settings dialog, pop-outs)
                local = is_loopback(self.client_address[0])
                info = {"version": __version__, "local": local, "popout": local and "popout" in hooks, "window": local and "window" in hooks, "hud": "hud" in hooks,
                        "textpack": local and "textpack" in hooks, "update": local and "update" in hooks,
                        "launch": local and "launch" in hooks, "keybinds": "keybinds" in hooks, "gamesettings": "gamesettings" in hooks, "optionedit": local and "optionedit" in hooks,
                        "admin": local and elevated.is_admin(), "lan_switch": local and "lan_set" in hooks,
                        "lan": None, "lan_urls": [], "tablet_seen": False}
                try:
                    if "lan_on" in hooks:
                        info["lan"] = bool(hooks["lan_on"]())
                    if info["lan"] and "lan_urls" in hooks:
                        info["lan_urls"] = list(hooks["lan_urls"]())
                    if local:
                        info["tablet_seen"] = bool(LAN_SEEN[0]) and time.monotonic() - LAN_SEEN[0] < 20
                except Exception:
                    log.exception("the app details for the page failed")
                self._send(200, "application/json", json.dumps(info).encode())
            elif self.path in ("/", "/index.html"):
                html = dashboard()
                self._csp = page_csp(html)
                lan = not is_loopback(self.client_address[0])
                if lan:
                    pairs.seen(self._token())
                self._send(200, "text/html; charset=utf-8", html, self._keep(self._token()) if lan else ())
            elif self.path == "/fonts/Orbitron-Bold.ttf":                  # bundled wordmark font (SIL OFL)
                self._send(200, "font/ttf", (pathlib.Path(__file__).with_name("assets") / "fonts" / "Orbitron-Bold.ttf").read_bytes())
            elif self.path == "/labels.json":
                if setup is not None:                      # the player's own labels (user data folder), live
                    return self._send(200, "application/json", json.dumps(dict(setup.labels)).encode())   # a copy: a schema refresh may be updating it
                f = STATIC / "labels.json"
                self._send(200, "application/json", f.read_bytes() if f.exists() else b"{}")
            elif self.path == "/api/feedback":                  # where the Feedback form goes, and the version line it may add; nothing is sent from here
                self._send(200, "application/json", json.dumps(feedback.info()).encode())
            elif self.path == "/api/makers":                    # the shared manufacturer colour table (cockpit/makers.py), which the HUD reads too
                self._send(200, "application/json", json.dumps(makers.as_json()).encode())
            elif self.path == "/api/state":
                self._send(200, "application/json", blob(state.snapshot(), not is_loopback(self.client_address[0])))
            elif self.path == "/events":
                self._events()
            else:
                self._send(404, "text/plain", b"not found")

    return _Server((host, port), H)
