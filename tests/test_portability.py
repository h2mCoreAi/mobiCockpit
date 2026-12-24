"""What works on the developer's PC must work on another one: other Windows languages, other user names."""
import ast
import io
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cockpit import gamefiles, optionedit

# tasklist on German Windows with the game closed, in the console's code page: the u-umlaut is byte 0x81, which cp1252 cannot read
GERMAN = "INFORMATION: Es werden keine Aufgaben ausgeführt.".encode("cp850")


def test_the_game_check_reads_another_languages_answer():
    real, platform = subprocess.run, sys.platform

    def german(args, **kw):
        kw.pop("creationflags", None)
        if kw.get("text"):
            kw.setdefault("encoding", "cp1252")                    # that PC's, whatever this one uses
        return real([sys.executable, "-c", "import sys; sys.stdout.buffer.write(%r)" % GERMAN], **kw)

    subprocess.run, sys.platform = german, "win32"
    try:
        assert gamefiles.game_running() is False
        assert optionedit.game_running_strict() is False
    finally:
        subprocess.run, sys.platform = real, platform


def _calls():
    for path in sorted((ROOT / "cockpit").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                f = node.func
                name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
                kws = {k.arg: k.value for k in node.keywords}
                yield "%s:%d" % (path.name, node.lineno), node, f, name, kws


def test_guard_text_from_another_program_says_how_to_read_bad_bytes():
    bad = [at for at, _, f, name, kws in _calls()
           if isinstance(f, ast.Attribute) and getattr(f.value, "id", "") == "subprocess" and name in ("run", "Popen", "check_output")
           and {"text", "universal_newlines", "encoding"} & set(kws) and "errors" not in kws]
    assert not bad, "give errors=\"replace\": %s" % bad


def test_guard_text_files_say_their_encoding():
    bad = []
    for at, node, f, name, kws in _calls():
        if isinstance(f, ast.Name) and name == "open":
            mode = node.args[1] if len(node.args) > 1 else kws.get("mode")
            if "b" not in str(getattr(mode, "value", "r")) and "encoding" not in kws:
                bad.append(at)
        elif isinstance(f, ast.Attribute) and name in ("read_text", "write_text"):     # a bare read_text() is our own helper
            if "encoding" not in kws and len(node.args) < (1 if name == "read_text" else 2):
                bad.append(at)
    assert not bad, "give encoding=: %s" % bad


def test_console_output_survives_a_name_the_console_cannot_write():
    from cockpit import runner
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    runner.safe_console(out, None)                                 # None: the windowed app has no console
    print("C:/Users/测试/telemetry.log", file=out)
    out.flush()
    assert b"telemetry.log" in out.buffer.getvalue()


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
print("ok")
