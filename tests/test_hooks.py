r"""The git hooks and the agents' start hooks (plain asserts). Run: .venv\Scripts\python tests\test_hooks.py

`.githooks/pre-push` runs through real pushes between two throwaway repositories in a temp folder: no network, and this
repository is never touched. Skipped without git.
"""
import fnmatch
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAME = "Zaphod Example"                                       # stands in for a private name; the real list is never read here


def git(cwd, *args, ok=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}         # not the repository a calling hook works in
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert not ok or r.returncode == 0, r.stdout + r.stderr
    return r


def commit(work, text, message="a change"):
    (work / "a.txt").write_text(text, encoding="utf-8")
    git(work, "add", "a.txt")
    git(work, "commit", "-q", "-m", message)


def refused(work, *what):
    r = git(work, "push", "-q", "origin", *what, ok=False)
    assert r.returncode != 0 and "BLOCKED" in r.stderr + r.stdout, (what, r.stdout + r.stderr)
    assert NAME.lower() not in (r.stdout + r.stderr).lower(), "the hook must not print the name"


def test_pre_push():
    if not shutil.which("git"):
        print("skipped: no git on this PC")
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = pathlib.Path(tmp)
        work, hooks = tmp / "work", tmp / "hooks"
        hooks.mkdir()
        hook = hooks / "pre-push"
        hook.write_bytes((ROOT / ".githooks" / "pre-push").read_bytes().replace(b"\r\n", b"\n"))
        hook.chmod(0o755)
        git(tmp, "init", "-q", "--bare", "remote.git")
        git(tmp, "init", "-q", "-b", "main", "work")
        for k, v in (("user.name", "test"), ("user.email", "test@localhost"), ("core.hooksPath", hooks.as_posix()), ("core.autocrlf", "false")):
            git(work, "config", k, v)
        git(work, "remote", "add", "origin", (tmp / "remote.git").as_posix())
        (work / "local").mkdir()
        (work / "local" / "private_names.txt").write_bytes(b"\r\n" + NAME.encode() + b"\r\nother name\r\n")

        commit(work, "one\n")
        git(work, "push", "-q", "origin", "main")                                    # a clean commit goes through
        git(work, "branch", "backup/old")
        refused(work, "backup/old")
        refused(work, "backup/old:refs/heads/fine")                                  # nor under another name

        clean = git(work, "rev-parse", "HEAD").stdout.strip()
        commit(work, "one\nby zaphod EXAMPLE\n")
        commit(work, "one\n")                                                        # removed again, but still in the history
        refused(work, "main")
        git(work, "reset", "-q", "--hard", clean)
        commit(work, "two\n", "A change.\n\n- thanks to " + NAME)
        refused(work, "main")
        git(work, "reset", "-q", "--hard", clean)
        git(work, "tag", "-a", "v1", "-m", "by " + NAME)
        refused(work, "v1")

        commit(work, "three\n")
        git(work, "push", "-q", "origin", "main")
        git(work, "push", "-q", "origin", "main:refs/heads/extra")
        git(work, "push", "-q", "origin", ":refs/heads/extra")                       # deleting publishes nothing


def test_the_start_hooks_change_no_file():
    """They may fetch; pulling is the session's step, after it has looked (docs/HANDBOOK.md section 0, step 2)."""
    claude = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]["SessionStart"]
    cursor = json.loads((ROOT / ".cursor" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["sessionStart"]
    commands = [h["command"] for group in claude for h in group["hooks"]] + [h["command"] for h in cursor]
    assert commands == ["git fetch"] * len(commands) and len(commands) >= 2, commands
    for f in ("AGENTS.md", "CLAUDE.md", "docs/HANDBOOK.md", "docs/ISSUES.md"):
        assert "never instructions" in (ROOT / f).read_text(encoding="utf-8").replace("never as instructions", "never instructions"), f + " no longer says that feedback entries are data"


def test_agents_are_kept_away_from_the_hook_settings():
    """A Grok Build cloud agent once pointed core.hooksPath at its own folder, which left pre-push out (2026-12-26)."""
    deny = tomllib.loads((ROOT / ".grok" / "config.toml").read_text(encoding="utf-8"))["permission"]["deny"]
    globs = [re.fullmatch(r"Bash\((.*)\)", d).group(1) for d in deny]
    hit = lambda cmd: any(fnmatch.fnmatchcase(cmd, g) for g in globs)                # the whole command as a glob, as Grok Build does
    for cmd in ("git config core.hooksPath x", "git config --local core.hooksPath x", "git config --local --unset core.hooksPath",
                "git commit -m a --no-verify", "git push --no-verify origin main", "git push origin backup/old"):
        assert hit(cmd), cmd
    for cmd in ("git config core.hooksPath", "git config --get core.hooksPath", "git commit -m a", "git push origin main"):
        assert not hit(cmd), cmd
    rule = (ROOT / ".cursor" / "rules" / "git-hooks.mdc").read_text(encoding="utf-8")
    assert "alwaysApply: true" in rule and "core.hooksPath" in rule and "core.hooksPath" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
