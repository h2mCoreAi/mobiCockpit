r"""What runs on GitHub, and the locked packages (plain asserts, reads files only). Run: .venv\Scripts\python tests\test_ci.py"""
import tempfile
import shutil
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import lock  # noqa: E402

FLOWS = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / ".github" / "workflows").glob("*.yml")}
INSTALL = "-m pip install --require-hashes --build-constraint requirements-lock.txt -r requirements-lock.txt"


def test_every_action_is_pinned_and_every_install_is_locked():
    assert {"build.yml", "test.yml"} <= set(FLOWS)
    for name, text in FLOWS.items():
        for used in re.findall(r"uses:\s*(\S+)", text):
            assert re.search(r"@[0-9a-f]{40}$", used), (name, used)
        assert re.search(r"^permissions:\n  contents: read$", text, re.M), name
        for line in re.findall(r"^.*pip install.*$", text, re.M):
            assert INSTALL in line or line.endswith("-m pip install --require-hashes -r tools/lint/requirements.txt") or "throw" in line, (name, line)
        for line in re.findall(r"^.*\bnpm .*$", text, re.M):
            assert line.strip() == "npm ci --ignore-scripts --prefix tools/lint" or "throw" in line, (name, line)
        assert "npm ci" in text, "%s runs the tests: without the lint one is skipped, which fails" % name


def test_dependabot_watches_what_is_locked():
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert re.findall(r"package-ecosystem: (\S+)", text) == ["pip", "github-actions", "npm"] and "directory: /tools/lint" in text
    vpk = re.search(r"tool install -g vpk --version (\S+)", FLOWS["build.yml"]).group(1)
    assert "dependency-name: velopack" in text and "velopack==%s \\\n" % vpk in lock.LOCK.read_text(encoding="utf-8"), "velopack and vpk go together"


def test_a_push_and_a_pull_request_run_the_tests_without_any_rights():
    """A pull request runs a stranger's code: it must never see a secret, write, or run in the repository's own context."""
    text = FLOWS["test.yml"]
    assert re.search(r"^  push:\n    branches: \[main\]\n  pull_request:$", text, re.M) and r"tools\dev.py test" in text
    for word in ("secrets.", "pull_request_target", "write", "github.token", "GITHUB_TOKEN", "gh release"):
        assert word not in text.split("\non:", 1)[1], word


def test_a_wrong_tag_stops_the_build_at_once():
    steps = FLOWS["build.yml"].split("      - name: ")
    assert "does not match version" in steps[1] and "pip install" not in steps[1]


def test_no_game_data_or_big_file_is_tracked():
    """The same rule as .githooks/pre-commit, for clones without the hook."""
    git = ["git", "-c", "safe.directory=*", "-C", str(ROOT), "ls-files", "-z"]
    names = [n for n in subprocess.run(git, capture_output=True, timeout=60).stdout.decode("utf-8").split("\0") if n]
    assert len(names) > 100
    bad = [n for n in names if re.search(r"(^|/)p4kx-|catalog.*\.json|\.markers\.json$|\.p4k$|\.dcb$|\.zst$", n, re.I)]
    big = [n for n in names if (ROOT / n).is_file() and (ROOT / n).stat().st_size > 5_000_000]
    assert not bad and not big, (bad, big)


def test_the_readme_names_the_zip_of_this_version():
    version = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "cockpit" / "__init__.py").read_text(encoding="utf-8")).group(1)
    zips = set(re.findall(r"mobiCockpit-(\d+\.\d+\.\d+)-win64\.zip", (ROOT / "README.md").read_text(encoding="utf-8")))
    assert zips == {version}, zips


def test_the_release_script_shows_why_a_test_failed():
    text = (ROOT / "tools" / "release.ps1").read_text(encoding="utf-8")
    stage = text[text.index("# ---- 1 tests"):text.index("# ---- 2 build")]
    assert '"dev.py") test' in stage and "$LASTEXITCODE" in stage and "$null" not in stage


def test_the_lock_names_every_package_with_a_hash():
    text = lock.LOCK.read_text(encoding="utf-8")
    entries = re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)((?: \\\n    --hash=sha256:[0-9a-f]{64})+)$", text, re.M)
    assert len(entries) == len(re.findall(r"^[^#\s].*==", text, re.M)) and len(entries) >= 20, "a package without a hash, or a damaged line"
    plain = lambda s: re.sub(r"[-_.]+", "-", s).lower()                                     # noqa: E731
    locked = {plain(n): v for n, v, _ in entries}
    for f in ("requirements.txt", "requirements-window.txt"):
        for line in (ROOT / f).read_text(encoding="utf-8").splitlines():
            m = re.match(r"([A-Za-z0-9_-]+)([>=]=)([\d.]+)", line)
            if m:
                have = locked[plain(m.group(1))]
                num = lambda v: [int(x) for x in v.split(".")]                               # noqa: E731
                assert have == m.group(3) if m.group(2) == "==" else num(have) >= num(m.group(3)), line


def test_the_lock_takes_windows_files_and_a_source_archive_only_without_a_wheel():
    f = lambda name, kind="bdist_wheel", **kw: dict(filename=name, packagetype=kind, digests={"sha256": name}, **kw)   # noqa: E731
    src = f("a.tar.gz", "sdist")
    files = [f("a-cp314-win_amd64.whl"), f("a-py3-none-any.whl"), f("a-manylinux_x86_64.whl"), f("b-win_amd64.whl", yanked=True), src]
    assert [x["filename"] for x in lock.usable(files)] == ["a-cp314-win_amd64.whl", "a-py3-none-any.whl"]
    assert lock.usable([src]) == [src] and lock.entry("a", "1", [src]) == "a==1 \\\n    --hash=sha256:a.tar.gz\n"
    try:
        lock.entry("a", "1", [f("a-manylinux_x86_64.whl")])
    except SystemExit:
        pass
    else:
        raise AssertionError("a package that cannot be installed here must stop the lock")


def test_old_releases_are_removed_but_never_their_tags():
    """A new release removes all but itself and the one before (owner, 2026-12-26); tags and source stay, pre-releases are left alone."""
    step = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8").split("Keep only this release and the one before it")[1]
    assert '--exclude-pre-releases' in step and 'grep -v -x -F "$TAG"' in step and "tail -n +2" in step
    assert "--cleanup-tag" not in step and "continue-on-error: true" in step


def test_the_package_can_load_its_window_from_a_downloaded_zip():
    """Unzipped downloads carry Windows' mark; without this .NET setting the app opened in the browser (0.7.8, 2026-12-26)."""
    assert '<loadFromRemoteSources enabled="true"/>' in (ROOT / "tools" / "mobiCockpit.exe.config").read_text(encoding="utf-8")
    build = (ROOT / "tools" / "build.ps1").read_text(encoding="utf-8")
    assert 'Join-Path $out "mobiCockpit.exe.config"' in build and '"mobiCockpit.exe", "mobiCockpit.exe.config"' in build


def test_a_build_never_damages_a_copy_that_is_running():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    with tempfile.TemporaryDirectory() as d:
        app = pathlib.Path(d) / "mobiCockpit"
        (app / "sub").mkdir(parents=True)
        for name in ("a.txt", "sub/b.txt", "z.txt"):
            (app / name).write_text("x")
        exe = app / "mobiCockpit.exe"
        shutil.copy(pathlib.Path(os.environ["SystemRoot"]) / "System32" / "PING.EXE", exe)
        before = sorted(p.name for p in app.rglob("*"))
        p = subprocess.Popen([str(exe), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL)
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools" / "build.ps1"),
                                "-OutDir", d, "-Python", sys.executable], capture_output=True, text=True, timeout=60)
        finally:
            p.kill()
            p.wait()
        assert r.returncode != 0 and "Nothing was changed" in " ".join((r.stdout + r.stderr).split()), r.stderr[-500:]
        assert sorted(q.name for q in app.rglob("*")) == before and [q.name for q in pathlib.Path(d).iterdir()] == ["mobiCockpit"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
