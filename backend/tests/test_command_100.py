"""10.0 dev.3: the command center in chat (approved plan 2.2, D4/D5), Windows and Web, in Node with stand-ins for the app.
Opening a page and searching run at once and say so; tasks, projects and study plans are proposals; a question about a
page gets the normal answer with an Open button first; anything else is answered as before."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _run(platform: str, messages: list[str]) -> list[dict]:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mod = json.dumps((ROOT / "frontend" / "command-ui.js").resolve().as_uri())
    pages = json.dumps(json.loads((ROOT / "frontend" / "destinations.json").read_text(encoding="utf-8"))["destinations"])
    script = f"""
const calls = [];
const el = (id) => ({{ id, value: '', focus() {{ calls.push(['focus', id]); }} }});
const fields = {{ taskReq: el('taskReq'), projName: el('projName') }};
Object.assign(globalThis, {{
  PLATFORM: {json.dumps(platform)}, PAGES: {pages}, voice: {{ first: false }},
  pageKey: (d) => ({json.dumps(platform)} === 'web' ? d.web : d.windows),
  esc: (s) => String(s), $: (sel) => fields[sel.slice(1)] || null,
  addMsg: (role, html) => {{ calls.push(['msg', html]); return {{ querySelector: () => ({{ addEventListener() {{}} }}) }}; }},
  speak: () => {{}}, toast: () => {{}},
  LAUNCH: new Proxy({{}}, {{ get: (_, k) => () => calls.push(['launch', k]) }}),
  openPalette: (q) => calls.push(['palette', q]), openTasks: async () => calls.push(['tasks']), pickTemplate: (t) => calls.push(['template', t]),
  openProjects: async () => calls.push(['projects']), agentOffer: async (t) => {{ calls.push(['offer', t]); return true; }},
}});
const m = await import({mod});
const out = [];
for (const t of {json.dumps(messages)}) {{ calls.length = 0; const handled = await m.handle(t); out.push({{ text: t, handled, calls: calls.slice(), taskReq: fields.taskReq.value, projName: fields.projName.value }}); }}
console.log(JSON.stringify(out));"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_windows_commands():
    r = {x["text"]: x for x in _run("desktop", [
        "open my calendar", "find documents about RAG", "Start an AI task to summarise this week's news", "create a project called Thesis",
        "Create a learning plan for MLOps for the next month", "How do I add a goal?", "what is RAG?", "open privacy center"])}
    assert r["open my calendar"]["handled"] and ["launch", "calendar"] in r["open my calendar"]["calls"]
    assert any(c[0] == "msg" and "Opened <b>Calendar</b>" in c[1] for c in r["open my calendar"]["calls"])
    assert r["find documents about RAG"]["handled"] and ["palette", "RAG"] in r["find documents about RAG"]["calls"]
    t = r["Start an AI task to summarise this week's news"]
    assert t["handled"] and ["template", "custom"] in t["calls"] and t["taskReq"] == "summarise this week's news"   # filled in, not started
    p = r["create a project called Thesis"]
    assert p["handled"] and ["projects"] in p["calls"] and p["projName"] == "Thesis"                                   # filled in, not created
    s = r["Create a learning plan for MLOps for the next month"]
    assert s["handled"] and ["offer", "ask the learning agent to create a learning plan for MLOps over 30 days"] in s["calls"]
    g = r["How do I add a goal?"]
    assert g["handled"] is False and any(c[0] == "msg" and "Open Goals & habits" in c[1] for c in g["calls"])
    assert r["what is RAG?"] == {**r["what is RAG?"], "handled": False, "calls": []}                                 # answered as before
    assert r["open privacy center"]["handled"] is False                                                             # not a LAUNCH page on Windows


def test_web_commands():
    r = {x["text"]: x for x in _run("web", ["start a task to compare vector databases", "open transcripts", "open ask about an image"])}
    assert ["offer", "ask the productivity agent to compare vector databases"] in r["start a task to compare vector databases"]["calls"]
    assert ["launch", "transcripts"] in r["open transcripts"]["calls"]
    assert r["open ask about an image"]["handled"] is False                                                          # no image page on the Web


def test_chat_checks_commands_first():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    i, j = app.index("await commandCenter(text, speakAnswer)"), app.index("await abhiAction(text)) return;")
    assert i < j and "'./command-ui.js'" in (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
