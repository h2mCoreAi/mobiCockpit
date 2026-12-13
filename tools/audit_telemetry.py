r"""Telemetry audit recorder (read-only, stdlib only). Polls the RUNNING app's /api/state and keeps, per vehicle class, how many frames
carried each vehicle / weapons / force-feedback / turret field path and the distinct values it took, so you can tell what really moves.

    .venv\Scripts\python tools\audit_telemetry.py [--seconds 1800] [--out local\audit.json] [--port 8750]

Writes the summary every 10 s and at the end; create a file named like the output plus ".stop" (local\audit.json.stop) to end it early.
The output holds item ids and ship names: keep it out of the repo (`local/` is git-ignored), and write only conclusions into docs/TELEMETRY.md.
Fly in the game while it runs; the first round (2026-12-13) is summarised in docs/TELEMETRY.md "Audit for the MFD panels".
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.request


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seconds", type=float, default=1800)
    ap.add_argument("--out", default="local/audit.json")
    ap.add_argument("--port", type=int, default=8750)
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stop = out.with_name(out.name + ".stop")
    url = "http://127.0.0.1:%d/api/state" % a.port
    data = {}                      # class -> {"frames": n, "paths": {path: {"n": frames, "vals": [distinct values, up to 12]}}}
    t0 = last = time.time()
    while time.time() - t0 < a.seconds and not stop.exists():
        try:
            f = json.load(urllib.request.urlopen(url, timeout=3))["fields"]
        except Exception:
            time.sleep(1)
            continue
        cls = str(f.get("3.2.2") or ("(on foot)" if not any(k.startswith("3.") for k in f) else "(vehicle, no class)"))
        d = data.setdefault(cls, {"frames": 0, "paths": {}})
        d["frames"] += 1
        for k, v in f.items():
            if k[0] in "3478" and (k[1:2] == "." or k == k[0]):
                p = d["paths"].setdefault(k, {"n": 0, "vals": []})
                p["n"] += 1
                if v not in p["vals"] and len(p["vals"]) < 12:
                    p["vals"].append(v)
        if time.time() - last > 10:
            out.write_text(json.dumps(data, indent=1), encoding="utf-8")
            last = time.time()
        time.sleep(0.5)
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print("done", {k: v["frames"] for k, v in data.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
