"""7.9 / 8.0: the Web app's rules (os-core.js) against the same cases as the Python reference (in three time zones), the Web
app's local engines (plans, AI suggestions, habit reminders, overview), and the additive desktop/Web wiring (sidebar, pages,
Ctrl+K, offline cache, voice-first mode, the image panel on the Windows app only)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = HERE / "data"


def _node(script: str, *args: str, tz: str | None = None) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    env = {**os.environ, **({"TZ": tz} if tz else {})}
    out = subprocess.run([node, str(HERE / "js" / script), *args], capture_output=True, text=True, encoding="utf-8", timeout=120, env=env)
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("tz", [None, "America/New_York", "Asia/Kolkata"])
def test_web_rules_match_the_shared_cases(tz):
    r = _node("os_harness.js", str(DATA), str(ROOT / "frontend"), tz=tz)
    assert r["failed"] == [], r["failed"]
    assert r["passed"] >= 73


@pytest.mark.parametrize("tz", [None, "Pacific/Auckland", "America/Los_Angeles"])
def test_web_local_engines(tz):
    r = _node("os_local_harness.js", str(ROOT / "frontend"), tz=tz)
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == 52          # 28 + 5 model-recommendation visibility checks (8.0 UI pass) + 5 connections (8.5) + 9 graph (9.2) + 5 review reminder (9.8)


def test_desktop_and_web_wiring_is_additive():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    side = html[html.index('aria-label="Workspace"><button'):]
    side = side[:side.index("</div>")]
    keys = ("overview", "tasks", "calendar", "focus", "goals", "skills", "research", "actions", "voicefirst", "vision", "projects", "documents", "models", "system")
    order = [side.index(f'data-go="{k}"') for k in keys]
    assert order == sorted(order)                                                    # added; nothing removed or reordered
    for sheet, body, close in (("osSheet", "osBody", "osClose"), ("visionSheet", "visionBody", "visionClose"), ("actionsSheet", "actionsBody", "actionsClose")):
        assert f'id="{sheet}"' in html and f'id="{body}"' in html and f'id="{close}"' in html
    assert 'id="voiceFirstBar"' in html and 'id="chatImage"' in html and 'id="chatMic"' in html
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "overview: () => openOverview(), voicefirst: () => startVoiceFirst(), vision: () => openVision()," in app
    import json as _json   # 10.0 dev.2: the palette lists every page from destinations.json
    _pages = {d["id"]: d for d in _json.loads((ROOT / "frontend" / "destinations.json").read_text(encoding="utf-8"))["destinations"]}
    assert "...pageCommands()," in app
    for k in ("overview", "voicefirst", "vision", "actions"):
        assert _pages[k]["windows"] == k, k
    assert "monthly review" in _pages["overview"]["words"]                                # still found by "monthly review"
    assert "osSheet: 'openOverview', visionSheet: 'openVision'" in app
    # voice-first extends the existing hands-free conversation; the Hands-free setting keeps working as before
    assert "if (state.handsFree || voice.first) voice.conversation = true;" in app
    assert "voice.conversation && (state.handsFree || voice.first) && !voice.listening" in app
    assert "if (voice.first) { voiceFirstTurn(text); return; }" in app
    assert "$('#chatImage')?.classList.toggle('hidden', PLATFORM === 'web');" in app   # image questions: Windows app only
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    for f in ("os-ui.js", "os-core.js", "vision-ui.js", "actions-ui.js", "actions-core.js"):
        assert f"'./{f}'" in sw
    assert "'/research', '/actions', '/os', '/vision'," in sw


def test_web_never_calls_out_for_the_new_features():
    for f in ("os-ui.js", "os-core.js", "vision-ui.js", "actions-ui.js"):
        src = (ROOT / "frontend" / f).read_text(encoding="utf-8")
        assert "http://" not in src and "https://" not in src, f                     # no external URL anywhere
    v = (ROOT / "frontend" / "vision-ui.js").read_text(encoding="utf-8")
    assert "api('/vision/ask'" in v and "Not available in the Web app" in v           # the local backend only; Web says so


def test_every_sidebar_destination_has_a_live_launcher_entry():
    """8.0 audit fix: the sidebar's Knowledge button (data-go="documents") did nothing since 7.4.0-dev.1, because a trailing
    comment had swallowed the `documents:` entry of LAUNCH. Every data-go in the sidebar must be a real (uncommented) key."""
    import re
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    block = app[app.index("const LAUNCH = {"):]
    block = block[:block.index("\n};")]
    live = set()
    for line in block.splitlines():
        code = line.split("//", 1)[0]
        live |= set(re.findall(r"\b([a-z]+): \(\) =>", code))
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    side = set(re.findall(r'class="side-btn side-go[^"]*" data-go="([a-z]+)"', html))
    assert side and side <= live, sorted(side - live)


def test_phones_reach_every_sidebar_page_from_more():
    """8.0 stabilization fix: phones don't show the sidebar; the pages added in 7.4-8.0 (Calendar, Focus, Goals, Skills,
    Research, Abhi actions, overview, voice-first, image questions) were missing from More, so on a phone-width screen
    they were reachable only through search. Every sidebar destination must be in More (or be a main tab)."""
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    more = app[app.index("function renderMore() {"):]
    more = more[:more.index("\n}\n")]
    needed = {"overview": "openOverview()", "tasks": "openTasks()", "calendar": "openCalendar()", "focus": "openFocus()", "goals": "openGoals()",
              "skills": "openSkills()", "research": "openResearch()", "actions": "openActions()", "voicefirst": "startVoiceFirst()",
              "vision": "openVision()", "projects": "openProjects()", "documents": "$('#openKnowledge').click()", "models": "LAUNCH.models()",
              "system": "$('#openSystem').click()"}
    missing = [k for k, call in needed.items() if call not in more]
    assert not missing, missing


def test_service_worker_installs_without_desktop_only_files():
    """8.0 stabilization fix: the standalone Web package leaves out mock-data.js, and the service worker's addAll failed on
    that 404, so the Web app never got its offline cache (verified: install -> "redundant"). Optional files may be missing;
    every other shell file must exist (a missing required file still fails the install)."""
    import re
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    shell = re.findall(r"'\./([^']*)'", sw[sw.index("const SHELL = ["):sw.index("];", sw.index("const SHELL = ["))])
    optional = set(re.findall(r"'\./([^']+)'", sw[sw.index("const OPTIONAL_SHELL"):sw.index("\n", sw.index("const OPTIONAL_SHELL"))]))
    assert optional == {"mock-data.js"}
    assert "c.addAll(" not in sw and "OPTIONAL_SHELL.has(u)" in sw and "throw e" in sw
    # each file is fetched, must be HTTP 200 unless optional, then put (put replaces an existing entry)
    assert "c.add(" not in sw and "c.put(req, res)" in sw and "if (!res.ok) throw" in sw
    # readiness fix: the navigation copy is cloned before the page reads the body (cloning later threw "Response body is
    # already used", captured from Chrome's ServiceWorker errors) and error pages are never stored as the offline shell
    assert "c.put('./index.html', res.clone())" not in sw
    assert "if (res.ok) { const copy = res.clone(); caches.open(CACHE_NAME).then((c) => c.put('./index.html', copy)); }" in sw
    missing = [f for f in shell if f and f not in optional and not (ROOT / "frontend" / f).exists()]
    assert not missing, missing


def test_markdown_nested_lists_chat_clipping_and_new_chat_shortcut():
    """8.0 UI-pass fixes, checked directly: nested Markdown lists render nested (they were flattened), chat bubbles may shrink
    below their content width (a wide code line or table clipped answers on phones), and the Home "New chat" shortcut
    opens the chat (it stayed on Home)."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    code = app[app.index("const HL_SETS"):app.index("/** 6.1: copy text")]
    script = ("const vm=require('vm'); const ctx={}; vm.createContext(ctx);"
              "vm.runInContext('const esc=(s)=>String(s).replace(/&/g,\"&amp;\").replace(/</g,\"&lt;\").replace(/>/g,\"&gt;\");'+"
              + json.dumps(code) + "+';this.md=md;',ctx);"
              "console.log(JSON.stringify(" + json.dumps(["1. First\n2. Second\n   - nested a\n   - nested b\n3. Third", "- a\n  1. x\n- b", "- one\n- two\n\ntext"])
              + ".map((t) => ctx.md(t))))")
    import tempfile
    f = Path(tempfile.mkdtemp(prefix="md-")) / "md_check.js"            # a short path (pytest's tmp_path can exceed MAX_PATH)
    f.write_text(script, encoding="utf-8")                              # too long for a Windows command line
    r = subprocess.run([node, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-400:]
    out = json.loads(r.stdout)
    assert out[0] == "<ol><li>First</li><li>Second<ul><li>nested a</li><li>nested b</li></ul></li><li>Third</li></ol>"
    assert out[1] == "<ul><li>a<ol><li>x</li></ol></li><li>b</li></ul>"
    assert out[2] == "<ul><li>one</li><li>two</li></ul><p>text</p>"
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    assert ".msg > .bubble { min-width: 0; }" in css and "max-width: min(72ch, calc(100% - 26px - var(--sp-3)))" in css
    ui = (ROOT / "frontend" / "os-ui.js").read_text(encoding="utf-8")
    assert "['chat', 'New chat', '.tab[data-tab=\"chat\"] svg', () => { window.newChat?.(); window.switchTab('chat'); }]" in ui
