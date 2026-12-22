"""9.7 dev.3: the Agent Workspace screen (frontend/workspace-ui.js) on Windows and the Web app.
The pure helpers run in Node against the real catalogue; the wiring (page, sidebar, launcher, offline cache) is checked
statically, like the other screens' tests."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FE = ROOT / "frontend"


def _node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    return node


SCRIPT = r"""
globalThis.PLATFORM = 'web';
const ui = await import(UI);
const fs = require('fs');
const CAT = JSON.parse(fs.readFileSync(CATFILE, 'utf8'));
const failed = []; let passed = 0;
const ok = (c, what) => { if (c) passed++; else failed.push(what); };

ok(ui.paramsFromName('llama3.2:3b') === 3 && ui.paramsFromName('qwen2.5:1.5b-instruct') === 1.5, 'ollama sizes');
ok(ui.paramsFromName('Qwen2.5-1.5B-Instruct-q4f16_1-MLC') === 1.5 && ui.paramsFromName('Llama-3.2-1B-Instruct-q4f16_1-MLC') === 1, 'browser sizes');
ok(ui.paramsFromName('mistral') === null && ui.paramsFromName(null) === null, 'unknown size');

const web = ui.directory(CAT, 'web', 'Llama-3.2-1B-Instruct-q4f16_1-MLC');
ok(!web.agents.some((a) => a.id === 'documents') && web.elsewhere.some((a) => a.id === 'documents'), 'documents elsewhere on the Web');
ok(web.agents.every((a) => a.online === 'never'), 'never online on the Web');
ok(web.agents.find((a) => a.id === 'coding').model_ok === false && web.agents.find((a) => a.id === 'learning').model_ok === true, 'model fit');
const win = ui.directory(CAT, 'windows', 'llama3.2:3b');
ok(win.agents.find((a) => a.id === 'research').online === 'ask_each_time' && win.elsewhere.length === 0, 'windows directory');
ok(win.never.every((n) => ui.NEVER_WORDS[n]), 'every forbidden step has words');
ok(win.agents.every((a) => a.steps.every((s) => s.label && s.risk)), 'step labels');

const wf = (id, status, extra = {}) => ({ id, status, title: id, steps: [], created_at: 1, updated_at: 2, ...extra });
const list = [wf('a', 'running'), wf('b', 'waiting_approval', { waiting_for: 's' }), wf('c', 'completed', { report: 'R', finished_at: 50 }),
  wf('d', 'cancelled', { finished_at: 40 }), wf('e', 'failed', { updated_at: 45 }), wf('f', 'planned')];
ok(ui.waiting(list).map((w) => w.id).join() === 'b', 'approvals');
ok(ui.withReport(list).map((w) => w.id).join() === 'c', 'reports');
ok(list.filter(ui.isActive).map((w) => w.id).join() === 'a,b,e,f', 'active');
const rows = ui.historyRows(list, [{ id: 't1', title: 'Summary', status: 'done', created_at: 48 }], [{ id: 'x1', action: 'add_goal', label: 'Add a goal', status: 'done', at: 60 }]);
ok(rows.map((r) => r.id).join() === 'x1,c,t1,e,d' && rows[0].kind === 'action' && rows[2].kind === 'task', 'history merged newest first');
ok(ui.historyRows([wf('z', 'completed', { outcome: 'partial', finished_at: 3 })])[0].status === 'partial', 'honest outcome');

const b = (s, r = false) => ui.buttons(wf('w', s), r).join();
ok(b('planned') === 'start,cancel,delete' && b('running', true) === 'pause,cancel' && b('paused') === 'resume,cancel,delete', 'buttons');
ok(b('waiting_approval') === 'cancel,delete' && b('completed') === 'delete' && b('cancelled') === 'delete', 'buttons when done');
ok(ui.statusWords('waiting_approval') === 'Waiting for your answer' && ui.statusWords('partial').includes('skipped'), 'status words');

// 9.7 dev.4: what a reading step reads in the browser, each behind its permission
const allowed = new Set(['assistant.memories.local', 'search.semantic.local']);
const deps = {
  allows: async (c) => allowed.has(c),
  memories: async () => [{ category: 'goal', content: 'I am learning RAG for work' }, { category: 'fact', content: 'old RAG note', expires_at: 1 }],
  messages: async () => [{ role: 'user', content: 'How do RAG pipelines chunk documents?' }, { role: 'assistant', content: 'Kubernetes pods' }],
  sections: async () => [{ id: 'goals', title: 'Goals', items: [{ text: 'Learn RAG — 40%' }] }, { id: 'agenda', title: "Today's agenda", items: [] }],
  skills: async () => ({ skills: [{ skill: 'Python', score: 72, level: 'Strong', confidence: 'high' }], focus: [], strongest: [] }),
  study: () => ({ lessons: { a: { title: 'RAG basics', markdown: 'Chunking and retrieval' } }, stories: [] }),
};
const refused = async (p) => { try { await p; return null; } catch (e) { return e.message; } };
ok((await ui.webRead('search_memory', 'RAG', deps)) === '- Memory (goal): I am learning RAG for work', 'memories (expired left out)');
ok((await ui.webRead('search_notes', 'RAG chunk', deps)).split('\n').length === 2, 'chats and lessons');
ok((await ui.webRead('read_goals', 'x', deps)) === 'Goals:\n- Learn RAG — 40%' && (await ui.webRead('read_agenda', 'x', deps)).startsWith('Nothing is on'), 'home sections');
ok((await ui.webRead('read_career', 'x', deps)).includes('- Python: 72'), 'skills');
ok((await refused(ui.webRead('find_docs', 'x', deps))).includes('computer and phone apps only'), 'no documents on the Web');
allowed.delete('assistant.memories.local');
ok((await refused(ui.webRead('read_goals', 'x', deps))) === ui.WEB_READ_OFF.memories && (await refused(ui.webRead('search_memory', 'RAG', deps))) === ui.WEB_READ_OFF.memories, 'memories switch');
allowed.delete('search.semantic.local');
ok((await refused(ui.webRead('search_notes', 'RAG', deps))) === ui.WEB_READ_OFF.search, 'search switch');
console.log(JSON.stringify({ passed, failed }));
"""


def test_workspace_helpers():
    node = _node()
    script = (SCRIPT.replace("UI", json.dumps((FE / "workspace-ui.js").resolve().as_uri()))
              .replace("CATFILE", json.dumps(str(FE / "agents.json"))))
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == 24


def test_workspace_is_wired_everywhere():
    html = (FE / "index.html").read_text(encoding="utf-8")
    js = (FE / "app.js").read_text(encoding="utf-8")
    sw = (FE / "sw.js").read_text(encoding="utf-8")
    assert 'id="workspaceSheet"' in html and 'id="workspaceBody"' in html and 'id="workspaceClose"' in html
    assert len(re.findall(r'role="tab" data-tab="(agents|active|approvals|history|reports)"', html)) == 5
    assert html.count('data-go="agents"') == 2                                  # the sidebar and the launcher
    assert "agents: () => openWorkspace()" in js and "workspaceSheet: 'agents'" in js
    assert "import('./workspace-ui.js')" in js
    assert "'./workspace-ui.js'" in sw


def test_workspace_asks_before_anything_final_and_has_no_network_of_its_own():
    ui = (FE / "workspace-ui.js").read_text(encoding="utf-8")
    assert "confirm('Cancel this workflow?" in ui and "confirm('Delete this workflow" in ui
    assert "?confirm=true" in ui                                               # the backend refuses a delete without it
    assert "fetch('./agents.json')" in ui and ui.count("fetch(") == 1           # only the bundled catalogue, from the offline cache
    assert "XMLHttpRequest" not in ui
    act = (FE / "actions-ui.js").read_text(encoding="utf-8")
    assert "export const activityLog = () => A.log();" in act                  # read-only; Undo stays in Abhi actions
