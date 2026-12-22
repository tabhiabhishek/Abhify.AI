/* 7.8 Personal AI Agents ("Abhi actions"): proposal -> preview -> confirm -> audit -> undo.
   - In chat, when your own words match a fixed pattern ("add goal …", "start focus 25 min", "add event … tomorrow at 9am",
     "save memory: …") AND you allowed it (Privacy Center permission "Abhi may propose actions" + that action type's switch,
     all off by default), Abhi shows a preview card with "Do it" / "Not now" instead of sending the message to the AI.
   - The Abhi actions page: the switches, the activity log (no content: action, status, time) and Undo (7 days).
   Windows: the local backend (/actions/*), which runs each action through the feature's own code.
   Web app: the same rules (actions-core.js) in this browser: goals/habits (hub-ui), calendar/focus (productivity-ui),
   memories (on-device store). Nothing is sent anywhere. The AI model never proposes or runs an action.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, store, stateHtml, PLATFORM, consentMod,
   onDevice, addMsg, state, localMemEvent). Loaded on first use.
   8.0 (extends the above): multi-step plans ("plan my week", "prepare for interview as … on …", "plan study for … by …"),
   each step an ordinary proposal approved and undone on its own; and AI-suggested actions (extra Privacy Center permission
   "Abhi's AI may suggest actions", local model only: the backend's Ollama on Windows, the already-loaded on-device model in
   the Web app), validated strictly by os-core.js and shown as the same preview card. */
import * as ac from './actions-core.js';
import * as hc from './hub-core.js';
import * as oc from './os-core.js';

const KEY = 'abhify.actions.v1';
const offsetMin = () => -new Date().getTimezoneOffset();
const todayDay = () => hc.today(Date.now(), offsetMin());
const rid = (p) => p + (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)).replace(/-/g, '').slice(0, 10);
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));
const hub = async () => (await import('./hub-ui.js'))._local;
const prod = async () => (await import('./productivity-ui.js'))._local;
const CELL = 'actions.propose.local', SUGGEST_CELL = 'actions.suggest.local';

/* ---------- the Web app's local engine (same shapes as the backend) ---------- */
const local = {
  data() { const d = store.json(KEY, null); const base = { ...ac.defaultSettings(), log: [] };
    return d && typeof d === 'object' ? { ...base, ...d, enabled: { ...base.enabled, ...(d.enabled || {}) }, log: Array.isArray(d.log) ? d.log : [] } : base; },
  save(d) { store.setJson(KEY, d); },
  async permission() { try { return (await consentMod()).allows(CELL); } catch { return false; } },
  async suggestPermission() { try { return (await consentMod()).allows(SUGGEST_CELL); } catch { return false; } },
  async settings() {
    const d = this.data(), mine = Object.entries(ac.ACTIONS).filter(([, s]) => s.platforms.includes('web'));
    return { permission: await this.permission(), suggest: await this.suggestPermission(), enabled: Object.fromEntries(mine.map(([a]) => [a, d.enabled[a] === true])), actions: mine.map(([a, s]) => ({ id: a, label: s.label })) };
  },
  async setEnabled(ch) {
    const d = this.data();
    for (const [a, on] of Object.entries(ch)) { if (!ac.ACTIONS[a] || !ac.ACTIONS[a].platforms.includes('web')) throw new Error('Unknown action.'); d.enabled[a] = on === true; }
    this.save(d); return this.settings();
  },
  async enabled() { return ac.enabledActions(this.data(), 'web', await this.permission()); },
  pending: new Map(),
  async propose(text) {
    const p = ac.parse(text, todayDay(), 'web', await this.enabled());
    if (!p) return null;
    return this.register(p);
  },
  async plan(text) {                                   // 8.0: every allowed step is an ordinary pending proposal
    const pl = oc.plan(text, todayDay(), 'web', await this.enabled());
    if (!pl) return null;
    const steps = [];
    for (const st of pl.steps) {
      const base = { action: st.action, params: st.params, preview: st.preview, risk: st.risk };
      steps.push(st.allowed ? { ...(await this.register(base)), allowed: true } : { ...base, id: null, allowed: false });
    }
    return { ...pl, steps };
  },
  async suggest(text) {                                // 8.0: the on-device model, only when it is already loaded (never downloads here)
    const en = await this.enabled(), t = todayDay();
    if (!en.length || !(await this.suggestPermission()) || !oc.looksLikeRequest(text)) return null;
    if (ac.parse(text, t, 'web', en) || oc.plan(text, t, 'web', en)) return null;
    const allowed = oc.SUGGESTABLE.filter((a) => en.includes(a));
    if (!allowed.length) return null;
    let reply;
    try {
      const od = await onDevice();
      if (!od.ready()) return null;
      reply = await od.chat([{ role: 'system', content: 'You map one request to at most one app action. Reply with JSON only.' },
        { role: 'user', content: oc.suggestPrompt(text, t, allowed) }], { maxTokens: 160, json: true });
    } catch { return null; }
    const p = oc.fromModel(reply, text, t, 'web', en);
    return p ? this.register(p) : null;
  },
  async register(p) {
    if (p.action === 'habit.check') {
      const habits = (await hub()).habits(), r = ac.resolveHabit(p.params.title, habits);
      if (!r.id) return { ...p, id: null, blocked: 'No single habit matches.' + (r.candidates.length ? ` Did you mean: ${r.candidates.join(', ')}?` : '') };
      const h = habits.find((x) => x.id === r.id);
      if ((h.checkins || []).includes(p.params.day)) return { ...p, id: null, blocked: `"${h.title}" is already checked off for today.` };
      p.params = { ...p.params, habit_id: h.id, title: h.title }; p.preview = ac.preview('habit.check', p.params);
    }
    const id = rid('p-'); this.pending.set(id, { ...p, at: Date.now() });
    return { ...p, id };
  },
  log(action, status, ref = null) { const d = this.data(), e = ac.logEntry(rid('a-'), action, status, Date.now(), ref); d.log = ac.append(d.log, e); this.save(d); return e; },
  async run(p) {
    const q = p.params;
    switch (p.action) {
      case 'goal.create': return (await hub()).saveGoal({ title: q.title, target_date: q.target_date }).id;
      case 'habit.create': return (await hub()).saveHabit({ title: q.title, schedule: q.schedule }).id;
      case 'habit.check': {
        const H = await hub(), h = H.habits().find((x) => x.id === q.habit_id);
        if (!h) throw new Error('That habit no longer exists.');
        if ((h.checkins || []).includes(q.day)) throw new Error('Already checked off for today.');
        H.check(q.habit_id, q.day); return `${q.habit_id}|${q.day}`;
      }
      case 'focus.start': return (await prod()).start('focus', q.minutes, q.label || '').current.id;
      case 'calendar.add': {
        const P = await prod(), uid = rid('abhi-action-');
        const r = P.importEvents(ac.icsOf(q, uid), [`uid:${uid}`], 'Abhi actions');
        const ev = P.cal().events.find((e) => e.uid === uid);
        if (!r.added || !ev) throw new Error("The event couldn't be added.");
        return ev.id;
      }
      case 'memory.save': {
        const od = await onDevice(), nid = await od.local.addMemory(q.text);
        try { localMemEvent('created', nid, 'actions'); } catch { /* history is best effort */ }
        return String(nid);
      }
      default: throw new Error('Unknown action.');
    }
  },
  async apply(id, approved) {
    if (!approved) throw new Error('Press Do it to confirm.');
    const p = this.pending.get(id); this.pending.delete(id);
    if (!p || Date.now() - p.at > 15 * 60000) throw new Error('This proposal expired. Ask again.');
    if (!(await this.enabled()).includes(p.action)) throw new Error("This action type isn't allowed any more (Privacy Center or Abhi actions settings).");
    let ref;
    try { ref = await this.run(p); } catch (e) { this.log(p.action, 'failed'); throw e; }
    return { done: true, entry: this.log(p.action, 'done', ref), preview: p.preview };
  },
  /** 9.7: one item you approved, word for word, in an Agent workflow. Owner decision: the workflow yes is the permission, so
   *  the action switches aren't checked; done through the same code and logged with Undo, like any action. */
  async runForAgent(action, params) {
    if (!ac.ACTIONS[action] || !ac.ACTIONS[action].platforms.includes('web')) throw new Error("That isn't available in the Web app.");
    let ref;
    try { ref = await this.run({ action, params }); } catch (e) { this.log(action, 'failed'); throw e; }
    return this.log(action, 'done', ref);
  },
  decline(id) { const p = this.pending.get(id); this.pending.delete(id); if (!p) throw new Error('This proposal expired.'); return { entry: this.log(p.action, 'declined') }; },
  async reverse(e) {
    const ref = e.ref;
    switch (e.action) {
      case 'goal.create': if (!(await hub()).deleteGoal(ref)) throw new Error('The goal was already deleted.'); return;
      case 'habit.create': if (!(await hub()).deleteHabit(ref)) throw new Error('The habit was already deleted.'); return;
      case 'habit.check': {
        const [hid, day] = ref.split('|'), H = await hub(), h = H.habits().find((x) => x.id === hid);
        if (!h || !(h.checkins || []).includes(day)) throw new Error('That check-in is already gone.');
        H.check(hid, day); return;
      }
      case 'focus.start': {
        const P = await prod(), cur = P.settle(P.focusData()).current;
        if (!cur || cur.id !== ref) throw new Error('That focus session has already ended; finished sessions stay in your history.');
        P.act('cancel'); return;
      }
      case 'calendar.add': if (!(await prod()).remove(ref)) throw new Error('The event was already deleted.'); return;
      case 'memory.save': { const od = await onDevice(); await od.local.deleteMemory(Number(ref)); try { localMemEvent('deleted', Number(ref), 'actions'); } catch { /* best effort */ } return; }
      default: throw new Error('Unknown action.');
    }
  },
  async undo(id) {
    const d = this.data(), e = d.log.find((x) => x.id === id);
    if (!e) throw new Error('Not in the activity log');
    if (!ac.canUndo(e, Date.now())) throw new Error("This can't be undone (only done actions from the last 7 days).");
    await this.reverse(e);
    const d2 = this.data(); d2.log = ac.mark(d2.log, id, 'undone'); this.save(d2); return { undone: id };
  },
  logView() { const now = Date.now(); return { log: [...this.data().log].reverse().map((e) => ({ ...e, label: ac.ACTIONS[e.action].label, can_undo: ac.canUndo(e, now) })) }; },
  clearLog() { const d = this.data(); d.log = []; this.save(d); return { log: [] }; },
};

const A = {
  settings: () => (web() ? local.settings() : api('/actions/settings')),
  setEnabled: (enabled) => (web() ? local.setEnabled(enabled) : api('/actions/settings', { method: 'PUT', body: { enabled } })),
  propose: async (text) => (web() ? local.propose(text) : (await api(`/actions/propose?offset=${offsetMin()}`, { method: 'POST', body: { text }, timeout: 4000 })).proposal),
  plan: async (text) => (web() ? local.plan(text) : (await api(`/actions/plan?offset=${offsetMin()}`, { method: 'POST', body: { text }, timeout: 4000 })).plan),
  suggest: async (text) => (web() ? local.suggest(text) : (await api(`/actions/suggest?offset=${offsetMin()}`, { method: 'POST', body: { text }, timeout: 30000 })).proposal),
  apply: (id) => (web() ? local.apply(id, true) : api(`/actions/${encodeURIComponent(id)}/apply`, { method: 'POST', body: { approved: true } })),
  decline: (id) => (web() ? local.decline(id) : api(`/actions/${encodeURIComponent(id)}/decline`, { method: 'POST' })),
  log: () => (web() ? local.logView() : api('/actions/log')),
  undo: (id) => (web() ? local.undo(id) : api(`/actions/log/${encodeURIComponent(id)}/undo`, { method: 'POST' })),
  clearLog: () => (web() ? local.clearLog() : api('/actions/log', { method: 'DELETE' })),
};

/* ---------- chat: a preview card instead of an AI answer (only when allowed and matched) ---------- */
export async function maybePropose(text) {
  if (!web() && !state.online) return false;
  if (web() && !(await local.permission())) return false;                 // cheap check first: nothing to do when off
  let p, checking = null;
  try { p = await A.propose(text); } catch { return false; }               // the chat continues as before
  if (!p) {                                                                // 8.0: a multi-step plan, else one AI-suggested action
    let pl = null;
    try { pl = await A.plan(text); } catch { pl = null; }
    if (pl) { showPlan(pl); return true; }
    if (!oc.looksLikeRequest(text)) return false;
    const s = await A.settings().catch(() => null);
    if (!s?.suggest) return false;                                         // the extra permission is off: nothing to check
    checking = addMsg('bot', '<div class="app-reply" role="status"><p class="muted small">Checking whether Abhi can do this for you (the AI on this device)…</p></div>');
    try { p = await A.suggest(text); } catch { p = null; }
    if (!p) { checking.remove(); return false; }
  }
  const el = checking || addMsg('bot', '');
  const b = el.querySelector('.bubble');
  if (!p.id) { b.innerHTML = `<div class="app-reply" role="status"><p><b>Abhi action</b>: ${esc(p.preview)}</p><p class="muted small">${esc(p.blocked || "This can't be done.")}</p></div>`; return true; }
  b.innerHTML = `<div class="app-reply action-card" role="group" aria-label="Proposed action"><p><b>Abhi can do this for you:</b></p><p>${esc(p.preview)}</p>
    ${p.source === 'ai' ? '<p class="muted small">Suggested by the AI on this device from your words. Check it before you press Do it.</p>' : ''}
    <p class="muted small">Nothing happens until you press Do it. You can undo it in Abhi actions.</p>
    <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-act-do>Do it</button><button type="button" class="btn btn-ghost btn-sm" data-act-no>Not now</button></div></div>`;
  b.onclick = (ev) => {
    const btn = ev.target.closest('button'); if (!btn) return;
    if (btn.dataset.actDo !== undefined) {
      btn.disabled = true;
      Promise.resolve(A.apply(p.id)).then((r) => {
        b.innerHTML = `<div class="app-reply" role="status"><p>✓ Done: ${esc(r.preview || p.preview)}</p><div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-act-undo="${esc(r.entry.id)}">Undo</button></div></div>`;
        window.renderHome?.();
      }).catch((e) => { b.innerHTML = `<div class="app-reply" role="alert"><p>Not done: ${esc(errText(e))}</p></div>`; });
    } else if (btn.dataset.actNo !== undefined) {
      Promise.resolve(A.decline(p.id)).catch(() => {});
      b.innerHTML = '<div class="app-reply" role="status"><p class="muted">Not done. Nothing was changed.</p></div>';
    } else if (btn.dataset.actUndo) {
      Promise.resolve(A.undo(btn.dataset.actUndo)).then(() => { b.innerHTML = '<div class="app-reply" role="status"><p class="muted">Undone.</p></div>'; window.renderHome?.(); })
        .catch((e) => toast(errText(e)));
    }
  };
  return true;
}

/* 8.0: a multi-step plan card: each allowed step has its own checkbox; "Do the selected steps" applies them one by one
   (each one logged and undoable in Abhi actions); steps whose action type is switched off are shown but can't be done. */
function showPlan(pl) {
  const el = addMsg('bot', ''), b = el.querySelector('.bubble');
  const ok = pl.steps.filter((s) => s.id);
  b.innerHTML = `<div class="app-reply action-card" role="group" aria-label="Proposed plan"><p><b>${esc(pl.title)}</b></p>
    <p class="muted small">Abhi can do these ${ok.length} step${ok.length === 1 ? '' : 's'} for you. Nothing happens until you press the button; each step can be undone in Abhi actions.</p>
    <div class="list">${pl.steps.map((s, i) => (s.id ? `<label class="field check"><input type="checkbox" data-plan-step="${i}" checked><span>${esc(s.preview)}</span></label>`
      : `<p class="muted small">— ${esc(s.preview)} (this action type is switched off in Abhi actions)</p>`)).join('')}</div>
    <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-plan-do>Do the selected steps</button><button type="button" class="btn btn-ghost btn-sm" data-plan-no>Not now</button></div></div>`;
  b.onclick = async (ev) => {
    const btn = ev.target.closest('button'); if (!btn) return;
    if (btn.dataset.planOpen !== undefined) { openActions(); return; }
    if (btn.dataset.planNo !== undefined) {
      for (const s of ok) Promise.resolve(A.decline(s.id)).catch(() => {});
      b.innerHTML = '<div class="app-reply" role="status"><p class="muted">Not done. Nothing was changed.</p></div>'; return;
    }
    if (btn.dataset.planDo === undefined) return;
    btn.disabled = true;
    const picked = new Set([...b.querySelectorAll('[data-plan-step]:checked')].map((x) => +x.dataset.planStep));
    const lines = [];
    for (const [i, s] of pl.steps.entries()) {
      if (!s.id) continue;
      if (!picked.has(i)) { Promise.resolve(A.decline(s.id)).catch(() => {}); continue; }
      try { await A.apply(s.id); lines.push(`✓ ${s.preview}`); } catch (e) { lines.push(`✗ ${s.preview}: ${errText(e)}`); }
    }
    b.innerHTML = `<div class="app-reply" role="status"><p><b>${esc(pl.title)}</b></p>${lines.length ? `<ul>${lines.map((l) => `<li class="small">${esc(l)}</li>`).join('')}</ul>` : '<p class="muted">No steps were selected. Nothing was changed.</p>'}
      <p class="muted small">Undo any step in Abhi actions.</p><button type="button" class="btn btn-ghost btn-sm" data-plan-open>Open Abhi actions</button></div>`;
    window.renderHome?.();
  };
}

/* ---------- the Abhi actions page ---------- */
const STATUS_TEXT = { done: 'Done', declined: 'Not done', undone: 'Undone', failed: 'Failed' };
async function render() {
  const box = $('#actionsBody');
  let s, lg;
  try { [s, lg] = await Promise.all([A.settings(), A.log()]); } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load Abhi actions", errText(e)); return; }
  const examples = { 'goal.create': 'add goal Learn Spanish by 2027-03-01', 'habit.create': 'add habit read 20 minutes', 'habit.check': 'check off habit read',
    'focus.start': 'start focus 25 min on the report', 'calendar.add': 'add event Dentist tomorrow at 9:30am for 45 min', 'memory.save': 'save memory: my locker is number 12' };
  box.innerHTML = `<section aria-label="Permission"><div class="card"><div class="card-head"><b>Abhi may propose actions</b><span class="tag">${s.permission ? 'On' : 'Off'}</span></div>
      <p class="small">${s.permission ? 'On. Abhi proposes only the action types switched on below, and only when your own words ask for one.' : 'Off. Nothing is ever proposed. Turn it on in Settings → Privacy Center.'}</p>
      <p class="small"><b>Abhi's AI may suggest actions:</b> ${s.suggest ? 'On. For requests that match no fixed phrase, the AI on this device may suggest one action (previewed, never run by itself).' : 'Off. Only fixed phrases and plans are used.'}</p>
      <button type="button" class="btn btn-ghost btn-sm" id="actPrivacy">Open Privacy Center</button></div></section>
    <section aria-label="Action types"><h3 class="set-h">Action types (all start off)</h3><div class="list">
      ${s.actions.map((a) => `<label class="field check"><input type="checkbox" data-act-type="${esc(a.id)}" ${s.enabled[a.id] ? 'checked' : ''}><span><b>${esc(a.label)}</b><br><span class="muted small">Say: “${esc(examples[a.id] || '')}”</span></span></label>`).join('')}
    </div><p class="muted small">Every action shows a preview first and needs Do it. "Remember that …" keeps working as before and is never an action.</p>
    <p class="muted small"><b>Plans</b> (several steps, each one approved and undoable): “plan my week”, “prepare for interview as Data Analyst on 2026-12-20”, “plan study for SQL by 2027-01-15”. They use the action types switched on above.</p></section>
    <section aria-label="Activity"><div class="card-head"><h3 class="set-h">What Abhi did</h3>${lg.log.length ? '<button type="button" class="btn btn-ghost btn-sm" id="actClear">Clear the list</button>' : ''}</div>
      ${lg.log.length ? `<div class="list">${lg.log.slice(0, 100).map((e) => `<div class="row-tight" data-entry="${esc(e.id)}"><span class="small">${esc(e.label)} · ${esc(STATUS_TEXT[e.status] || e.status)} · ${esc(new Date(e.at).toLocaleString())}</span>${e.can_undo ? `<button type="button" class="btn btn-ghost btn-sm" data-undo="${esc(e.id)}" aria-label="Undo: ${esc(e.label)}">Undo</button>` : ''}</div>`).join('')}</div>`
        : stateHtml('empty', 'Nothing yet', 'Actions you confirm appear here (only the type, the result and the time, never what you wrote).', true)}</section>`;
}
function click(ev) {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.id === 'actPrivacy') { closeSheet('actionsSheet'); openPrivacy(); return; }
  if (b.id === 'actClear') { if (confirm('Clear the activity list? Undo will no longer be offered for these actions.')) Promise.resolve(A.clearLog()).then(render).catch((e) => toast(errText(e))); return; }
  if (b.dataset.undo) Promise.resolve(A.undo(b.dataset.undo)).then(() => { toast('Undone'); render(); window.renderHome?.(); }).catch((e) => toast(errText(e)));
}
function change(ev) {
  const t = ev.target; if (!t.dataset.actType) return;
  Promise.resolve(A.setEnabled({ [t.dataset.actType]: t.checked })).then(render).catch((e) => { toast(errText(e)); render(); });
}
let wired = false;
export async function openActions() {
  closePages(); openSheet('actionsSheet');
  if (!wired) {
    wired = true;
    $('#actionsBody').addEventListener('click', click);
    $('#actionsBody').addEventListener('change', change);
    $('#actionsClose').addEventListener('click', () => closeSheet('actionsSheet'));
  }
  $('#actionsWhere').textContent = web() ? 'Everything stays in this browser on this device.' : 'Everything stays on this computer.';
  render();
}

/** 9.7: the activity list (action, status, time; never any content), read-only, for the Agent Workspace's History. */
export const activityLog = () => A.log();

/* Test hooks (the Node harness): the Web app's local engine only. */
export const _local = local;
