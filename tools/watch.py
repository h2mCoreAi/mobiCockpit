"""Log field changes from the running dashboard (read-only). Stops after 5 min or on kill."""
import json
import sys
import time
import urllib.request

out = open(sys.argv[1], "w", encoding="utf-8")
prev, t0 = {}, time.time()
while time.time() - t0 < 300:
    try:
        f = json.load(urllib.request.urlopen("http://127.0.0.1:8750/api/state", timeout=3))["fields"]
    except Exception:
        time.sleep(0.5)
        continue
    for k in sorted(set(f) | set(prev)):
        a, b = prev.get(k), f.get(k)
        if a != b and not (isinstance(a, float) and isinstance(b, float) and abs(a - b) < 0.02 * max(1, abs(a))):
            out.write("%6.1fs %-14s %s -> %s\n" % (time.time() - t0, k, a, b))
    out.flush()
    prev = f
    time.sleep(0.15)
