r"""License collection tests (plain asserts). Run: .venv\\Scripts\\python tests\\test_licenses.py"""
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import licenses  # noqa: E402


def test_every_shipped_component_has_its_license():
    with tempfile.TemporaryDirectory() as d:
        names = licenses.collect(d)
        out = pathlib.Path(d)
        assert {"Python", "WebView2", "Orbitron", "pystray", "grpcio", "pywebview", "velopack"} <= set(names)
        for n in names:
            assert (out / "licenses" / (n + ".txt")).stat().st_size > 500, n
        assert "GNU LESSER GENERAL PUBLIC LICENSE" in (out / "licenses" / "pystray.txt").read_text(encoding="utf-8")
        assert "MIT License" in (out / "LICENSE.txt").read_text(encoding="utf-8")


def test_the_notices_name_them_all():
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8").lower()
    for n in licenses.locked():
        assert n.lower() in licenses.BUILD_ONLY or n.lower() in notices, n


def test_a_component_without_a_text_stops_the_build():
    real, licenses.texts = licenses.texts, lambda n: []
    try:
        with tempfile.TemporaryDirectory() as d:
            licenses.collect(d)
        raise AssertionError("no error")
    except SystemExit as e:
        assert "no license text for" in str(e)
    finally:
        licenses.texts = real


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
