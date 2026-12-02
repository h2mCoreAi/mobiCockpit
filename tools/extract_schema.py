"""Extract the telemetry schema embedded in StarCitizen.exe (developer tool; the app does this itself on
first start via cockpit/schema.py). Writes schema_dump.json and cockpit/static/labels.json.

Reads the exe FILE on disk, read-only, in chunks. It never opens the running
process. Usage: python tools/extract_schema.py <path to StarCitizen.exe>
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from cockpit.schema import build_labels, scan  # noqa: E402

if __name__ == "__main__":
    exe = sys.argv[1]
    files = scan(exe)
    print("descriptor files found:", list(files))
    out = pathlib.Path(__file__).resolve().parents[1]
    (out / "schema_dump.json").write_text(json.dumps(files, indent=1, default=str), encoding="utf-8")
    roots, labels = build_labels(files)
    print("TelemetryStream response type(s):", roots, " labelled paths:", len(labels))
    (out / "cockpit" / "static" / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
