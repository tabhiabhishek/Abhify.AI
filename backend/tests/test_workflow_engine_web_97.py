"""9.7 dev.2: the Web app's own Agent Workspace engine (frontend/workflow-engine.js), run in Node with a scripted
in-browser model, an in-memory Storage and fake reads: same behaviour as Windows and Android."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def _node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    return node


SCRIPT = r"""
const eng = await import(ENGINE);
const wc = await import(CORE);
const fs = require('fs');
const CAT = JSON.parse(fs.readFileSync(CATFILE, 'utf8'));
const failed = []; let passed = 0;
const ok = (cond, what) => { if (cond) passed++; else failed.push(what); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function memStorage() { const m = new Map(); return { m, getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k) }; }
function fakeHost() {
  const h = { plan: null, delay: 5, failOn: null, prompts: [], saved: [], aborted: 0, items: null, created: [] };
  h.model = async (system, user) => {
    h.prompts.push([system, user]); await sleep(h.delay);
    if (system === wc.PLAN_SYSTEM) return h.plan === null ? 'Sorry, no plan.' : JSON.stringify({ steps: h.plan });
    if (system === wc.PREPARE_SYSTEM) return h.items === null ? 'I cannot list anything.' : JSON.stringify({ items: h.items });
    const step = user.split('\n').find((l) => l.startsWith('THIS STEP: ')).slice(11);
    if (h.failOn && step.startsWith(h.failOn)) throw new Error('model crashed');
    return `result for: ${step}`;
  };
  h.read = async () => { throw new eng.Refused('not in the browser yet'); };
  h.saveReport = async (title, body) => { h.saved.push([title, body]); return 'Saved in this browser.'; };
  h.abort = () => { h.aborted += 1; };
  h.create = async (kind, items) => { h.created.push([kind, items]); return `Done: ${items.length}`; };
  return h;
}
let n = 0;
const make = (cat = CAT) => { const st = memStorage(); const host = fakeHost(); const e = eng.createEngine({ cat, store: eng.localStore(st), host, newId: () => `w${++n}` }); return { e, host, st }; };
const until = async (e, id, states = ['completed', 'failed', 'cancelled', 'waiting_approval', 'paused']) => {
  for (let i = 0; i < 400; i++) { const w = e.get(id); if (states.includes(w.status) && !e.isRunning(id)) return w; await sleep(10); }
  throw new Error(`still ${e.get(id).status}`);
};

// plan: AI when valid, template otherwise; nothing runs before Start
{ const { e, host } = make();
  host.plan = [{ id: 'r', type: 'read_source', title: 'Read the code' }, { id: 'x', type: 'explain_code', after: ['r'] }];
  const w = await e.create('explain this python function', { sourceText: 'def f(x): return x' });
  ok(w.agent === 'coding' && w.plan_source === 'ai' && w.status === 'planned' && w.note === null && host.prompts.length === 1, 'ai plan');
  host.plan = [{ id: 'x', type: 'run_code' }];
  const t = await e.create('review this python function', { sourceText: 'x' });
  ok(t.plan_source === 'template' && t.note.includes('NEVER:run_code') && t.steps.map((s) => s.type).join() === 'read_source,review_code,write_code', 'template');
  const r = await e.create('Research local LLMs for my laptop', { useAiPlan: false });
  ok(r.agent === 'research' && !r.steps.some((s) => s.type === 'web_search'), 'no online steps on the Web');
  let err = null; try { await e.create('summarise my contract pdf', { agent: 'documents' }); } catch (x) { err = x.message; }
  ok(err && err.includes("isn't available in the Web app"), 'documents not on the Web');
  err = null; try { await e.create('tell me a joke'); } catch (x) { err = x.message; }
  ok(err && err.includes('No agent matches'), 'no agent');
}
// a run to an honest report, saved after every step
{ const { e, host, st } = make();
  const w = await e.create('review this python function', { sourceText: 'def add(a, b): return a - b', useAiPlan: false });
  await e.start(w.id); const r = await until(e, w.id);
  ok(r.status === 'completed' && r.report === 'result for: Write the improved version', 'completed');
  const review = host.prompts.find(([, u]) => u.includes('THIS STEP: Review it'));
  ok(review[0] === wc.STEP_SYSTEM && review[1].includes('<<<Read the code\ndef add(a, b): return a - b\n>>>'), 'fenced inputs');
  const saved = JSON.parse(st.getItem('abhify.workflows.v1'));
  ok(saved.schema === 1 && saved.workflows[0].status === 'completed', 'stored');
}
// failure is never "completed"; retry continues
{ const { e, host } = make();
  host.failOn = 'Review it';
  const w = await e.create('review this python function', { sourceText: 'x = 1', useAiPlan: false });
  await e.start(w.id); let r = await until(e, w.id);
  ok(r.status === 'failed' && r.outcome === 'failed' && r.steps[1].error === 'model crashed' && r.report === null, 'failed');
  host.failOn = null; await e.start(w.id); r = await until(e, w.id);
  ok(r.status === 'completed', 'resumed after failure');
  await e.retry(w.id, 'v'); r = await until(e, w.id);
  ok(r.status === 'completed' && host.prompts.filter(([, u]) => u.includes('THIS STEP: Review it')).length === 3, 'retry');
}
// saving asks first; a step no agent may do is refused, never offered for approval
{ const { e, host } = make();
  host.plan = [{ id: 'r', type: 'read_source' }, { id: 'w', type: 'write_code', after: ['r'] }, { id: 'k', type: 'save_report', after: ['w'] }];
  const w = await e.create('write a python script to rename files', { sourceText: 'rename' });
  await e.start(w.id); let r = await until(e, w.id);
  ok(r.status === 'waiting_approval' && r.waiting_for === 'k' && host.saved.length === 0, 'waits to save');
  let err = null; try { await e.approve(w.id, 'r', true); } catch (x) { err = x.message; }
  ok(err === 'Nothing is waiting for your approval here.', 'wrong step');
  await e.approve(w.id, 'k', true); r = await until(e, w.id);
  ok(r.status === 'completed' && host.saved.length === 1 && host.saved[0][1].includes('Nothing was sent online.'), 'saved after yes');
  const t = await e.create('review this python function', { sourceText: 'x', useAiPlan: false });
  t.steps[1].type = 'run_code'; t.steps[2].type = 'web_search'; t.steps[2].approval = 'approved';
  await e.start(t.id); r = await until(e, t.id);
  ok(r.steps[1].error === 'No agent may do this.' && r.steps[2].status === 'skipped' && !r.audit.some((a) => a.event === 'waiting_approval'), 'refused');
}
// pause, resume, cancel
{ const { e, host } = make();
  host.delay = 300;
  const w = await e.create('review this python function', { sourceText: 'x', useAiPlan: false });
  await e.start(w.id); await sleep(100); e.pause(w.id);
  let r = await until(e, w.id, ['paused']);
  ok(r.steps.some((s) => s.status === 'pending'), 'paused');
  host.delay = 5; await e.start(w.id); r = await until(e, w.id); ok(r.status === 'completed', 'resumed');
  host.delay = 2000;
  const c = await e.create('review this python function', { sourceText: 'x', useAiPlan: false });
  await e.start(c.id); await sleep(100);
  r = await e.cancel(c.id);
  ok(r.status === 'cancelled' && r.steps.some((s) => s.status === 'cancelled') && host.aborted >= 1, 'cancelled');
  let err = null; try { await e.start(c.id); } catch (x) { err = x.message; } ok(err !== null, 'cancelled is final');
  ok(e.remove(c.id) === true && e.get(c.id) === null, 'removed');
}
// time limits: a slow step fails; waiting time doesn't count
{ const cat = JSON.parse(JSON.stringify(CAT)); cat.limits.step_timeout_s = 0.2;
  const { e, host } = make(cat);
  host.delay = 600;
  const w = await e.create('review this python function', { sourceText: 'x', useAiPlan: false });
  await e.start(w.id); const r = await until(e, w.id);
  ok(r.status === 'failed' && r.steps[1].error.includes('took longer than'), 'step time');
  host.delay = 5;
  const o = await e.create('review this python function', { sourceText: 'x', useAiPlan: false });
  e.get(o.id).active_ms = 1801000;
  await e.start(o.id);
  ok((await until(e, o.id)).steps[0].error === 'The workflow ran out of time (30 minutes).', 'workflow time');
}
// delegation: Career asks Learning once, with only its own text; the budget holds
{ const { e, host } = make();
  host.plan = [{ id: 'j', type: 'read_source' }, { id: 'g', type: 'skill_gap', after: ['j'] }, { id: 'd', type: 'delegate', title: 'Ask Learning', after: ['g'], args: { agent: 'learning' } }];
  const w = await e.create('compare this job description with my skills', { sourceText: 'Wanted: RAG, MCP' });
  await e.start(w.id); const r = await until(e, w.id);
  const d = r.steps.find((s) => s.id === 'd');
  ok(r.status === 'completed' && d.result.startsWith('From the Learning agent:\nresult for: ') && r.delegations === 1 && r.seen.length === 1, 'delegated');
  const child = host.prompts.filter(([, u]) => u.startsWith('TASK: result for: Find skill gaps'));
  ok(child.length > 0 && child.every(([, u]) => !u.split('INPUTS')[0].includes('Wanted: RAG')), 'narrowed');
  const again = await e.create('compare this job description with my skills', { sourceText: 'x' });
  e.get(again.id).delegations = 3;
  await e.start(again.id);
  ok((await until(e, again.id)).steps.find((s) => s.type === 'delegate').error === 'The limit of agents asked for help was reached.', 'budget');
}
// the page closed while running: paused on load; a damaged value is kept aside
{ const st = memStorage();
  st.setItem('abhify.workflows.v1', JSON.stringify({ schema: 1, workflows: [{ id: 'x1', agent: 'coding', status: 'running', note: null, steps: [
    { id: 'r', type: 'read_source', status: 'done', result: 'x' }, { id: 'v', type: 'review_code', status: 'running' }], audit: [] }] }));
  const e = eng.createEngine({ cat: CAT, store: eng.localStore(st), host: fakeHost() });
  const w = e.get('x1');
  ok(w.status === 'paused' && w.note.includes('the page was closed') && w.steps[1].status === 'pending', 'paused on load');
  st.setItem('abhify.workflows.v1', '{broken');
  const e2 = eng.createEngine({ cat: CAT, store: eng.localStore(st, 'abhify.workflows.v1', () => 7), host: fakeHost() });
  ok(e2.all().length === 0 && st.getItem('abhify.workflows.v1') === null && st.getItem('abhify.workflows.v1.damaged-7') === '{broken', 'damaged kept');
}
// 9.7 dev.4: creating things: the exact list first, only that is created; to-dos are phone-only; retry drafts again
{ const { e, host } = make();
  host.plan = [{ id: 'p', type: 'plan_day' }, { id: 'g', type: 'create_goal', after: ['p'] }, { id: 't', type: 'create_task' }];
  host.items = [{ title: 'Learn RAG', target_date: '2099-01-31' }, { title: 'Old', target_date: '2000-01-01' }];
  const w = await e.create('set goals for my week', { agent: 'productivity' });
  await e.start(w.id); let r = await until(e, w.id);
  const g = r.steps[1];
  ok(r.status === 'waiting_approval' && r.waiting_for === 'g' && host.created.length === 0, 'waits with the list');
  ok(g.approval_text === 'Create 1 goal:\n- "Learn RAG" (target 2099-01-31)\nNothing else is created.\n(1 unusable items were left out.)', 'exact list');
  await e.approve(w.id, 'g', true); r = await until(e, w.id);
  ok(host.created.length === 1 && host.created[0][0] === 'goal' && host.created[0][1].length === 1 && r.steps[1].result === 'Done: 1', 'only the approved items');
  ok(r.steps[2].status === 'skipped' && r.steps[2].error.includes('phone app') && !r.steps[2].items, 'to-dos are phone-only');
  host.items = [{ title: 'Learn MCP' }];
  await e.retry(w.id, 'g'); r = await until(e, w.id);
  ok(r.status === 'waiting_approval' && r.steps[1].approval_text.includes('"Learn MCP"') && !r.steps[1].approval_text.includes('RAG'), 'retry drafts again');
  await e.approve(w.id, 'g', false); r = await until(e, w.id);
  ok(host.created.length === 1 && r.steps[1].status === 'skipped', 'no creates nothing');
  host.items = null;
  const n = await e.create('set goals', { agent: 'productivity', useAiPlan: false });
  n.steps.splice(0, n.steps.length, { ...n.steps.find((s) => s.type === 'create_goal') || { id: 'g', type: 'create_goal', title: 'Create a goal', after: [] }, status: 'pending', approval: null, items: null, risk: 'reversible' });
  await e.start(n.id); r = await until(e, n.id);
  ok(r.steps[0].status === 'skipped' && r.steps[0].error.includes("couldn't be read") && !r.audit.some((a) => a.event === 'waiting_approval'), 'nothing drafted, never asked');
}
console.log(JSON.stringify({ passed, failed }));
"""


def test_web_engine_behaves_like_the_other_platforms():
    node = _node()
    script = (SCRIPT.replace("ENGINE", json.dumps((ROOT / "frontend" / "workflow-engine.js").resolve().as_uri()))
              .replace("CORE", json.dumps((ROOT / "frontend" / "workflow-core.js").resolve().as_uri()))
              .replace("CATFILE", json.dumps(str(ROOT / "frontend" / "agents.json"))))
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == 34


def test_web_engine_has_no_network_or_storage_of_its_own_and_is_cached_offline():
    js = (ROOT / "frontend" / "workflow-engine.js").read_text(encoding="utf-8")
    assert "fetch(" not in js and "XMLHttpRequest" not in js and "localStorage" not in js and "indexedDB" not in js
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'./workflow-engine.js'" in sw
