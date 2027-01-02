r"""Docs stay in step with the code (plain asserts). Run: .venv\Scripts\python tests\test_docs.py

Checks that make the handover protocol in docs/HANDBOOK.md hard to forget, among them:
1. every source, test and tool file is named in docs/ARCHITECTURE.md (the source file table);
2. every file path AGENTS.md, docs/HANDBOOK.md and docs/ARCHITECTURE.md put in backticks exists on disk (generated or optional paths excepted);
3. the root AGENTS.md, which agents load into every session, stays one page and keeps the hard rules.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")                # the one page agents load by themselves
GUIDE = (ROOT / "docs" / "HANDBOOK.md").read_text(encoding="utf-8")      # the full guide it points to
ARCH = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")   # the source file table lives here
NAMED = "\n".join((AGENTS, GUIDE, ARCH))

# paths that legitimately do not exist in a clean checkout (generated, per-user, or examples)
OPTIONAL = {
    "Class/Size/Grade", "global.ini.mobicockpit-pack.json",
    "cockpit/static/labels.json", "schema_dump.json", "labels.json", "labels.meta.json", "settings.json", "shards.json", "deaths.json", "refinery.json", "hangar.json", "gamesettings_defaults.json", "shipnames.json", "contractinfo.json", "telemetry.json", "paired.json", "window.json",
    "local/audit.json", "local/private_names.txt", "logs/telemetry.log", "logs/missions.log", "logs/unknown_events.log", "dist/mobiCockpit", "docs/DECISIONS.md",
    "Game.log", "missions.log", "unknown_events.log", "telemetry.log", "tray.log", "updater.log", "StarCitizen.exe", "build_manifest.id", "Data/Game2.dcb",   # game files / generated logs
}


def test_every_source_file_is_listed_in_architecture_md():
    wanted = [p for pat in ("cockpit/*.py", "tests/test_*.py", "tools/*.py", "tools/*.ps1", "tests/fixtures/*")
              for p in sorted(ROOT.glob(pat))]
    wanted += [ROOT / "mobicockpit_window.py", ROOT / "cockpit" / "static" / "index.html", ROOT / ".githooks" / "pre-commit", ROOT / ".githooks" / "pre-push"]
    missing = []
    for p in wanted:
        rel = p.relative_to(ROOT).as_posix()
        if p.parent.name == "fixtures":            # fixtures are described as a folder, not one by one
            continue
        if p.name == "__init__.py" and "__init__.py" in ARCH:
            continue
        if rel not in ARCH and p.name not in ARCH:
            missing.append(rel)
    assert not missing, "add these to the source file table in docs/ARCHITECTURE.md: %s" % missing


def tracked():
    """Every file a clean checkout has (or will have after the next commit), so that a file only this PC has does not pass."""
    r = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and r.stdout, "git ls-files failed"
    return [n for n in r.stdout.splitlines() if (ROOT / n).exists()]


def test_every_released_version_has_a_link():
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    heads, links = re.findall(r"(?m)^## \[(\d[\d.]*)\]", log), re.findall(r"(?m)^\[(\d[\d.]*)\]: https://github\.com/h2mCoreAi/mobiCockpit/releases/tag/v\1$", log)
    assert heads == links, sorted(set(heads) ^ set(links))


def test_paths_named_in_the_guides_exist():
    bad, files = [], tracked()
    names = {n.rsplit("/", 1)[-1] for n in files}
    for m in re.finditer(r"`([A-Za-z0-9_./\\-]+\.(?:py|md|ps1|html|json|txt|log|cmd)|[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+)`", NAMED):
        s = m.group(1).replace("\\", "/")
        if s in OPTIONAL or s.startswith(("http", "%APPDATA%", "..", "/")) or "*" in s or "<" in s or " " in s:   # "/..." = URL routes
            continue
        if s.endswith("/") or s.count("/") == 0 and "." not in s:
            continue
        if "/" not in s and s not in names:
            bad.append(s)
        elif "/" in s and s not in files and not any(n.startswith(s.rstrip("/") + "/") for n in files):
            bad.append(s)
    assert not bad, "AGENTS.md, docs/HANDBOOK.md or docs/ARCHITECTURE.md names paths that do not exist: %s" % sorted(set(bad))


def test_every_numbered_guideline_is_in_the_handbook():
    """Guidelines 3 to 12 were once deleted by accident together with a retired one, while the docs and code went on citing them.
    A retired guideline keeps its number and one line."""
    rules = GUIDE[GUIDE.index("\n## 2. "):GUIDE.index("\n## 3. ")]
    missing = [n for n in [str(i) for i in range(1, 16)] + ["13a"] if not re.search(r"^%s\. \*\*" % n, rules, re.M)]
    assert not missing, "docs/HANDBOOK.md section 2 lost these guidelines: %s" % missing


def test_the_root_agents_md_stays_one_page_with_the_hard_rules():
    """Agents load the root AGENTS.md into every session and subagent. It held the whole guide (86 KB) until 2026-12-24; details go in the handbook."""
    assert len(AGENTS) <= 4000, "AGENTS.md is loaded by every agent: put details in docs/HANDBOOK.md (%d characters, limit 4000)" % len(AGENTS)
    assert "`docs/HANDBOOK.md`" in AGENTS and "tools/dev.py doc" in AGENTS and "`docs/PROGRESS.md`" in AGENTS
    rules = ["- **H1** Never read the running game's memory, and never open, scan or inject into its process. Files on disk are fine.",
             "- **H2** Never install a keyboard hook (`SetWindowsHookEx`, raw input).",
             "- **H3** Never kill or force-stop Star Citizen, its launcher or its anti-cheat. Stop only a mobiCockpit you started, by port.",
             "- **H4** Release, tag and push only when the owner says so, patch version numbers only; the procedure is section 3b."]
    assert re.findall(r"^- \*\*H\d.*$", AGENTS, re.M) == rules, "a hard rule in AGENTS.md changed: only the owner changes one, then here and in the handbook too"
    assert re.findall(r"^- \*\*(H\d)\.", GUIDE, re.M) == ["H1", "H2", "H3", "H4"], "docs/HANDBOOK.md section 2 lost a hard rule"
    listed = re.search(r"^Sections: (.*)$", AGENTS, re.M).group(1)
    assert re.findall(r"(?:^|, )(\d+[a-z]?) ", listed) == re.findall(r"^## (\d+[a-z]?)\. ", GUIDE, re.M), "the section list in AGENTS.md differs from the handbook"


def test_hooks_are_executable_in_git():
    """Git on Linux and macOS skips a hook without the bit, and Windows does not show it."""
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        print("skipped: no git here")
        return
    out = subprocess.run(["git", "ls-files", "-s", ".githooks"], cwd=ROOT, capture_output=True, text=True).stdout
    assert out.count("100755 ") == len(out.splitlines()) == 3, out


def test_no_control_characters_in_text_files():
    """Scripted edits once turned backslash-letter sequences into control characters; catch that."""
    bad = []
    skip = {".venv", "node_modules", ".git", "dist", "build", "__pycache__", "logs", "fixtures"}
    for p in ROOT.rglob("*"):
        if not p.is_file() or skip & set(p.parts) or p.suffix.lower() not in {".py", ".md", ".html", ".ps1", ".txt", ".cmd", ""}:
            continue
        data = p.read_bytes()
        if any(c < 32 and c not in (9, 10, 13) for c in data):
            bad.append(p.relative_to(ROOT).as_posix())
    assert not bad, "control characters in: %s" % bad


def test_handover_has_a_start_section_and_a_next_action():
    """A fresh agent must know what to do first without being told: the handbook says how to start and
    docs/PROGRESS.md carries a real, self-contained Next action."""
    assert "## 0. Start here" in GUIDE and "Next action" in GUIDE and "Next action" in AGENTS
    assert "## Session start" in AGENTS and "## Session end / handoff" in AGENTS
    start = AGENTS[AGENTS.index("## Session start"):AGENTS.index("## Session end / handoff")]
    assert "Current Handoff" in start and "tools/dev.py start" in start
    end = AGENTS[AGENTS.index("## Session end / handoff"):]
    assert "search tracked docs for claims the change made false" in end
    progress = (ROOT / "docs" / "PROGRESS.md").read_text(encoding="utf-8")
    first = re.search(r"^## .+$", progress, re.M)
    assert first and first.group(0) == "## Current Handoff", "Current Handoff must be the first ## section"
    handoff = re.search(r"## Current Handoff\n(.*?)(?:\n## |\Z)", progress, re.S)
    assert handoff, "docs/PROGRESS.md needs a '## Current Handoff' section at the top"
    assert progress.index("## Current Handoff") < progress.index("## Next action")
    assert len(handoff.group(0).splitlines()) <= 15 and len(handoff.group(1)) <= 2500, "Current Handoff is at most 15 lines and 2500 characters (%d)" % len(handoff.group(1))
    for word in ("Last commit", "Working tree", "Just completed", "Verified / Not verified", "Next up"):
        assert word in handoff.group(1), "Current Handoff needs '%s'" % word
    m = re.search(r"## Next action[^" + chr(10) + r"]*" + chr(10) + r"(.*?)" + chr(10) + r"## ", progress, re.S)
    assert m, "docs/PROGRESS.md needs a '## Next action' section"
    body = m.group(1)
    assert len(body) > 600, "the Next action is too thin to start from"
    assert len(body) <= 3000, "every session reads the Next action: history goes to docs/PROGRESS_ARCHIVE.md (%d characters, limit 3000)" % len(body)
    assert len(progress) <= 12000, "docs/PROGRESS.md: move older entries to docs/PROGRESS_ARCHIVE.md (%d characters, limit 12000)" % len(progress)
    for word in ("Steps", "Acceptance"):
        assert word in body, "the Next action needs a '%s' part" % word


def test_the_name_carries_no_byline():
    """The product is "mobiCockpit", with no "by ..." after it (owner, 2026-12-26). Window titles, the tray and message boxes use
    cockpit.BRAND. The copyright line in LICENSE is not branding and stays."""
    sys.path.insert(0, str(ROOT))
    from cockpit import BRAND
    assert BRAND == "mobiCockpit"
    shipped = [ROOT / "README.md", ROOT / "PRIVACY.md", ROOT / "tools" / "START-HERE.txt", ROOT / "cockpit" / "static" / "index.html"]
    for f in shipped + sorted((ROOT / "cockpit").glob("*.py")):
        assert not re.search(r"by\s+(<[^>]+>)?TheRealKestryl", f.read_text(encoding="utf-8")), "byline is back in %s" % f.name
    assert "<title>mobiCockpit</title>" in (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    src = (ROOT / "cockpit" / "app.py").read_text(encoding="utf-8")
    for needle in ("create_window(BRAND + \" \" + __version__", "return BRAND + \" - \" + pop_label[tab]", "return BRAND + \" - MFD: \"", "BRAND + \" \" + __version__, pystray.Menu"):
        assert needle in src, "app.py lost the branded title: " + needle
    assert 'MessageBoxW(None, text, BRAND' in src and ", BRAND)" in src        # message box and tray notifications


def test_every_tab_has_in_app_help_and_the_user_docs_name_every_tab():
    """The Help dialog and the tab tooltips must cover every tab, and README and START-HERE must mention every tab by its on-screen name."""
    html = (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    tabs = re.search(r"const TABS = \[(.*?)\];", html, re.S).group(1)
    pairs = re.findall(r'\["(\w+)", "([^"]+)"\]', tabs)
    assert len(pairs) >= 7, pairs
    help_tab = re.search(r"const HELP_TAB = \{(.*?)\n\};", html, re.S).group(1)
    tips = re.search(r"const TAB_TIP = \{(.*?)\};", html, re.S).group(1)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    start = (ROOT / "tools" / "START-HERE.txt").read_text(encoding="utf-8")
    for tid, label in pairs:
        assert re.search(r"\b%s:" % tid, help_tab), "HELP_TAB has no text for the %s tab" % tid
        assert re.search(r"\b%s:" % tid, tips), "TAB_TIP has no tooltip for the %s tab" % tid
        assert label in readme, "README.md does not mention the %s tab" % label
        assert label in start, "tools/START-HERE.txt does not mention the %s tab" % label
    assert 'id="helpbtn"' in html and 'id="helpdlg"' in html


def test_the_menu_bar_never_wraps_and_keeps_one_size_on_every_tab():
    """Owner, 2026-12-14: Settings dropped to a second row and the bar grew on some tabs. Guard the two causes: a CSS rule that lets the header wrap
    above 899 px, and fit() losing the counter-zoom or the shrink-to-fit loop."""
    html = (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    plain = re.sub(r"@media[^{]*\{.*?\}\s*\}", "", html, flags=re.S)                           # the rules outside any media query
    rules = re.findall(r"body\.tabbed\s*>\s*header\s*\{[^}]*flex-wrap:\s*(\w+)", plain)
    assert rules and rules[-1] == "nowrap", "the last body.tabbed > header rule must be flex-wrap:nowrap (found %s)" % rules
    assert re.search(r"@media \(max-width:899px\) \{ body\.tabbed > header \{ flex-wrap:wrap; \} \}", html), "only below 900 px may the header wrap"
    fit = html[html.index("function fit() {"):]
    fit = fit[:fit.index("addEventListener(\"resize\", fit)")]
    assert "hb / s" in fit and "hd.scrollWidth > hd.clientWidth" in fit, "fit() must cancel the tab's zoom on the header and shrink it until it fits on one row"


def test_display_size_is_off_where_it_does_nothing():
    """Flight, On foot and the MFD always fill the window: a Size that can be pressed there feels like a bug (owner, 2026-12-26)."""
    html = (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    assert "const own = pcFills() ? 1" in html, "fit() and the Display window must use the same rule"
    size = html[html.index('row("Size", PC_SIZES'):]
    assert size[:size.index("\n")].endswith("pcFills());"), "Size must be off on the tabs it cannot change"


def test_every_tab_keeps_the_one_page_frame():
    """Owner, 2026-12-23: every tab is drawer, centre, drawer (docs/UI_STANDARD.md, "Page framework"). Guard the two ways a new tab would leave it:
    a body outside #center, and a per-tab rule that hides a column (only detached "bare" windows may)."""
    html = (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    after = html[html.index("</footer>") + len("</footer>"):html.index("<script>")]
    assert not re.sub(r"<!--.*?-->", "", after, flags=re.S).strip(), "page bodies go inside <main id=\"center\">, not after the footer"
    css = re.sub(r"/\*.*?\*/", "", html[html.index("<style>"):html.index("</style>")], flags=re.S)
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not re.search(r"display\s*:\s*none", body):
            continue
        for sel in re.split(r",(?![^()]*\))", selectors):               # commas inside :is(...) do not separate rules
            if re.search(r"data-(tab|grp)", sel) and re.search(r"#(dash|rail|contracts|center)\)?\s*$", sel.strip()):
                assert ".bare" in sel, "a tab must not hide a column of the page frame: " + sel.strip()


def test_both_agent_folders_hold_the_same_roles():
    """Claude Code and Grok Build each read their own folder. Different on purpose: Explore is called scout in .cursor (there `Explore` starts a built-in
    agent), the front matter, and the wording. The same everywhere: the roles, how long a report may be, and the two ports."""
    def roles(folder):
        return {p.stem.lower().replace("explore", "scout"): p.read_text(encoding="utf-8") for p in (ROOT / folder / "agents").glob("*.md")}
    ours, theirs = roles(".claude"), roles(".cursor")
    assert set(ours) == set(theirs), set(ours) ^ set(theirs)
    for role in ours:
        for what in (r"under (\d+) words", r"\b(875\d)\b"):
            a, b = (sorted(set(re.findall(what, t, re.I))) for t in (ours[role], theirs[role]))
            assert a == b, (role, what, a, b)
    for folder, texts in ((".claude", ours), (".cursor", theirs)):
        for role, text in texts.items():               # the root page is not the guide (since 2026-12-24): the only thing to say about it is who edits it
            stale = [line for line in text.splitlines() if "AGENTS.md" in re.sub(r"Leave [^.]*(?:\.md`[^.]*)+to the Director", "", line)]
            assert not stale, "%s/agents, %s: the guide is docs/HANDBOOK.md, not AGENTS.md: %s" % (folder, role, stale)


def test_both_tools_refuse_to_skip_the_git_hooks():
    """The hooks keep private text out of the public repository. The same commands are denied in Grok Build and in both shells of Claude Code."""
    grok = set(re.findall(r'^\s*"Bash\((.*)\)",?\s*$', (ROOT / ".grok" / "config.toml").read_text(encoding="utf-8"), re.M))
    deny = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert len(grok) >= 6 and set(deny) == {"%s(%s)" % (tool, rule) for tool in ("Bash", "PowerShell") for rule in grok}


def test_the_telemetry_switch_is_explained():
    """The game's telemetry is off by default: a new player who is not told so never sees any data."""
    for name in ("README.md", "tools/START-HERE.txt", "cockpit/static/index.html"):
        assert "Game Telemetry to Yes" in (ROOT / name).read_text(encoding="utf-8").replace("*", ""), name + " must say where the game's telemetry is switched on"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
