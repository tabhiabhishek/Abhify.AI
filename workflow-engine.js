/* 9.7 dev.2 Agent Workspace engine for the Web app on its own (in-browser AI, browser storage). Same behaviour as
   backend/workflow_runner.py and Android's WorkflowEngine, with the shared rules in workflow-core.js:
   - plan by the in-browser AI when it passes checkPlan, otherwise the agent's template (no online steps on the Web);
   - every step through gate() (the AgentGate): a step no agent may do is refused, never offered for approval;
     saving asks first; the Web app has no online steps at all;
   - one workflow at a time, saved after every step; Pause after the current step; Resume, Retry, Cancel;
     a workflow running when the page closed is "paused" when it loads again;
   - time limits count running time only; a helping agent gets only the asking step's text and can't ask for approval;
   - never "completed" when a step failed.
   The host (model, reads, saving) and the store are passed in, so this file has no storage or network of its own. */
import * as wc from './workflow-core.js';

export const PLATFORM = 'web';
export const MAX_WORKFLOWS = 200;
export const INPUT_CHARS = 2400;
const SOURCE_CHARS = 20000, RESULT_CHARS = 20000;

export class Refused extends Error {}

/** A store over a Storage-like object ({getItem, setItem, removeItem}); a damaged value is kept aside, never overwritten. */
export function localStore(storage, key = 'abhify.workflows.v1', now = () => Date.now()) {
  return {
    load() {
      let raw = null;
      try { raw = storage.getItem(key); } catch { return []; }
      if (raw === null || raw === undefined) return [];
      try {
        const o = JSON.parse(raw);
        if (!o || o.schema !== 1 || !Array.isArray(o.workflows) || !o.workflows.every((w) => w && typeof w.id === 'string' && Array.isArray(w.steps))) throw new Error('bad');
        return o.workflows;
      } catch {
        try { storage.setItem(`${key}.damaged-${now()}`, raw); storage.removeItem(key); } catch { /* storage full or blocked: nothing more to do */ }
        return [];
      }
    },
    save(items) { storage.setItem(key, JSON.stringify({ schema: 1, workflows: items.slice(-MAX_WORKFLOWS) })); },
  };
}

const sleep0 = () => new Promise((r) => setTimeout(r, 0));
async function sha16(text) {
  try {
    const d = await globalThis.crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
    return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
  } catch { let h = 0; for (const c of text) h = (h * 31 + c.codePointAt(0)) >>> 0; return h.toString(16); }
}

export function createEngine({ cat, store, host, clock = () => Date.now(), onChange = () => {}, newId = () => Math.random().toString(16).slice(2, 14) }) {
  const items = store.load();
  for (const w of items) {
    if (w.status === 'running') {
      w.status = 'paused'; w.note = 'Paused: the page was closed while this ran. Resume continues from the last finished step.';
      for (const s of w.steps) if (s.status === 'running') s.status = 'pending';
    }
  }
  const running = new Map();          // id -> { promise, cancelled }
  const pauseAsked = new Set();
  let chain = Promise.resolve();      // one workflow at a time
  let runningSince = null;

  const get = (id) => items.find((w) => w.id === id) || null;
  const persist = (w) => { if (w) w.updated_at = clock(); try { store.save(items); } catch { /* shown by the caller's next read */ } onChange(items.slice()); };
  const audit = (w, event, step = null, detail = '') => { w.audit.push({ at: clock(), event, step, detail: String(detail).slice(0, 300) }); if (w.audit.length > 200) w.audit.splice(0, w.audit.length - 200); };
  const query = (s, request) => String((s.args && s.args.query) || request).replace(/\s+/g, ' ').trim().slice(0, 200);
  const approvalText = (s) => {
    if (!wc.needsApproval(cat, s.type)) return null;
    if (s.type === 'save_report') return 'Save the report in this browser (you can delete it later).';
    return `${(cat.step_types[s.type] || {}).label || s.type} (asks you first).`;
  };
  const record = (s, request) => ({ ...s, status: 'pending', result: null, error: null, risk: wc.risk(cat, s.type), approval: null,
    approval_text: approvalText(s), query: s.type === 'web_search' ? query(s, request) : null, started_at: null, finished_at: null, items: null });

  async function create(request, { agent = null, sourceText = '', sourceLabel = '', useAiPlan = true } = {}) {
    const req = String(request || '').replace(/[ \t]+/g, ' ').trim().slice(0, 2000);
    if (req.length < 3) throw new Error('Say what the agent should do.');
    const aid = agent || wc.chooseAgent(cat, req, PLATFORM);
    const a = aid ? wc.agent(cat, aid) : null;
    if (!a) throw new Error('No agent matches this request. Choose one from the list.');
    if (!a.platforms.includes(PLATFORM)) throw new Error(`The ${a.name} agent isn't available in the Web app.`);
    let raw = null, note = null;
    if (useAiPlan) {
      try {
        const p = wc.planPrompt(cat, aid, req, PLATFORM);
        raw = wc.parsePlan(await withLimit(host.model(p.system, p.user), cat.limits.step_timeout_s));
      } catch (e) { note = `The AI couldn't plan this (${String(e.message || e).slice(0, 80)}), so the ${a.name} agent's usual steps are used.`; }
    }
    const plan = wc.planOrTemplate(cat, aid, raw, PLATFORM);
    if (plan.source === 'template' && useAiPlan && note === null) note = `The AI's plan didn't pass the checks (${plan.errors.slice(0, 3).join(', ') || 'no steps'}), so the ${a.name} agent's usual steps are used.`;
    const now = clock();
    const w = { id: newId(), agent: aid, title: req.slice(0, 80), request: req, platform: PLATFORM,
      source: { label: String(sourceLabel || '').slice(0, 120), text: String(sourceText || '').slice(0, SOURCE_CHARS) },
      status: 'planned', plan_source: plan.source, plan_errors: plan.errors, note, steps: plan.steps.map((s) => record(s, req)),
      created_at: now, updated_at: now, started_at: null, finished_at: null, chain: [aid], delegations: 0, seen: [], steps_run: 0,
      active_ms: 0, sent: [], report: null, outcome: null, waiting_for: null, audit: [] };
    audit(w, 'planned', null, `${plan.source} plan, ${w.steps.length} steps`);
    items.push(w); while (items.length > MAX_WORKFLOWS) items.shift();
    persist(w);
    return w;
  }

  class TimeLimit extends Error {}
  function withLimit(promise, seconds) {
    let t;
    return Promise.race([promise, new Promise((_, rej) => { t = setTimeout(() => rej(new TimeLimit('time')), seconds * 1000); })]).finally(() => clearTimeout(t));
  }

  function inputs(steps, s) {
    const done = new Map(steps.filter((x) => x.status === 'done' && x.result).map((x) => [x.id, x]));
    const ids = (s.after && s.after.length) ? s.after : steps.slice(0, steps.indexOf(s)).map((x) => x.id);
    return ids.filter((i) => done.has(i)).map((i) => [done.get(i).title, done.get(i).result]);
  }
  const report = (steps) => { const s = [...steps].reverse().find((x) => x.status === 'done' && x.result && ['draft', 'delegate'].includes(wc.risk(cat, x.type))); return s ? s.result : null; };
  const activeNow = (w) => w.active_ms + (runningSince ? clock() - runningSince : 0);

  /** AgentGate: the only way a step runs. */
  async function gate(w, agentChain, steps, s, request, source) {
    const a = wc.agent(cat, agentChain[agentChain.length - 1]);
    const r = wc.risk(cat, s.type);
    if (r === 'not_available' || !a || !a.steps.includes(s.type)) throw new Refused('No agent may do this.');
    if (wc.needsApproval(cat, s.type) && s.approval !== 'approved') throw new Refused("This step needs your approval, and it wasn't given.");
    if (s.type === 'read_source') { if (!String(source || '').trim()) throw new Refused('No source was given for this workflow.'); return source; }
    if (r === 'online') throw new Refused("The Web app doesn't go online for agents.");
    if (r === 'read') return host.read(s.type, String((s.args && s.args.query) || request).slice(0, 300));
    if (s.type === 'delegate') return delegate(w, agentChain, steps, s);
    if (s.type === 'save_report') {
      const rep = report(steps);
      if (!rep) throw new Refused('There is no finished report to save yet.');
      return host.saveReport(w.title, `${rep}\n\n---\nWritten by the ${wc.agent(cat, w.agent).name} agent in Abhify.AI (Web app). Nothing was sent online.`);
    }
    if (wc.createKind(s.type)) {
      if (!s.items || !s.items.length) throw new Refused('There was no approved list to create.');
      return host.create(wc.createKind(s.type), s.items);
    }
    if (r === 'draft') {
      const p = wc.stepPrompt(cat, request, s, inputs(steps, s), INPUT_CHARS);
      return host.model(p.system, p.user);
    }
    throw new Refused(`"${(cat.step_types[s.type] || {}).label || s.type}" isn't available in the Web app yet.`);
  }

  async function delegate(w, agentChain, steps, s) {
    const target = (s.args && s.args.agent) || '';
    const text = wc.narrow(cat, inputs(steps, s).map((x) => x[1]).join('\n\n') || w.request);
    const key = await sha16(text);
    const why = wc.delegateCheck(cat, agentChain, target, key, w.seen, w.delegations);
    if (why) throw new Refused({ BUDGET: 'The limit of agents asked for help was reached.', DEPTH: "A helping agent can't ask another agent.",
      LOOP: 'That would ask an agent already working on this.', REPEAT: 'That agent was already asked the same thing.', NOT_ALLOWED: 'This agent may not ask that one.' }[why] || why);
    w.delegations += 1; w.seen.push(`${target}|${key}`);
    const child = wc.agent(cat, target);
    audit(w, 'delegated', s.id, `to ${child.name} with ${text.length} characters`);
    const sub = wc.planOrTemplate(cat, target, null, PLATFORM).steps.map((x) => record(x, text));
    for (const c of sub) {
      if (wc.budgetCheck(cat, 0, null, w.steps_run, activeNow(w) / 1000)) throw new Refused('The time or step limit was reached while the other agent worked.');
      if (wc.needsApproval(cat, c.type)) { c.status = 'skipped'; c.error = "A helping agent can't ask for approval."; continue; }
      w.steps_run += 1;
      try { c.result = String(await gate(w, [...agentChain, target], sub, c, text, text)).slice(0, RESULT_CHARS); c.status = 'done'; }
      catch (e) { if (!(e instanceof Refused)) throw e; c.status = 'skipped'; c.error = e.message; }
      audit(w, `delegate:${c.status}`, s.id, `${child.name}: ${c.title}`);
    }
    const last = [...sub].reverse().find((x) => x.status === 'done' && x.result);
    if (!last) throw new Refused(`The ${child.name} agent couldn't produce anything for this.`);
    return `From the ${child.name} agent:\n${last.result}`;
  }

  function finish(w) {
    const oc = wc.outcome(w.steps);
    w.outcome = oc; w.status = oc === 'completed' ? 'completed' : oc === 'cancelled' ? 'cancelled' : 'failed';
    w.report = report(w.steps); w.finished_at = clock(); w.waiting_for = null;
    const c = wc.counts(w.steps);
    audit(w, w.status, null, `${c.done} done, ${c.skipped} skipped, ${c.failed} failed of ${c.total}`);
  }

  async function execute(w, ctl) {
    const lim = cat.limits;
    w.status = 'running'; w.note = null; if (!w.started_at) w.started_at = clock();
    persist(w);
    for (;;) {
      if (ctl.cancelled) return;
      if (pauseAsked.delete(w.id)) { w.status = 'paused'; audit(w, 'paused'); persist(w); return; }
      const sid = wc.resumePoint(w.steps);
      if (sid === null) break;
      const s = w.steps.find((x) => x.id === sid);
      const why = wc.budgetCheck(cat, 0, null, w.steps_run, w.active_ms / 1000);
      if (why) { s.status = 'failed'; s.error = why === 'WORKFLOW_TIME' ? 'The workflow ran out of time (30 minutes).' : 'Too many steps were run (including retries).'; break; }
      if (s.status === 'failed' || s.status === 'cancelled') { s.status = 'pending'; s.error = null; }
      const owner = wc.agent(cat, w.chain[w.chain.length - 1]);
      if (wc.risk(cat, s.type) === 'not_available' || !owner || !owner.steps.includes(s.type)) {
        s.status = 'skipped'; s.error = 'No agent may do this.'; audit(w, 'refused', sid, s.type); persist(w); continue;      // never offered for approval
      }
      if (wc.needsApproval(cat, s.type) && s.approval === null && wc.createKind(s.type) && !s.items) {   // 9.7 dev.4: exact list first
        const r = await prepare(w, s, ctl);
        if (ctl.cancelled) return;
        if (r === 'failed') break;
        if (r === 'skipped') { persist(w); continue; }
      }
      if (wc.needsApproval(cat, s.type) && s.approval === null) { w.status = 'waiting_approval'; w.waiting_for = sid; audit(w, 'waiting_approval', sid, s.approval_text || ''); persist(w); return; }
      if (s.approval === 'declined') { s.status = 'skipped'; s.error = 'You said no, so this step was skipped.'; persist(w); continue; }
      s.status = 'running'; s.started_at = clock(); s.error = null; w.steps_run += 1; runningSince = s.started_at;
      persist(w);
      let stop = false;
      try {
        const out = await withLimit(gate(w, w.chain, w.steps, s, w.request, w.source.text), lim.step_timeout_s);
        if (ctl.cancelled) return;
        s.result = String(out).slice(0, RESULT_CHARS); s.status = 'done'; audit(w, 'done', sid);
      } catch (e) {
        if (ctl.cancelled) return;
        if (e instanceof Refused) { s.status = 'skipped'; s.error = e.message.slice(0, 400); audit(w, 'skipped', sid, e.message); }
        else if (e instanceof TimeLimit) { s.status = 'failed'; s.error = `This step took longer than ${Math.floor(lim.step_timeout_s / 60)} minutes.`; audit(w, 'failed', sid, 'time limit'); stop = true; try { host.abort?.(); } catch { /* best effort */ } }
        else { s.status = 'failed'; s.error = String(e.message || e).slice(0, 400); audit(w, 'failed', sid, e.name || 'Error'); stop = true; }
      } finally {
        if (!ctl.cancelled) { s.finished_at = clock(); w.active_ms += s.finished_at - s.started_at; runningSince = null; }
      }
      persist(w);
      if (stop) break;
    }
    finish(w); persist(w);
  }

  const todayIso = () => { const d = new Date(clock()); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
  /** Drafts a creating step's items (one model call, running time); null: the exact list is ready to approve. */
  async function prepare(w, s, ctl) {
    if (!wc.createAvailable(s.type, PLATFORM)) {
      s.status = 'skipped'; s.error = `"${(cat.step_types[s.type] || {}).label || s.type}" isn't available in the Web app (it is in the phone app).`; audit(w, 'skipped', s.id, 'not on this platform'); return 'skipped';
    }
    s.status = 'running'; s.started_at = clock(); s.error = null; w.steps_run += 1; runningSince = s.started_at; persist(w);
    let r;
    try {
      const p = wc.preparePrompt(cat, w.request, s, inputs(w.steps, s), INPUT_CHARS, todayIso());
      r = wc.parseItems(s.type, await withLimit(host.model(p.system, p.user), cat.limits.step_timeout_s), todayIso());
    } catch (e) {
      if (ctl.cancelled) return 'failed';
      s.status = 'failed'; s.error = e instanceof TimeLimit ? `This step took longer than ${Math.floor(cat.limits.step_timeout_s / 60)} minutes.` : String(e.message || e).slice(0, 400);
      return 'failed';
    } finally {
      if (!ctl.cancelled) { s.finished_at = clock(); w.active_ms += s.finished_at - s.started_at; runningSince = null; }
    }
    if (!r.items.length) {
      s.status = 'skipped';
      s.error = r.unreadable ? "The agent's answer couldn't be read as a list, so nothing was created."
        : `The agent found nothing it could create from this${r.dropped ? ` (${r.dropped} unusable items left out).` : '.'}`;
      audit(w, 'skipped', s.id, 'nothing to create'); return 'skipped';
    }
    s.items = r.items; s.status = 'pending';
    s.approval_text = wc.itemsText(s.type, r.items) + (r.dropped ? `\n(${r.dropped} unusable items were left out.)` : '');
    audit(w, 'prepared', s.id, `${r.items.length} items`);
    return null;
  }

  function launch(w) {
    if (running.has(w.id)) throw new Error('This workflow is already running.');
    const ctl = { cancelled: false };
    const promise = chain.then(() => execute(w, ctl)).catch(() => {}).finally(() => { running.delete(w.id); pauseAsked.delete(w.id); runningSince = null; });
    chain = promise;
    running.set(w.id, { promise, ctl });
    return w;
  }

  async function start(id) {
    const w = get(id); if (!w) throw new Error('Workflow not found.');
    if (w.status === 'waiting_approval') throw new Error('Answer the approval question first.');
    if (!wc.canMove(w.status, 'running')) throw new Error(`A ${w.status.replace('_', ' ')} workflow can't be started.`);
    audit(w, { paused: 'resumed', failed: 'retried' }[w.status] || 'started'); persist(w);
    return launch(w);
  }
  async function approve(id, stepId, approved) {
    const w = get(id); if (!w) throw new Error('Workflow not found.');
    if (w.status !== 'waiting_approval' || w.waiting_for !== stepId) throw new Error('Nothing is waiting for your approval here.');
    const s = w.steps.find((x) => x.id === stepId);
    s.approval = approved ? 'approved' : 'declined'; w.waiting_for = null;
    audit(w, approved ? 'approved' : 'declined', stepId, s.approval_text || ''); persist(w);
    return launch(w);
  }
  function pause(id) { if (!running.has(id)) throw new Error('Only a running workflow can be paused.'); pauseAsked.add(id); }
  async function cancel(id) {
    const r = running.get(id);
    const w = get(id); if (!w) throw new Error('Workflow not found.');
    if (r) { r.ctl.cancelled = true; try { host.abort?.(); } catch { /* best effort */ } }
    if (w.status !== 'cancelled' && w.status !== 'completed') {
      if (!wc.canMove(w.status, 'cancelled')) throw new Error(`A ${w.status} workflow can't be cancelled.`);
      for (const s of w.steps) if (s.status === 'running') { s.status = 'cancelled'; s.error = 'Cancelled.'; }
      w.status = 'cancelled'; w.outcome = 'cancelled'; w.waiting_for = null; w.finished_at = clock(); runningSince = null;
      audit(w, 'cancelled'); persist(w);
    }
    if (r) { running.delete(id); await sleep0(); }
    return w;
  }
  async function retry(id, stepId) {
    const w = get(id); if (!w) throw new Error('Workflow not found.');
    if (!['failed', 'completed', 'paused'].includes(w.status)) throw new Error('Only a finished, failed or paused workflow can be retried.');
    const i = w.steps.findIndex((s) => s.id === stepId);
    if (i < 0) throw new Error('No such step.');
    for (const s of w.steps.slice(i)) {
      Object.assign(s, { status: 'pending', result: null, error: null, started_at: null, finished_at: null, approval: null });
      if (wc.createKind(s.type)) { s.items = null; s.approval_text = approvalText(s); }     // drafted again, and the new list asked again
    }
    if (w.status === 'completed') w.status = 'failed';
    Object.assign(w, { report: null, outcome: null, finished_at: null, steps_run: 0, active_ms: 0, started_at: null });
    audit(w, 'retry', stepId);
    return start(id);
  }
  function remove(id) {
    if (running.has(id)) throw new Error('Cancel the workflow before deleting it.');
    const i = items.findIndex((w) => w.id === id);
    if (i < 0) return false;
    items.splice(i, 1); persist(); return true;
  }
  const settled = (id) => (running.get(id) || {}).promise || Promise.resolve();

  return { all: () => items.slice(), get, create, start, approve, pause, cancel, retry, remove, settled,
    isRunning: (id) => running.has(id), get full() { return items.length >= MAX_WORKFLOWS; } };
}
