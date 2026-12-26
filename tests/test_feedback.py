r"""The Feedback button (plain asserts). Run: .venv\Scripts\python tests\test_feedback.py

The app side (the address it hands the page, the form) and the Worker's own checks (`feedback-worker/test.mjs`, needs Node;
skipped without it). Nothing here sends anything anywhere.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cockpit import __version__, feedback, web  # noqa: E402

HTML = (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
WORKER = (ROOT / "feedback-worker" / "src" / "worker.js").read_text(encoding="utf-8")


def test_endpoint_is_https_and_can_be_overridden():
    assert feedback.URL.startswith("https://") and feedback.URL.endswith("/feedback")
    os.environ["MOBICOCKPIT_FEEDBACK_URL"] = "http://127.0.0.1:1/feedback"
    try:
        assert feedback.endpoint() == "http://127.0.0.1:1/feedback"
    finally:
        del os.environ["MOBICOCKPIT_FEEDBACK_URL"]


def test_info_holds_no_names():
    info = feedback.info()
    assert set(info) == {"url", "version", "os"} and info["version"] == __version__
    for name in (os.environ.get("COMPUTERNAME"), os.environ.get("USERNAME")):
        assert not name or name.lower() not in info["os"].lower()


def test_the_page_can_ask_for_it():
    server = web.make_server("127.0.0.1", 8762, None)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen("http://127.0.0.1:8762/api/feedback", timeout=5) as r:
            assert json.load(r) == feedback.info()
    finally:
        server.shutdown()
        server.server_close()


def test_form_and_worker_agree():
    """The same categories and lengths on both sides, and no secret in the app."""
    for cat in ("bug", "feature", "ui", "localization", "other"):
        assert '<option value="%s">' % cat in HTML and '%s: "' % cat in WORKER, cat
    assert 'id="fbsum" type="text" maxlength="120"' in HTML and "summary: [3, 120]" in WORKER
    assert 'maxlength="4000"' in HTML and "details: [10, 4000]" in WORKER
    assert 'maxlength="100"' in HTML and "contact: [0, 100]" in WORKER
    for text in (HTML, (ROOT / "cockpit" / "feedback.py").read_text(encoding="utf-8")):
        assert "github_pat_" not in text and "ghp_" not in text and "GITHUB_TOKEN" not in text


def test_the_form_and_the_policy_say_what_becomes_public():
    """Approved reports are listed in docs/ISSUES.md with the sender's handle (owner, 2026-12-26). A player must read that before Send."""
    form = HTML[HTML.index('<form id="fbform"'):HTML.index('<div id="fbdone"')]
    policy = (ROOT / "PRIVACY.md").read_text(encoding="utf-8")
    assert "private list" not in form and "can be shown in public" in form
    assert "listed in public" in form and "handle" in form and "Leave Contact empty" in form
    for word in ("Approved reports become public", "docs/ISSUES.md", "Discord", "handle"):
        assert word in policy, "PRIVACY.md no longer says: " + word


def test_worker():
    node = shutil.which("node")
    if not node:
        print("skipped: no Node on this PC")
        return
    r = subprocess.run([node, str(ROOT / "feedback-worker" / "test.mjs")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
