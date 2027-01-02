r"""ESLint on the script in index.html (plain asserts): a misspelled or missing name in a rarely opened tab passes every other test.
Run: .venv\Scripts\python tests\test_page_lint.py

Needs Node and, once per clone: npm ci --ignore-scripts --prefix tools/lint. Skipped without them (which fails on GitHub).
"""
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINT = ROOT / "tools" / "lint"
PAGE = ROOT / "cockpit" / "static" / "index.html"
ESLINT = LINT / "node_modules" / "eslint" / "bin" / "eslint.js"


def ready():
    if shutil.which("node") and ESLINT.exists():
        return True
    print("skipped: ESLint is not installed (npm ci --ignore-scripts --prefix tools/lint)")
    return False


def lint(script):
    r = subprocess.run([shutil.which("node"), str(ESLINT), "--stdin", "--stdin-filename", "page.js"], input=script, cwd=LINT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode in (0, 1), "ESLint did not run: " + r.stderr[-1500:]
    return r.stdout


def test_the_page_script_has_no_slips():
    if not ready():
        return
    page = PAGE.read_text(encoding="utf-8")
    found = list(re.finditer(r"<script[^>]*>(.*?)</script>", page, re.S))
    assert found
    deck = (PAGE.parent / "deck.js").read_text(encoding="utf-8")                   # the server puts it after the page's script, and the two use each other's names
    for m in found:
        said = lint("\n" * page.count("\n", 0, m.start(1)) + m.group(1) + "\n" + deck)      # the same line numbers as in index.html; the deck's come after its last line
        assert not said, "cockpit/static/index.html with deck.js:\n" + said


def test_it_would_catch_one():
    if not ready():
        return
    said = lint("function a() { return missingName + document.title; }\n")
    assert "'missingName' is not defined" in said and "document" not in said, said


def test_text_colors_and_names_stay_readable():
    """Dim text keeps the usual minimum contrast (4.5 to 1), off states 3 to 1, and every fixed field and dialog has a name for a screen reader."""
    page = PAGE.read_text(encoding="utf-8")
    color = lambda name: re.search(r"--%s:(#[0-9a-f]{6});" % name, page).group(1)                      # noqa: E731

    def light(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2] + .05
    for name, least in (("dim", 4.5), ("off", 3)):
        for back in ("bg", "panel", "panel2"):
            assert light(color(name)) / light(color(back)) >= least, (name, back)
    markup = page[page.index("<body"):page.index("<script>")]
    labels = set(re.findall(r'<label[^>]*for="([^"]+)"', markup))
    for tag in re.findall(r"<(?:input|select|textarea)[^>]*>", re.sub(r"(?s)<label.*?</label>", "", markup)):
        ident = re.search(r'id="([^"]+)"', tag)
        assert "aria-label=" in tag or 'aria-hidden="true"' in tag or 'tabindex="-1"' in tag or (ident and ident.group(1) in labels), tag
    for d in re.findall(r"(?s)<dialog.*?</dialog>", markup):
        assert "<h3" in d, d[:80]                       # the script names a dialog by its heading


def test_the_tracked_contract_finds_its_mission():
    """The game sends the contract definition's id and a title with the text pack's tags (seen live 2027-01-01)."""
    if not shutil.which("node"):
        return
    code = re.search(r"function ctMine.*?\n}\n", PAGE.read_text(encoding="utf-8"), re.S).group(0) + """
const A = { id: "m1", title: "Settle a Score", def: "abc" }, B = { id: "m2", title: "Settle a Score", def: "xyz" }, N = { id: "m3", title: "Settle a Score", def: null };
const t = "Settle a Score [Flight] [100 Rep] [BP]", got = (id, title, list) => (ctMine({ id, title }, list) || {}).id || "-";
console.log(got("ABC", t, [A]), got("abc", t, [A, B]), got("q", t + "*", [N]), got("q", t, [B]), got(null, t, [B]), got("abc", t, [A, { ...A, id: "m9" }]), got("q", t, [N, { ...N, id: "m9" }]), got(null, null, [A]), got(null, "[BP]", [{ id: "m4", title: null }]));"""
    r = subprocess.run([shutil.which("node"), "-e", code], capture_output=True, text=True, timeout=60)
    assert r.stdout.split() == ["m1", "m1", "m3", "-", "m2", "-", "-", "-", "-"], r.stdout + r.stderr[-800:]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
