r"""Telemetry audit from the app's own change log (read-only, stdlib only). No recorder, no running app, no flying to a schedule:
the app already writes every field change to telemetry.log, so an audit is just a read of it.

    .venv\Scripts\python tools\audit_log.py [--log PATH ...] [--since "2026-12-13 16:00"] [--until "..."] [--ship Centaurus] [--all]

Default logs: %APPDATA%\mobiCockpit\logs\telemetry.log.1 and telemetry.log (the packaged app's), else logs\ next to the source.
Per ship (class_name) and per field it reports how many changes the log holds and the distinct values seen. Then, per ship, the fields of
the schema that never appeared in the log at all, so you can tell "moves", "constant" and "never sent" apart.

Limits (by design of logger.py): a field is logged only when it CHANGES, so a field with one value and no change lines is constant (its
value is in the "initial state" block of each session); small float jitter is filtered, so floats show their real range, not every wobble;
the log rotates at 5 MB and keeps one backup, so old sessions drop off. Output holds item ids and ship names: keep it out of the repo
and write only conclusions into docs/TELEMETRY.md.
"""
import argparse
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
IDX = re.compile(r"\[\d+\]")
SKIP_PREFIX = ("actor.",)          # vitals change constantly and are audited elsewhere; --all includes them
MAX_VALS = 12


def default_logs():
    app = os.environ.get("APPDATA")
    for base in ([pathlib.Path(app) / "mobiCockpit" / "logs"] if app else []) + [ROOT / "logs"]:
        found = [base / n for n in ("telemetry.log.1", "telemetry.log") if (base / n).exists()]
        if found:
            return found
    return []


def parse(paths, since="", until=""):
    """Yield (timestamp, field name, old, new) for each change; new is the only value for an initial-state line."""
    for p in paths:
        with open(p, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split(" | ", 2)
                if len(parts) < 3:
                    continue
                ts, name, rest = parts
                if (since and ts < since) or (until and ts > until):
                    continue
                if name.startswith("#"):
                    yield ts, name, None, None            # session marker
                elif name == "EVENT":
                    yield ts, "EVENT", None, rest
                elif " -> " in rest:
                    old, new = rest.split(" -> ", 1)
                    yield ts, name, old, new
                else:
                    yield ts, name, None, rest


def audit(paths, since="", until="", with_actor=False):
    ships = {}
    cur = "(none)"
    for ts, name, old, new in parse(paths, since, until):
        if name.startswith("#"):
            if "session start" in name:
                cur = "(none)"
            continue
        if name == "vehicle.state.class_name":
            cur = new if new not in (None, "(none)") else "(none)"
        if name != "EVENT" and not with_actor and name.startswith(SKIP_PREFIX):
            continue
        ship = ships.setdefault(cur, {"first": ts, "last": ts, "fields": {}})
        ship["last"] = ts
        key = IDX.sub("[]", name)
        f = ship["fields"].setdefault(key, {"changes": 0, "vals": [], "first": ts, "last": ts})
        f["last"] = ts
        if old is not None:
            f["changes"] += 1
        for v in (old, new):
            if v is not None and v not in f["vals"] and len(f["vals"]) < MAX_VALS:
                f["vals"].append(v)
    return ships


def schema_names():
    try:
        labels = json.loads((ROOT / "cockpit" / "static" / "labels.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    parents = {k.rsplit(".", 1)[0] for k in labels if "." in k}
    return {m["name"] for k, m in labels.items() if k not in parents and k[0] in "34578"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--log", nargs="*", help="log files, oldest first (default: the app's telemetry.log.1 and telemetry.log)")
    ap.add_argument("--since", default="", help='only lines from this time, "YYYY-MM-DD HH:MM"')
    ap.add_argument("--until", default="")
    ap.add_argument("--ship", default="", help="only ships whose class name contains this")
    ap.add_argument("--all", action="store_true", help="include actor.* (vitals) fields")
    ap.add_argument("--json", default="", help="also write the full result here (keep it out of the repo)")
    a = ap.parse_args(argv)
    paths = [pathlib.Path(p) for p in a.log] if a.log else default_logs()
    if not paths:
        print("no telemetry.log found; pass --log")
        return 1
    ships = audit(paths, a.since, a.until, a.all)
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(ships, indent=1), encoding="utf-8")
    schema = schema_names()
    print("logs:", ", ".join(p.name for p in paths), "| window:", a.since or "start", "to", a.until or "end")
    for cls, s in sorted(ships.items()):
        if a.ship and a.ship.lower() not in cls.lower():
            continue
        label = re.sub(r"_\d{6,}$", "", cls)
        moving = {k: v for k, v in s["fields"].items() if v["changes"]}
        still = {k: v for k, v in s["fields"].items() if not v["changes"]}
        print("\n== %s  (%s to %s)  %d fields changed, %d constant" % (label, s["first"][:16], s["last"][:16], len(moving), len(still)))
        for k, v in sorted(moving.items()):
            print("  moves   %-62s %5d changes  %s" % (k, v["changes"], " | ".join(v["vals"][:6])))
        for k, v in sorted(still.items()):
            print("  const   %-62s %s" % (k, " | ".join(v["vals"][:3])))
        if schema and cls != "(none)":
            gone = sorted(n for n in schema if IDX.sub("[]", n) not in s["fields"] and not n.startswith(SKIP_PREFIX))
            print("  never in the log (%d): %s" % (len(gone), ", ".join(gone)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
