"""`tools/dev.py look`: opens the test instance on 8751 in a headless Edge at several window sizes, walks the tabs and reports layout faults as text
(content cut off, content only reachable through a hidden scrollbar, sideways scroll, small touch targets, script errors); can save pictures.
Stdlib only; talks to nothing but this PC. The browser is ours: its own empty profile, closed at the end."""
import base64
import concurrent.futures
import json
import os
import pathlib
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request

SIZES = "1920x1080,1024x768,820x1180,390x844"
TOUCH_BELOW = 1100                            # these widths are looked at as a tablet or phone: touch, so the finger-size rules apply
SETTLE = 2.0                                  # seconds after the first data: before that the page still shows dashes and empty cards
WORKERS = 4                                   # pages at a time: each holds one /events connection, and a browser opens only six per site
# faults the owner knows about (docs/PROGRESS.md, Open work): (kind, start of the element name, sizes). Remove an entry when it is fixed.
KNOWN = []

PROBE = r"""(async (tab, touch) => {
  if (!TABS.some(t => t[0] === tab)) return null;
  setTab(tab, true); await new Promise(r => setTimeout(r, 400));
  const out = [], name = e => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className ? "." + e.className.trim().split(/ +/).slice(0, 2).join(".") : "");
  for (const e of document.querySelectorAll("body *")) {
    if (!e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) || e.closest(".fv-th,.fv-tape")) continue;
    const s = getComputedStyle(e), r = e.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const dx = e.scrollWidth - e.clientWidth, dy = e.scrollHeight - e.clientHeight, box = s.display !== "inline";
    if (s.clipPath === "inset(50%)" && e.clientWidth <= 1 && e.clientHeight <= 1) continue;          // text for screen readers only, hidden on purpose
    if (box && /hidden|clip/.test(s.overflowX) && dx > 2 && s.textOverflow !== "ellipsis") out.push(["cut", name(e), dx + "px wide"]);
    if (box && /hidden|clip/.test(s.overflowY) && dy > 3) out.push(["cut", name(e), dy + "px high"]);
    if (box && s.scrollbarWidth === "none" && /auto|scroll/.test(s.overflowY) && dy > 3) out.push(["hidden-scroll", name(e), dy + "px below the edge, no scrollbar"]);
    // a chip looks small on purpose: its ::before takes the finger (index.html, pointer:coarse)
    if (box && s.scrollbarWidth === "none" && /auto|scroll/.test(s.overflowX) && dx > 3) out.push(["hidden-scroll", name(e), dx + "px to the side, no scrollbar"]);
    if (touch && !e.matches(".chip") && e.matches("button,select,input:not([type=range]):not([type=checkbox]):not([type=radio])") && !e.disabled ) {
      const all = [e, ...e.children].map(x => x.getBoundingClientRect()).filter(x => x.width && x.height);      // a child sticking out takes the finger too
      const w = Math.max(...all.map(x => x.right)) - Math.min(...all.map(x => x.left)), h = Math.max(...all.map(x => x.bottom)) - Math.min(...all.map(x => x.top));
      if (Math.min(w, h) < 39.5) out.push(["small-tap", name(e), Math.round(w) + "x" + Math.round(h)]);
    }
  }
  const side = document.documentElement.scrollWidth - innerWidth; if (side > 0) out.push(["sideways", "page", side + "px"]);
  return out;
})"""


def frame(data, mask):
    """One masked websocket text frame, client to server."""
    n = len(data)
    head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", n))
    return head + mask + bytes(b ^ mask[i & 3] for i, b in enumerate(data))


class Page:
    """One browser page over its debugging websocket."""

    def __init__(self, ws_url):
        host, _, path = ws_url[len("ws://"):].partition("/")
        name, _, port = host.partition(":")
        self.s = socket.create_connection((name, int(port)), timeout=30)
        self.f = self.s.makefile("rb")
        self.s.sendall(("GET /%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
                        % (path, host, base64.b64encode(os.urandom(16)).decode())).encode())
        if b" 101 " not in self.f.readline():
            raise OSError("the browser refused the connection")
        while self.f.readline().strip():
            pass
        self.n, self.errors = 0, []

    def read(self):
        """The next whole message as a dict (pings and other control frames give {})."""
        data = b""
        while True:
            a, b = self.f.read(2)
            n = b & 127
            if n > 125:
                n = struct.unpack(">H" if n == 126 else ">Q", self.f.read(2 if n == 126 else 8))[0]
            part = self.f.read(n)
            if a & 15 >= 8:
                if a & 15 == 8:
                    raise OSError("the browser closed the page")
                continue
            data += part
            if a & 128:
                return json.loads(data)

    def call(self, method, **params):
        self.n += 1
        self.s.sendall(frame(json.dumps({"id": self.n, "method": method, "params": params}).encode(), os.urandom(4)))
        while True:
            m = self.read()
            if m.get("method") == "Runtime.exceptionThrown":
                d = m["params"]["exceptionDetails"]
                self.errors.append(((d.get("exception") or {}).get("description") or d.get("text") or "error").splitlines()[0][:160])
            if m.get("id") == self.n:
                if "error" in m:
                    raise OSError("%s: %s" % (method, m["error"].get("message")))
                return m["result"]

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise OSError("page script failed: " + ((d.get("exception") or {}).get("description") or d.get("text") or "?").splitlines()[0])
        return r["result"].get("value")


def summary(found, known=KNOWN):
    """[(size, tab, kind, element, detail)] -> (lines, number of known faults left out). The same fault on several tabs and sizes is one line."""
    groups, skipped = {}, set()
    for size, tab, kind, elem, detail in found:
        if any(kind == k and elem.startswith(e) and size in at for k, e, at in known):
            skipped.add((kind, elem))
            continue
        groups.setdefault((kind, elem), []).append((size, tab, detail))
    lines = []
    for (kind, elem), hits in sorted(groups.items()):
        where = {}
        for size, tab, _ in hits:
            where.setdefault(size, [])
            if tab not in where[size]:
                where[size].append(tab)
        lines.append("%-13s %s: %s; %s" % (kind, elem, hits[0][2], ", ".join("%s (%s)" % (s, " ".join(t) if len(t) < 6 else "%d tabs" % len(t)) for s, t in where.items())))
    return lines, len(skipped)


def edge():
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        p = pathlib.Path(os.environ.get(var) or "-") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if p.exists():
            return p
    return None


def visit(port, base, size, tabs, shots):
    """Every wanted tab at one window size -> findings."""
    w, h = (int(x) for x in size.split("x"))
    touch, found = w < TOUCH_BELOW, []
    with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=15) as r:
        browser = Page(json.load(r)["webSocketDebuggerUrl"])
    target = browser.call("Target.createTarget", url="about:blank", newWindow=True)["targetId"]      # a window each: the page draws nothing in a background tab
    browser.s.close()
    page = Page("ws://127.0.0.1:%d/devtools/page/%s" % (port, target))
    try:
        page.call("Runtime.enable")
        page.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=w < 768)
        page.call("Emulation.setTouchEmulationEnabled", enabled=touch, maxTouchPoints=5 if touch else 1)
        page.call("Page.navigate", url=base + "?tab=" + (tabs[0] if tabs else "flight"))
        end = time.monotonic() + 20
        while not page.js("document.readyState === 'complete' && typeof TABS !== 'undefined' && typeof lastState !== 'undefined' && !!lastState"):
            if time.monotonic() > end:
                raise OSError("the page did not get any data at %s" % size)
            time.sleep(0.2)
        time.sleep(SETTLE)
        if page.js("document.hidden"):
            raise OSError("the browser keeps the page hidden, so nothing is drawn")
        for tab in tabs or page.js("TABS.map(t => t[0])"):
            got = page.js("%s(%s, %s)" % (PROBE, json.dumps(tab), json.dumps(touch)))
            if got is None:
                raise OSError("no tab %r" % tab)
            found += [(size, tab, *g) for g in got]
            if shots:
                data = page.call("Page.captureScreenshot", format="png", optimizeForSpeed=True)["data"]
                (shots / ("%s-%s.png" % (tab, size))).write_bytes(base64.b64decode(data))
        return found + [(size, "", "script-error", e, "") for e in dict.fromkeys(page.errors)]
    finally:
        page.s.close()


def run(base, sizes=SIZES, tabs=(), shots=None):
    exe = edge()
    if not exe:
        print("look needs Microsoft Edge; use the browser pane instead")
        return 2
    shots = pathlib.Path(shots) if shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    profile, t0 = pathlib.Path(tempfile.mkdtemp(prefix="mobicockpit-look-")), time.monotonic()
    p = subprocess.Popen([str(exe), "--headless=new", "--remote-debugging-port=0", "--user-data-dir=%s" % profile, "--no-first-run", "--use-angle=swiftshader",
                          "--enable-unsafe-swiftshader", "--mute-audio", "about:blank"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        note, end = profile / "DevToolsActivePort", time.monotonic() + 20
        while not (note.exists() and note.read_text().strip()):
            if time.monotonic() > end:
                raise OSError("Edge did not start")
            time.sleep(0.1)
        port = int(note.read_text().split()[0])
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
            jobs = [pool.submit(visit, port, base, s, list(tabs), shots) for s in sizes.split(",")]
            found = [f for j in jobs for f in j.result()]
    except (OSError, ValueError) as e:
        print("look failed: %s" % e)
        return 2
    finally:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)      # the browser we started, and its children
        p.wait()
        for _ in range(20):
            shutil.rmtree(profile, ignore_errors=True)
            if not profile.exists():
                break
            time.sleep(0.1)
        else:
            print("could not remove the browser's temporary profile: %s" % profile)
    lines, known = summary(found)
    print("\n".join(lines + ["%d layout findings at %s (%s; %.0f s)%s%s" % (len(lines), sizes, " ".join(tabs) or "all tabs", time.monotonic() - t0,
                                                                         ", %d known left out" % known if known else "", ", pictures in %s" % shots if shots else "")]))
    return 1 if lines else 0
