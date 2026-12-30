/* 9.7 dev.3 Agent Workspace screen: Agents, Active, Approvals, History and Reports.
   - Agents: the directory (what each agent does, what it never does, whether this device's model is big enough), and a
     "New workflow" form. A plan is made first; nothing runs until you press Start.
   - Active: running, paused and planned workflows with their steps; Start, Pause, Resume, Cancel, Retry.
   - Approvals: every workflow waiting for your yes, with the exact action (and, for a web search, the exact words).
   - History: finished workflows, plus AI tasks (Windows) and Abhi actions, read from their own stores and shown together.
   - Reports: finished reports, each with what was sent online (if anything) and its audit trail.
   Windows: the local backend (/agents, /workflows/*; backend/workflow_runner.py). Web app: workflow-engine.js in this
   browser with the on-device model and this browser's storage; agents never go online there.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, stateHtml, skeleton, md, PLATFORM, state,
   checkDevice, setupDevice, onDevice, store). Loaded on first use. Nothing here deletes anything without asking. */
import * as wc from './workflow-core.js';
import * as eng from './workflow-engine.js';

export const TABS = ['agents', 'active', 'approvals', 'history', 'reports'];
const REPORTS_KEY = 'abhify.agentreports.v1';
const MAX_SAVED_REPORTS = 50;
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));
const enc = encodeURIComponent;

/* ---------- pure helpers (tested in Node) ---------- */

/** Billions of parameters from a model name ("llama3.2:3b", "Qwen2.5-1.5B-Instruct-q4f16_1-MLC"); null when not shown. */
export function paramsFromName(name) {
  const m = /(?<![\d.])(\d+(?:\.\d+)?)\s*b\b/.exec(String(name || '').toLowerCase());
  return m ? Number(m[1]) : null;
}

/** The directory as the backend's GET /agents returns it, for this platform. */
export function directory(cat, platform, modelName) {
  const size = paramsFromName(modelName);
  return {
    model: modelName || null, risks: cat.risks, never: cat.never, limits: cat.limits,
    agents: cat.agents.filter((a) => a.platforms.includes(platform)).map((a) => ({
      id: a.id, name: a.name, glyph: a.glyph, purpose: a.purpose, does: a.does, never_does: a.never_does,
      online: platform === 'web' ? 'never' : a.online, min_model_b: a.min_model_b, delegates: a.delegates,
      steps: a.steps.map((t) => ({ type: t, label: cat.step_types[t].label, risk: wc.risk(cat, t) })),
      model_ok: wc.modelOk(cat, a.id, size),
    })),
    elsewhere: cat.agents.filter((a) => !a.platforms.includes(platform)).map((a) => ({ id: a.id, name: a.name, glyph: a.glyph })),
  };
}

export const NEVER_WORDS = { delete_data: 'Delete your data', change_settings: 'Change your settings', change_privacy: 'Change your privacy choices',
  send_message: 'Send messages or e-mail', upload_personal: 'Upload your personal data', spend_money: 'Spend money', run_code: 'Run code' };
export const ACTIVE = ['planned', 'running', 'paused', 'waiting_approval', 'failed'];
export const isActive = (w) => ACTIVE.includes(w.status);
export const waiting = (list) => list.filter((w) => w.status === 'waiting_approval' && w.waiting_for);
export const withReport = (list) => list.filter((w) => w.report && w.status === 'completed');

/** One list, newest first: workflows that have finished, AI tasks and Abhi actions. Each row says where it came from. */
export function historyRows(workflows = [], tasks = [], actions = []) {
  const rows = [];
  for (const w of workflows) {
    if (isActive(w) && w.status !== 'failed') continue;
    rows.push({ kind: 'workflow', id: w.id, title: w.title, status: w.outcome || w.status, at: w.finished_at || w.updated_at || w.created_at || 0 });
  }
  for (const t of tasks) rows.push({ kind: 'task', id: t.id, title: t.title, status: t.status, at: t.completed_at || t.created_at || 0 });
  for (const a of actions) rows.push({ kind: 'action', id: a.id, title: a.label || a.action, status: a.status, at: a.at || 0 });
  return rows.sort((a, b) => b.at - a.at);
}

const STATUS_WORDS = { planned: 'Planned, not started', running: 'Running', paused: 'Paused', waiting_approval: 'Waiting for your answer',
  completed: 'Completed', failed: 'Stopped: a step failed', cancelled: 'Cancelled', partial: 'Finished, with skipped steps', draft: 'Draft' };
export const statusWords = (s) => STATUS_WORDS[s] || String(s || '').replace(/_/g, ' ');
const STEP_ICON = { pending: '○', running: '◔', done: '✓', failed: '✕', skipped: '–', cancelled: '✕' };

/** Which buttons a workflow offers, from its state alone. */
export function buttons(w, running) {
  const b = [];
  if (running) b.push('pause', 'cancel');
  else if (w.status === 'planned') b.push('start', 'cancel');
  else if (w.status === 'paused') b.push('resume', 'cancel');
  else if (w.status === 'failed') b.push('resume', 'cancel');
  else if (w.status === 'waiting_approval') b.push('cancel');
  if (!running) b.push('delete');
  return b;
}

/* ---------- the Web app's engine ---------- */
let CAT = null, ENGINE = null;
async function catalog() { if (!CAT) { const r = await fetch('./agents.json'); if (!r.ok) throw new Error("Couldn't read the agent list."); CAT = await r.json(); } return CAT; }
function browserStorage() {
  return {
    getItem: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
    setItem: (k, v) => localStorage.setItem(k, v),
    removeItem: (k) => { try { localStorage.removeItem(k); } catch { /* blocked */ } },
  };
}
/** 9.7 dev.4: what a reading step may read in this browser, each behind the same permission as elsewhere in the Web app:
 *  memories, and Home's goals/agenda/study and My skills (as chat's personal context): "Your saved memories";
 *  chats, lessons and stories: "Search my chats, memories and Study". Documents are on the computer and phone apps only. */
export const WEB_READ_OFF = {
  memories: 'Reading your memories is off. Turn on "Your saved memories" in Settings → Privacy Center to let agents use them (they stay in this browser).',
  search: 'Searching your chats and Study is off. Turn on "Search my chats, memories and Study" in Settings → Privacy Center.',
};
/** 9.7 dev.5: the Web app has no embedding model (adding one would be a large download), so it says it matched words. */
export const BY_WORDS = '(Found by matching words: the Web app has no search by meaning.)\n';
export async function webRead(type, query, deps = null) {
  const d = deps || {
    allows: async (cell) => { try { return (await consentMod()).allows(cell); } catch { return false; } },
    memories: async () => (await (await onDevice()).local.memories()) || [],
    messages: async () => (await (await onDevice()).local.allMessages()) || [],
    sections: async () => (await (await import('./hub-ui.js')).webBriefing()).sections || [],
    skills: async () => (await import('./career-ui.js'))._local.skills(),
    study: () => { try { return JSON.parse(localStorage.getItem('abhify.study.v1') || '{}'); } catch { return {}; } },
  };
  if (type === 'find_docs') throw new eng.Refused('Documents are on the computer and phone apps only; paste the text into the workflow instead.');
  if (type === 'search_notes') {
    if (!(await d.allows('search.semantic.local'))) throw new eng.Refused(WEB_READ_OFF.search);
    const sd = d.study(), items = (await d.messages()).map((m) => ({ title: m.role === 'user' ? 'You said' : 'Abhi said', text: m.content }));
    for (const e of Object.values(sd.lessons || {})) items.push({ title: e.title || 'Lesson', text: e.markdown || '' });
    for (const s of sd.stories || []) items.push({ title: s.title || 'Story', text: `${s.situation || ''} ${s.task || ''} ${s.action || ''} ${s.result || ''}` });
    return BY_WORDS + wc.foundText(wc.rankItems(query, items));
  }
  if (!(await d.allows('assistant.memories.local'))) throw new eng.Refused(WEB_READ_OFF.memories);
  if (type === 'search_memory') {
    const now = Date.now();
    return BY_WORDS + wc.foundText(wc.rankItems(query, (await d.memories()).filter((m) => !(m.expires_at && m.expires_at < now)).map((m) => ({ title: `Memory (${m.category || 'general'})`, text: m.content }))));
  }
  if (type === 'read_career') return wc.careerText(await d.skills());
  if (wc.READ_SECTIONS[type]) return wc.recordsText(await d.sections(), type);
  throw new eng.Refused(`"${type}" isn't available in the Web app yet.`);
}

/** 9.7 dev.4: creates exactly the items you approved: goals and events through Abhi actions (activity list, Undo),
 *  notes beside the saved reports in this browser. */
export async function webCreate(kind, items, deps = null) {
  const d = deps || { act: async (a, p) => (await import('./actions-ui.js'))._local.runForAgent(a, p), note: (t, b) => host.saveReport(t, b) };
  const done = [], failed = [];
  for (const it of items) {
    try {
      if (kind === 'goal') await d.act('goal.create', { title: it.title, target_date: it.target_date || null });
      else if (kind === 'event') {
        const [h, m] = it.start ? it.start.split(':').map(Number) : [null, null];
        await d.act('calendar.add', { title: it.title, date: it.date, start_min: h === null ? null : h * 60 + m, minutes: it.minutes || 0 });
      } else if (kind === 'note') await d.note(it.title, `${it.text}\n\n---\nSaved by an Abhify.AI agent after you approved it.`);
      else throw new Error("Not available in the Web app.");
      done.push(wc.itemLine(kind, it));
    } catch (e) { failed.push(`${wc.itemLine(kind, it)}: ${String(e.message || e).slice(0, 120)}`); }
  }
  if (!done.length) throw new Error(`Nothing was created: ${failed.join('; ')}`);
  const where = kind === 'note' ? 'saved in this browser (Agents → Reports)' : 'in Abhi actions → What Abhi did, each with Undo';
  return `Done (${where}):\n${done.map((x) => `- ${x}`).join('\n')}${failed.length ? `\nNot created:\n${failed.map((x) => `- ${x}`).join('\n')}` : ''}`;
}

export function savedReports() { const r = store.json(REPORTS_KEY, null); return Array.isArray(r) ? r : []; }
const host = {
  async model(system, user) {
    const d = state.device;
    if (!d.support) await checkDevice();
    if (!d.support?.ok) throw new Error(d.support?.reason || "This device can't run the AI itself.");
    if (!d.ready && !(await setupDevice())) throw new Error(d.error || "The on-device AI isn't set up yet.");
    const text = String(await (await onDevice()).chat([{ role: 'system', content: system }, { role: 'user', content: user }], { maxTokens: 700 }) || '').trim();
    if (!text) throw new Error('The on-device model returned nothing.');
    return text;
  },
  read: (type, query) => webRead(type, query),
  create: (kind, items) => webCreate(kind, items),
  async saveReport(title, body) {
    const list = savedReports();
    list.push({ id: `r${Date.now().toString(36)}`, title: String(title).slice(0, 120), body: String(body).slice(0, 30000), at: Date.now() });
    store.setJson(REPORTS_KEY, list.slice(-MAX_SAVED_REPORTS));
    return 'Saved in this browser (Agents → Reports).';
  },
};
async function engine() {
  if (!ENGINE) ENGINE = eng.createEngine({ cat: await catalog(), store: eng.localStore(browserStorage()), host, onChange: () => scheduleRender() });
  return ENGINE;
}

/* ---------- one interface over both platforms ---------- */
const W = {
  async agents() {
    if (!web()) return api('/agents');
    return directory(await catalog(), 'web', state.device?.support?.modelId || null);
  },
  async list() {
    if (!web()) return api('/workflows');
    const e = await engine(), all = e.all();
    return { workflows: all.slice().reverse().map((w) => ({ ...w, running: e.isRunning(w.id) })), limit: eng.MAX_WORKFLOWS, full: e.full };
  },
  async create(f) {
    if (!web()) return api('/workflows', { method: 'POST', body: { request: f.request, agent: f.agent || null, source_text: f.sourceText, source_label: f.sourceLabel, use_ai_plan: f.useAiPlan }, timeout: 330000 });
    return (await engine()).create(f.request, { agent: f.agent || null, sourceText: f.sourceText, sourceLabel: f.sourceLabel, useAiPlan: f.useAiPlan });
  },
  async act(id, what, arg) {
    if (!web()) {
      if (what === 'delete') return api(`/workflows/${enc(id)}?confirm=true`, { method: 'DELETE' });
      if (what === 'approve') return api(`/workflows/${enc(id)}/approve/${enc(arg.step)}`, { method: 'POST', body: { approved: arg.yes } });
      if (what === 'retry') return api(`/workflows/${enc(id)}/retry/${enc(arg)}`, { method: 'POST' });
      return api(`/workflows/${enc(id)}/${what}`, { method: 'POST' });
    }
    const e = await engine();
    if (what === 'start' || what === 'resume') return e.start(id);
    if (what === 'pause') return e.pause(id);
    if (what === 'cancel') return e.cancel(id);
    if (what === 'retry') return e.retry(id, arg);
    if (what === 'approve') return e.approve(id, arg.step, arg.yes);
    if (what === 'delete') return e.remove(id);
    throw new Error('Unknown action.');
  },
  async tasks() { if (web()) return []; try { return (await api('/tasks')).tasks || []; } catch { return []; } },
  async actions() { try { return (await (await import('./actions-ui.js')).activityLog()).log || []; } catch { return []; } },
};

/* ---------- 10.0 dev.2: Running now on the Web app (this browser's active agent workflows) ---------- */
export async function runningNow() {
  const { workflows } = await W.list();
  return workflows.filter((w) => ['running', 'paused', 'waiting_approval'].includes(w.status)).map((w) => {
    const steps = w.steps || [], done = steps.filter((s) => s.status === 'done' || s.status === 'skipped').length;
    return { kind: 'workflow', id: w.id, title: w.title || String(w.request || '').slice(0, 80) || 'Agent workflow', status: w.status,
      progress: steps.length ? Math.round((100 * done) / steps.length) : null, started: w.started_at || null, cancel: { web: true }, open: 'agents' };
  });
}
export async function cancelWorkflow(id) { return W.act(id, 'cancel'); }

/* ---------- the screen ---------- */
let TAB = 'agents', OPEN = null, DATA = { workflows: [], full: false, limit: 200 }, DIR = null, POLL = null, pending = false;

function stepsHtml(w) {
  return `<ol class="wf-steps">${w.steps.map((s) => `<li class="wf-step wf-${esc(s.status)}"><span aria-hidden="true">${STEP_ICON[s.status] || '○'}</span>
    <div class="text"><b>${esc(s.title || s.type)}</b> <span class="muted small">${esc(s.status)}${s.risk && s.risk !== 'draft' ? ` · ${esc(s.risk.replace('_', ' '))}` : ''}</span>
    ${s.error ? `<div class="muted small" role="note">${esc(s.error)}</div>` : ''}
    ${s.result ? `<details><summary class="small">Result</summary><div class="md small">${md(String(s.result).slice(0, 6000))}</div></details>` : ''}
    ${(s.status === 'failed' || s.status === 'skipped') && ['failed', 'paused', 'completed'].includes(w.status) ? `<button type="button" class="mini-btn" data-wf="${esc(w.id)}" data-act="retry" data-step="${esc(s.id)}">Retry from here</button>` : ''}
    </div></li>`).join('')}</ol>`;
}
const LABEL = { start: 'Start', resume: 'Resume', pause: 'Pause after this step', cancel: 'Cancel', delete: 'Delete' };
function approvalHtml(w) {
  const s = w.steps.find((x) => x.id === w.waiting_for); if (!s) return '';
  return `<div class="wf-approval" role="group" aria-label="Approval needed"><b>Abhi asks before this step:</b>
    <p>${esc(s.approval_text || s.title)}</p>${s.query ? `<p class="small">These exact words would be searched online: <code>${esc(s.query)}</code></p>` : ''}
    <div class="row-tight"><button type="button" class="btn btn-sm" data-wf="${esc(w.id)}" data-act="approve" data-step="${esc(s.id)}" data-yes="1">Yes, do it</button>
    <button type="button" class="btn btn-ghost btn-sm" data-wf="${esc(w.id)}" data-act="approve" data-step="${esc(s.id)}" data-yes="0">No, skip it</button></div></div>`;
}
function workflowHtml(w, open) {
  const running = w.running ?? w.status === 'running';
  const agent = DIR?.agents.find((a) => a.id === w.agent);
  const done = w.steps.filter((s) => s.status === 'done').length;
  return `<div class="list-item wf-card" data-open-wf="${esc(w.id)}"><div class="text">
    <b>${esc(agent ? `${agent.glyph} ${agent.name}` : w.agent)} · ${esc(w.title)}</b>
    <div class="meta">${esc(statusWords(w.outcome && w.status === 'completed' ? w.outcome : w.status))} · ${done}/${w.steps.length} steps · ${new Date(w.created_at).toLocaleString()}</div>
    ${w.note ? `<p class="muted small" role="note">${esc(w.note)}</p>` : ''}
    ${w.status === 'waiting_approval' ? approvalHtml(w) : ''}
    ${open ? stepsHtml(w) : `<button type="button" class="mini-btn" data-wf="${esc(w.id)}" data-act="show">Show steps</button>`}
    <div class="row-tight">${buttons(w, running).map((b) => `<button type="button" class="btn ${b === 'start' || b === 'resume' ? '' : 'btn-ghost '}btn-sm" data-wf="${esc(w.id)}" data-act="${b}">${LABEL[b]}</button>`).join('')}</div>
  </div></div>`;
}

function agentsHtml() {
  if (!DIR) return skeleton(3);
  const opts = DIR.agents.map((a) => `<option value="${esc(a.id)}">${esc(a.glyph)} ${esc(a.name)}</option>`).join('');
  const where = web() ? 'In the Web app, agents use the on-device AI, keep everything in this browser and never go online.'
    : 'On this computer, agents use your local model. Only the Research agent may search the web, and it asks you each time.';
  return `<form id="wfNew" class="wf-new"><label for="wfReq"><b>What should an agent do?</b></label>
    <textarea id="wfReq" rows="2" maxlength="2000" placeholder="e.g. Review this Python function and suggest a fix"></textarea>
    <div class="row-tight"><label for="wfAgent" class="small">Agent</label><select id="wfAgent"><option value="">Choose for me</option>${opts}</select>
    <label class="small"><input type="checkbox" id="wfAi" checked> Let the AI plan the steps</label></div>
    <details><summary class="small">Add text for the agent to work on (optional)</summary>
      <input id="wfSrcLabel" maxlength="120" placeholder="What it is (e.g. job description)"><textarea id="wfSrc" rows="4" maxlength="20000" placeholder="Paste the text here"></textarea></details>
    <button type="submit" class="btn btn-sm">Make a plan</button>
    <p class="muted small">You see the plan first; nothing runs until you press Start. ${esc(where)}</p></form>
    ${DATA.full ? `<p class="muted small" role="status">The workflow history is full (${DATA.limit}). Each new workflow removes the oldest; delete ones you no longer need.</p>` : ''}
    <h3>Agents</h3>${DIR.model ? `<p class="muted small">Model in use: ${esc(DIR.model)}</p>` : ''}
    ${DIR.agents.map((a) => `<details class="wf-agent"><summary><b>${esc(a.glyph)} ${esc(a.name)}</b> · <span class="small">${esc(a.purpose)}</span>${a.model_ok === false ? ' <span class="small" role="note">(needs a bigger model)</span>' : ''}</summary>
      <p class="small"><b>Does:</b> ${esc(a.does.join('; '))}</p><p class="small"><b>Never does:</b> ${esc(a.never_does.join('; '))}</p>
      <p class="small">${a.online === 'ask_each_time' ? 'May search the web with public words only, after you say yes each time.' : 'Never goes online.'}
      ${a.model_ok === false ? ` Works best with a model of ${a.min_model_b}B or more; this one is smaller, so answers may be weaker.` : ''}
      ${a.delegates.length ? ` Can ask for help from: ${esc(a.delegates.map((d) => DIR.agents.find((x) => x.id === d)?.name || d).join(', '))}.` : ''}</p>
      <p class="small"><b>Steps:</b> ${esc(a.steps.map((s) => s.label).join(' · '))}</p></details>`).join('')}
    ${DIR.elsewhere?.length ? `<p class="muted small">On the computer and phone apps only: ${esc(DIR.elsewhere.map((a) => `${a.glyph} ${a.name}`).join(', '))}.</p>` : ''}
    <details><summary class="small">What no agent may ever do</summary><ul class="small">${DIR.never.map((n) => `<li>${esc(NEVER_WORDS[n] || n)}</li>`).join('')}</ul></details>`;
}

async function historyHtml() {
  const [tasks, actions] = await Promise.all([W.tasks(), W.actions()]);
  const rows = historyRows(DATA.workflows, tasks, actions);
  if (!rows.length) return stateHtml('empty', 'Nothing here yet', 'Finished workflows, AI tasks and Abhi actions appear here.');
  const kind = { workflow: 'Workflow', task: 'AI task', action: 'Abhi action' };
  return `<div class="list">${rows.slice(0, 100).map((r) => `<div class="list-item"${r.kind === 'workflow' ? ` data-open-wf="${esc(r.id)}"` : ''}><div class="text"><b>${esc(r.title)}</b>
    <div class="meta">${kind[r.kind]} · ${esc(statusWords(r.status))} · ${r.at ? new Date(r.at).toLocaleString() : ''}</div></div>
    ${r.kind === 'workflow' ? `<span class="actions"><button type="button" class="mini-btn" data-wf="${esc(r.id)}" data-act="show" aria-label="Open">↗</button></span>` : ''}</div>`).join('')}</div>
    <p class="muted small">AI tasks open in AI tasks, and Abhi actions (with Undo) in Abhi actions. Nothing is deleted from here.</p>`;
}

function reportsHtml() {
  const list = withReport(DATA.workflows), saved = web() ? savedReports().slice().reverse() : [];
  if (!list.length && !saved.length) return stateHtml('empty', 'No reports yet', 'A workflow that finishes writes its report here.');
  return list.map((w) => `<details class="wf-report"><summary><b>${esc(w.title)}</b> <span class="muted small">${new Date(w.finished_at || w.updated_at).toLocaleString()}</span></summary>
    <div class="md">${md(String(w.report).slice(0, 20000))}</div>
    <p class="small">${w.sent?.length ? `Sent online: ${esc(w.sent.map((q) => `“${q}”`).join(', '))}` : 'Nothing was sent online.'}${w.delegations ? ` · Other agents asked: ${w.delegations}` : ''}</p>
    <details><summary class="small">Audit trail</summary><ol class="small">${(w.audit || []).map((a) => `<li>${new Date(a.at).toLocaleTimeString()} · ${esc(a.event)}${a.step ? ` (${esc(a.step)})` : ''}${a.detail ? `: ${esc(a.detail)}` : ''}</li>`).join('')}</ol></details></details>`).join('')
    + (saved.length ? `<h3>Saved in this browser</h3>${saved.map((r) => `<details class="wf-report"><summary><b>${esc(r.title)}</b> <span class="muted small">${new Date(r.at).toLocaleString()}</span></summary><div class="md">${md(r.body)}</div></details>`).join('')}` : '');
}

async function render() {
  const box = $('#workspaceBody'); if (!box) return;
  $$('#workspaceTabs [role=tab]').forEach((t) => t.setAttribute('aria-selected', String(t.dataset.tab === TAB)));
  const count = waiting(DATA.workflows).length;
  const badge = $('#workspaceTabs [data-tab=approvals]'); if (badge) badge.textContent = count ? `Approvals (${count})` : 'Approvals';
  if (TAB === 'agents') { box.innerHTML = agentsHtml(); return; }
  if (TAB === 'active') {
    const list = DATA.workflows.filter(isActive);
    box.innerHTML = list.length ? list.map((w) => workflowHtml(w, w.id === OPEN || w.status === 'running')).join('') : stateHtml('empty', 'No active workflows', 'Make a plan in Agents.');
    return;
  }
  if (TAB === 'approvals') {
    const list = waiting(DATA.workflows);
    box.innerHTML = (list.length ? list.map((w) => workflowHtml(w, false)).join('') : stateHtml('empty', 'Nothing is waiting for you', 'When an agent needs your yes (to search the web or to save), it waits here.'))
      + '<p class="muted small">Abhi actions ask in the chat where you asked for them.</p>';
    return;
  }
  if (TAB === 'history') {
    if (OPEN) { const w = DATA.workflows.find((x) => x.id === OPEN); if (w) { box.innerHTML = `<button type="button" class="btn btn-ghost btn-sm" data-act="back">← History</button>${workflowHtml(w, true)}`; return; } }
    box.innerHTML = skeleton(4, 'list'); box.innerHTML = await historyHtml(); return;
  }
  box.innerHTML = reportsHtml();
}

async function refresh() {
  try { DATA = await W.list(); } catch (e) { $('#workspaceBody').innerHTML = failState(e, 'Workflows', false, { label: 'Try again', attr: 'data-ws-retry' }); return; }
  await render();
  const busy = DATA.workflows.some((w) => w.status === 'running');
  clearTimeout(POLL); POLL = null;
  if (busy && !web() && !$('#workspaceSheet').classList.contains('hidden')) POLL = setTimeout(refresh, 2000);   // the Web engine tells us itself
}
function scheduleRender() { if (pending) return; pending = true; setTimeout(() => { pending = false; if (!$('#workspaceSheet').classList.contains('hidden')) refresh(); }, 150); }

async function onSubmit(ev) {
  ev.preventDefault();
  const f = { request: $('#wfReq').value.trim(), agent: $('#wfAgent').value, sourceText: $('#wfSrc').value, sourceLabel: $('#wfSrcLabel').value.trim(), useAiPlan: $('#wfAi').checked };
  if (f.request.length < 3) { toast('Say what the agent should do.'); return; }
  const btn = ev.target.querySelector('button[type=submit]'); btn.disabled = true; btn.textContent = 'Planning…';
  try { const w = await W.create(f); OPEN = w.id; TAB = 'active'; toast('Plan ready. Check the steps, then press Start.'); await refresh(); }
  catch (e) { toast(errText(e), 6000); btn.disabled = false; btn.textContent = 'Make a plan'; }
}

async function onClick(ev) {
  if (ev.target.closest('[data-ws-retry]')) { openWorkspace(); return; }   // 10.4 (P5): "Try again" after a failed load
  const tab = ev.target.closest('#workspaceTabs [role=tab]');
  if (tab) { TAB = tab.dataset.tab; OPEN = null; render(); return; }
  const b = ev.target.closest('button[data-act]');
  if (!b) return;
  const act = b.dataset.act, id = b.dataset.wf;
  if (act === 'back') { OPEN = null; render(); return; }
  if (act === 'show') { OPEN = id; if (TAB !== 'history') TAB = 'active'; render(); return; }
  if (act === 'cancel' && !confirm('Cancel this workflow? Finished steps keep their results; it cannot be started again.')) return;
  if (act === 'delete' && !confirm('Delete this workflow and its report from the workspace? Anything it saved stays where it was saved.')) return;
  b.disabled = true;
  try {
    if (act === 'approve') await W.act(id, 'approve', { step: b.dataset.step, yes: b.dataset.yes === '1' });
    else if (act === 'retry') await W.act(id, 'retry', b.dataset.step);
    else await W.act(id, act);
    if (act === 'pause') toast('It will pause after the current step.');
    if (act === 'delete' && OPEN === id) OPEN = null;
  } catch (e) { toast(errText(e), 5000); }
  await refresh();
}

/** 9.7 dev.4: the chat message asks for an agent in so many words: {agent, request, name}; else null (the chat goes on). */
export async function chatOffer(text) {
  const cat = await catalog();
  const o = wc.workflowOffer(cat, text, web() ? 'web' : 'windows');
  if (!o) return null;
  return { ...o, name: o.agent ? wc.agent(cat, o.agent).name : null };
}
/** "Plan it" from the chat: the plan is made and shown under Active; nothing runs until Start. */
export async function planFromChat(o) {
  await openWorkspace('active');
  $('#workspaceBody').innerHTML = stateHtml('loading', 'Making a plan…', 'Nothing runs until you press Start.');
  try { const w = await W.create({ request: o.request, agent: o.agent, sourceText: '', sourceLabel: '', useAiPlan: true }); OPEN = w.id; TAB = 'active'; }
  catch (e) { toast(errText(e), 6000); TAB = 'agents'; }
  await refresh();
}

let wired = false;
export async function openWorkspace(tab = null) {
  closePages(); openSheet('workspaceSheet');
  if (tab && TABS.includes(tab)) TAB = tab;
  if (!wired) {
    wired = true;
    $('#workspaceSheet').addEventListener('click', onClick);
    $('#workspaceBody').addEventListener('submit', onSubmit);
    $('#workspaceClose').addEventListener('click', () => { clearTimeout(POLL); closeSheet('workspaceSheet'); });
  }
  $('#workspaceWhere').textContent = web() ? 'Workflows stay in this browser.' : 'Workflows stay on this computer.';
  $('#workspaceBody').innerHTML = skeleton(3);
  try { DIR = await W.agents(); } catch (e) { $('#workspaceBody').innerHTML = failState(e, 'Agents', false, { label: 'Try again', attr: 'data-ws-retry' }); return; }
  await refresh();
}
