"""User settings (card layouts, pins, labels, sound) kept in one JSON file, served at /api/settings.

Replaces browser localStorage so layouts follow the user into the native window. Only a fixed set of
keys is accepted; the file is written atomically.
"""
import json
import os
import pathlib
import re
import threading

ALLOWED = re.compile(r"^(layout-[\w:. -]{1,80}|pins|labels|sound|ui|_imported|game_dir|lan)$")
# what the web page may write; game_dir and lan are only set by the app itself (setup form, tray menu)
BROWSER = re.compile(r"^(layout-[\w:. -]{1,80}|pins|labels|sound|ui|_imported)$")
MAX_BYTES = 1024 * 1024


def default_dir():
    return pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home())) / "mobiCockpit"


class Settings:
    def __init__(self, folder=None):
        self.path = pathlib.Path(folder or default_dir()) / "settings.json"
        self.lock = threading.Lock()
        self.data = {}
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                self.data = {k: v for k, v in d.items() if ALLOWED.match(k)}
        except OSError:
            pass
        except ValueError:                      # damaged file: keep a copy, the next save would overwrite it
            try:
                os.replace(self.path, self.path.with_suffix(".json.bad"))
            except OSError:
                pass

    def get(self):
        with self.lock:
            return dict(self.data)

    def update(self, changes, trusted=False):
        """changes: {key: value}; value None deletes the key. Returns the number of keys applied."""
        if not isinstance(changes, dict):
            raise ValueError("body must be a JSON object")
        bad = [k for k in changes if not (ALLOWED if trusted else BROWSER).match(str(k))]
        if bad:
            raise ValueError("key not allowed: %s" % bad[0])
        with self.lock:
            new = dict(self.data)
            for k, v in changes.items():
                if v is None:
                    new.pop(k, None)
                else:
                    new[k] = v
            blob = json.dumps(new, indent=1)
            if len(blob) > MAX_BYTES:
                raise ValueError("settings too large")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(blob, encoding="utf-8")
            os.replace(tmp, self.path)
            self.data = new
        return len(changes)
