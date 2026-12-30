/* 8.0 Personal AI OS: the Abhi overview page and habit reminders while the app is open.
   - Abhi overview: one page across Today (agenda, habits, focus), goals, the monthly review (last 30 days vs the 30 before),
     skills, research notebooks and Abhi actions, with shortcuts to each feature. Read-only: built on request from each
     feature's own local records; nothing new is collected.
   - Habit reminders: a habit can have a reminder time (Goals & habits). While Abhify is open, it checks once a minute and
     shows each due reminder once per day (a toast and a note on the overview). Windows: the local backend
     (/os/overview, /os/monthly, /os/reminders/check). Web app: the same rules (os-core.js) in this browser only.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, store, stateHtml, PLATFORM, state,
   onDevice, consentMod, openConversation, openMemory, openProjects, showProject, switchTab).
   8.5 Connections: links between your own items that share distinctive words (os-core.js relate), with the reason. */
import * as oc from './os-core.js';
import * as hc from './hub-core.js';
import * as lc from './learning-core.js';

const KEY = 'abhify.reminders.v1';
const offsetMin = () => -new Date().getTimezoneOffset();
const todayDay = () => hc.today(Date.now(), offsetMin());
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));
const mod = async (name) => (await import(`./${name}.js`))._local;

/* ---------- the Web app's local engine (same shapes as the backend) ---------- */
const local = {
  async monthly() {
    const [H, C, P, A] = await Promise.all([mod('hub-ui'), mod('career-ui'), mod('productivity-ui'), mod('actions-ui')]);
    return oc.monthly({ offset: offsetMin(), events: C.events(), focus: P.focusData().history, goals: H.goalsData().goals,
      habits: H.habitsData().habits, actions: A.data().log }, todayDay());
  },
  async weekly() {                                                         // 8.3: the same records, a 7-day window
    const [H, C, P, A] = await Promise.all([mod('hub-ui'), mod('career-ui'), mod('productivity-ui'), mod('actions-ui')]);
    return oc.weekly({ offset: offsetMin(), events: C.events(), focus: P.focusData().history, goals: H.goalsData().goals,
      habits: H.habitsData().habits, actions: A.data().log }, todayDay());
  },
  async overview() {
    const [H, C, R, A] = await Promise.all([mod('hub-ui'), mod('career-ui'), mod('research-ui'), mod('actions-ui')]);
    const [today, monthly, weekly, sk, st] = await Promise.all([H.today(), this.monthly(), this.weekly(), C.skills().catch(() => null), A.settings()]);
    const nbs = R.list().notebooks;
    return { today, monthly, weekly,
      skills: sk ? { overall: sk.overall, counts: sk.counts, strongest: sk.strongest, focus: sk.focus, rated: sk.skills.length } : { overall: 0, counts: null, strongest: [], focus: [], rated: 0 },
      research: { notebooks: nbs.length, recent: nbs.slice(0, 3).map((n) => ({ id: n.id, title: n.title, sources: n.sources })) },
      actions: { permission: st.permission, suggest: st.suggest, enabled: Object.values(st.enabled).filter(Boolean).length } };
  },
  async connections() {                                                    // 8.5: this browser's own chats, memories, Study and notebooks
    const items = await this.items();
    const res = oc.relate(items), refs = Object.fromEntries(items.map((it) => [it.id, it.ref])), counts = {};
    for (const it of items) counts[it.kind] = (counts[it.kind] || 0) + 1;
    for (const [k, v] of Object.entries(res.items)) v.ref = refs[k];
    return { ...res, scanned: items.length, counts, focus: null };
  },
  /* 9.2 Phase 3: the graph view in this browser (os-core graph: recorded, suggested and your own links; search and filters).
     Your corrections stay in this browser (GRAPH_KEY); the links hidden in 8.9 move in once; corrections of deleted items are removed. */
  graphCorrections() {
    let c = store.json(GRAPH_KEY, null);
    if (!c) { c = oc.cleanCorrections({ hidden: store.json(HIDDEN_KEY, []) || [] }); store.setJson(GRAPH_KEY, c); }
    return oc.cleanCorrections(c);
  },
  async graph({ q = '', kinds = null, since = null, until = null, focus = null, limit = oc.GRAPH_MAX } = {}) {
    const items = [...await this.items(), ...await this.goalItems()];
    const res = oc.graph(items, this.graphCorrections(), { q, kinds, since, until, focus, limit });
    if (res.pruned) store.setJson(GRAPH_KEY, res.corrections);
    const refs = Object.fromEntries(items.map((it) => [it.id, it.ref])), sources = {};
    for (const it of items) sources[it.kind] = (sources[it.kind] || 0) + 1;
    for (const [k, v] of Object.entries(res.items)) v.ref = refs[k];
    return { ...res, scanned: items.length, sources, focus };
  },
  async graphItems() { return [...await this.items(), ...await this.goalItems()].map((it) => ({ id: it.id, kind: it.kind, title: it.title, at: it.at ?? null })); },
  async correct({ op, a = '', b = '', note = '' }) {
    const c = this.graphCorrections();
    if (!['confirm', 'unconfirm', 'hide', 'unhide', 'add', 'remove'].includes(op)) throw new Error('Unknown correction.');
    if (!a || !b || a === b) throw new Error('Choose two different items.');
    const k = oc.pairKey(a, b), not = (h) => h !== k, notPair = (x) => oc.pairKey(x.a, x.b) !== k;
    if (op === 'add') {
      const ids = new Set((await this.graphItems()).map((it) => it.id));
      if (!ids.has(a) || !ids.has(b)) throw new Error('One of these items no longer exists.');
      c.added = [...c.added.filter(notPair), { a, b, note: String(note || '') }]; c.hidden = c.hidden.filter(not);
    } else if (op === 'remove') c.added = c.added.filter(notPair);
    else if (op === 'confirm') { c.confirmed.push(k); c.hidden = c.hidden.filter(not); }
    else if (op === 'unconfirm') c.confirmed = c.confirmed.filter(not);
    else if (op === 'hide') { c.hidden.push(k); c.confirmed = c.confirmed.filter(not); }
    else if (op === 'unhide') c.hidden = c.hidden.filter(not);
    store.setJson(GRAPH_KEY, oc.cleanCorrections(c));
    return { corrections: this.graphCorrections() };
  },
  async goalItems() {                                                      // 9.2: this browser's goals (Goals & habits)
    const H = await mod('hub-ui');
    return H.goalsData().goals.filter((g) => g.status !== 'archived').map((g) => ({ id: `goal:${g.id}`, kind: 'goal', ref: g.id, title: `Goal: ${g.title || ''}`,
      text: `${g.title || ''} ${g.why || ''} ${(g.milestones || []).map((m) => m.title || '').join(' ')}`.slice(0, 3000), at: g.updated_at ?? g.created_at ?? null }));
  },
  async items() {                                                          // the items Connections compares (8.5), with dates (9.2)
    const [od, cm, R] = await Promise.all([onDevice(), consentMod(), mod('research-ui')]);
    const items = [], chats = new Map();
    for (const m of (await od.local.allMessages()) || []) {
      if (m.role !== 'user') continue;
      const k = String(m.cid ?? 'chat'), c = chats.get(k) || { first: m.content, text: [], at: null };
      c.text.push(m.content); c.at = Math.max(c.at ?? 0, m.at ?? 0) || null; chats.set(k, c);
    }
    for (const [k, c] of chats) items.push({ id: `conversation:${k}`, kind: 'conversation', ref: k, title: String(c.first || 'Chat').slice(0, 60), text: c.text.slice(-12).join(' ').slice(0, 3000), at: c.at });
    if (cm.allows('assistant.memories.local')) for (const m of (await od.local.memories()) || []) {
      if (m.expires_at && m.expires_at < Date.now()) continue;
      items.push({ id: `memory:${m.id}`, kind: 'memory', ref: String(m.id), title: `Memory (${m.category || 'general'})`, text: String(m.content || '').slice(0, 3000), at: m.updated_at ?? m.at ?? null });
    }
    try {
      const sd = JSON.parse(localStorage.getItem('abhify.study.v1') || '{}');
      for (const [k, e] of Object.entries(sd.lessons || {})) items.push({ id: `lesson:${k}`, kind: 'lesson', ref: k, title: e.title || 'Lesson', text: String(e.markdown || '').slice(0, 3000) });
      for (const st of sd.stories || []) items.push({ id: `story:${st.id}`, kind: 'story', ref: st.id, title: st.title || 'Story', text: `${st.situation || ''} ${st.task || ''} ${st.action || ''} ${st.result || ''}`.slice(0, 3000) });
    } catch { /* no Study data */ }
    for (const n of R.data?.().notebooks || []) {
      const pins = (n.pins || []).map((p) => `${p.title || ''} ${p.excerpt || ''}`).join(' ');
      items.push({ id: `research:${n.id}`, kind: 'research', ref: n.id, title: `Research: ${n.title || 'Notebook'}`, text: `${n.question || ''} ${n.notes || ''} ${pins}`.slice(0, 3000),
        at: n.updated_at ?? null });
    }
    return items;
  },
  async checkReminders() {
    const H = await mod('hub-ui'), t = todayDay(), now = new Date(Date.now());
    const d = store.json(KEY, null) || { schema: 1, fired: [] };
    const fired = oc.pruneFired(Array.isArray(d.fired) ? d.fired : [], t);
    const due = [...oc.dueReminders(H.habitsData().habits, t, now.getHours() * 60 + now.getMinutes(), fired), ...reviewReminder(hc.isoOf(t), fired)];
    store.setJson(KEY, { schema: 1, fired: [...fired, ...due.map((r) => r.key)] });
    return { due };
  },
};

/** 9.8: the Study review reminder (off by default): one in-app notice a day when reviews are due. */
export function reviewReminder(iso, fired, raw = (() => { try { return localStorage.getItem('abhify.study.v1'); } catch { return null; } })()) {
  if (fired.includes(`review|${iso}`)) return [];
  let d;
  try { d = JSON.parse(raw || '{}') || {}; } catch { return []; }
  if (!d.settings?.review_reminder) return [];
  const items = [...Object.values(d.cards || {}).map((v, i) => ({ id: `c${i}`, due: v.due ?? null, retired: Boolean(v.done) })),
    ...Object.values(d.reviews || {}).map((v, i) => ({ id: `q${i}`, due: v.due ?? null, retired: Boolean(v.done) || !v.due }))];
  const n = lc.dueQueue(items, iso).today.length;
  return n ? [{ id: 'review', kind: 'review', title: `${n} review${n === 1 ? '' : 's'} due`, key: `review|${iso}`, count: n, time: null }] : [];
}

const O = {
  overview: () => (web() ? local.overview() : api(`/os/overview?offset=${offsetMin()}`, { timeout: 10000 })),
  connections: () => (web() ? local.connections() : api('/graph/connections', { timeout: 20000 })),
  // 9.2 Phase 3: the graph view and your corrections (Windows: this computer's backend; Web: this browser)
  graph: (o = {}) => (web() ? local.graph(o) : api(`/graph?${new URLSearchParams(Object.entries({ q: o.q || '', kinds: (o.kinds || []).join(','),
    ...(o.since != null ? { since: o.since } : {}), ...(o.until != null ? { until: o.until } : {}), ...(o.focus ? { focus: o.focus } : {}), limit: o.limit || 60 }))}`, { timeout: 20000 })),
  graphItems: () => (web() ? local.graphItems() : api('/graph/items', { timeout: 20000 }).then((r) => r.items)),
  correct: (body) => (web() ? local.correct(body) : api('/graph/corrections', { method: 'POST', body, timeout: 8000 })),
  reminders: () => (web() ? local.checkReminders() : api(`/os/reminders/check?offset=${offsetMin()}`, { method: 'POST', timeout: 5000 })),
};

/* ---------- habit reminders while the app is open ---------- */
let shown = [];
async function tick() {
  if (!web() && !state.online) return;
  let r;
  try { r = await O.reminders(); } catch { return; }
  for (const x of r.due || []) {
    shown = [...shown.filter((s) => s.key !== x.key), x].slice(-10);
    toast(x.kind === 'review' ? `📚 ${x.title} today. Open Study → Due today.` : `⏰ Habit reminder: ${x.title} (${x.time}). Check it off in Goals & habits.`, 12000);
  }
  if (web()) return;                                                       // 8.6 routines: AI tasks run in the Windows app only
  try {
    const rr = await api(`/routines/check?offset=${offsetMin()}`, { method: 'POST', timeout: 8000 });
    for (const x of rr.ran || []) toast(x.error ? `Routine "${x.name}" couldn't start: ${x.error}` : `Routine "${x.name}" started. See AI tasks for the result.`, 10000);
  } catch { /* the next minute tries again */ }
}
let timer = null;
export function startReminders() {
  if (timer) return;
  setTimeout(tick, 4000);
  timer = setInterval(tick, 60000);
}

/* ---------- the Abhi overview page ---------- */
const n = (v) => (v === null || v === undefined ? '–' : String(v));
const diff = (a, b) => { const d = a - b; return d ? ` <span class="muted small">(${d > 0 ? '+' : ''}${d})</span>` : ''; };
function render(o) {
  const t = o.today, m = o.monthly, lt = m.learning.this, ll = m.learning.last;
  const dueHabits = (t.habits || []).filter((h) => h.stats?.due_today);
  const goals = t.goals || [];
  return `<section aria-label="Today"><h3 class="set-h">Today</h3><div class="card">
      ${(t.agenda || []).length ? `<ul>${t.agenda.slice(0, 5).map((a) => `<li class="small">${a.all_day ? 'All day' : esc(a.start || '')} · ${esc(a.title)}</li>`).join('')}</ul>` : '<p class="small muted">Nothing on the calendar today.</p>'}
      <p class="small">Focus today: ${n(t.focus?.today_minutes)} min · Habits still due: ${dueHabits.length ? dueHabits.map((h) => esc(h.title)).join(', ') : 'none'}</p>
      ${shown.length ? `<p class="small">Reminders shown today: ${shown.map((s) => (s.time ? `${esc(s.title)} (${esc(s.time)})` : esc(s.title))).join(', ')}</p>` : ''}
      <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-go="goals">Goals & habits</button><button type="button" class="btn btn-ghost btn-sm" data-go="focus">Focus</button><button type="button" class="btn btn-ghost btn-sm" data-go="calendar">Calendar</button></div></div></section>
    ${o.weekly ? `<section aria-label="This week"><h3 class="set-h">This week <span class="muted small">${esc(o.weekly.from)} – ${esc(o.weekly.to)}</span></h3><div class="card">
      <ul>${o.weekly.highlights.map((h) => `<li class="small">${esc(h)}</li>`).join('')}</ul>
      <div class="os-grid" role="list">
        <div role="listitem"><b>${o.weekly.learning.this.active_days}</b>${diff(o.weekly.learning.this.active_days, o.weekly.learning.last.active_days)}<br><span class="muted small">study days</span></div>
        <div role="listitem"><b>${o.weekly.focus.this.minutes}</b>${diff(o.weekly.focus.this.minutes, o.weekly.focus.last.minutes)}<br><span class="muted small">focus minutes</span></div>
        <div role="listitem"><b>${o.weekly.habits.this}</b>${diff(o.weekly.habits.this, o.weekly.habits.last)}<br><span class="muted small">habit check-ins</span></div>
        <div role="listitem"><b>${o.weekly.goals_done}</b><br><span class="muted small">goals completed</span></div>
      </div>
      <p class="muted small">Numbers in brackets: compared with the week before.</p></div></section>` : ''}
    <section aria-label="Monthly review"><h3 class="set-h">Monthly review <span class="muted small">${esc(m.from)} – ${esc(m.to)}</span></h3><div class="card">
      <ul>${m.highlights.map((h) => `<li class="small">${esc(h)}</li>`).join('')}</ul>
      <div class="os-grid" role="list">
        <div role="listitem"><b>${lt.active_days}</b>${diff(lt.active_days, ll.active_days)}<br><span class="muted small">study days</span></div>
        <div role="listitem"><b>${lt.lessons}</b>${diff(lt.lessons, ll.lessons)}<br><span class="muted small">lessons done</span></div>
        <div role="listitem"><b>${m.focus.this.minutes}</b>${diff(m.focus.this.minutes, m.focus.last.minutes)}<br><span class="muted small">focus minutes</span></div>
        <div role="listitem"><b>${m.goals.done_recent}</b><br><span class="muted small">goals completed</span></div>
        <div role="listitem"><b>${m.actions.done}</b><br><span class="muted small">Abhi actions done</span></div>
      </div>
      ${m.habits.length ? `<p class="small">Habits (last 30 days): ${m.habits.slice(0, 5).map((h) => `${esc(h.title)} ${h.rate_30 === null ? `${n(h.week_done)}/${n(h.week_target)} this week` : `${h.rate_30}%`}`).join(' · ')}</p>` : ''}
      <p class="muted small">Numbers in brackets: compared with the 30 days before. Built from your own records on this ${web() ? 'browser' : 'computer'}.</p></div></section>
    <section aria-label="Goals"><h3 class="set-h">Goals</h3><div class="card">
      ${goals.length ? goals.map((g) => `<p class="small">${esc(g.title)} · ${g.progress_pct}%${g.target_date ? ` · target ${esc(g.target_date)}` : ''}</p>`).join('') : '<p class="small muted">No active goals.</p>'}
      <p class="small">${m.goals.active} active${m.goals.overdue ? ` · ${m.goals.overdue} past the target date` : ''}${m.goals.avg_progress !== null ? ` · average progress ${m.goals.avg_progress}%` : ''}</p></div></section>
    <section aria-label="Skills"><h3 class="set-h">Skills</h3><div class="card">
      ${o.skills.rated ? `<p class="small">Overall ${o.skills.overall} · ${o.skills.rated} skill${o.skills.rated === 1 ? '' : 's'} with practice</p>
        ${o.skills.strongest?.length ? `<p class="small">Strongest: ${o.skills.strongest.map(esc).join(', ')}</p>` : ''}${o.skills.focus?.length ? `<p class="small">Focus next: ${o.skills.focus.map(esc).join(', ')}</p>` : ''}`
        : '<p class="small muted">No practice recorded yet. Study lessons and quizzes build your skills.</p>'}
      <button type="button" class="btn btn-ghost btn-sm" data-go="skills">My skills</button></div></section>
    <section aria-label="Research"><h3 class="set-h">Research</h3><div class="card">
      <p class="small">${o.research.notebooks} notebook${o.research.notebooks === 1 ? '' : 's'}${o.research.recent.length ? `: ${o.research.recent.map((r) => `${esc(r.title)} (${r.sources} source${r.sources === 1 ? '' : 's'})`).join(', ')}` : ''}</p>
      <button type="button" class="btn btn-ghost btn-sm" data-go="research">Research</button></div></section>
    <section aria-label="Connections"><h3 class="set-h">Connections</h3><div class="card" id="osConn">
      <p class="small">Your knowledge graph: how your chats, memories, lessons, research and goals${web() ? '' : ', projects and documents'} connect.
        Links the app records (a chat in a project) are shown apart from suggestions (shared words), and you can confirm, hide or add links.</p>
      <button type="button" class="btn btn-ghost btn-sm" data-conn>Explore connections</button></div></section>
    <section aria-label="Abhi actions"><h3 class="set-h">Abhi actions</h3><div class="card">
      <p class="small">${o.actions.permission ? `On · ${o.actions.enabled} action type${o.actions.enabled === 1 ? '' : 's'} switched on${o.actions.suggest ? ' · AI suggestions on' : ''}` : 'Off (nothing is ever proposed)'}</p>
      <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-go="actions">Abhi actions</button><button type="button" class="btn btn-ghost btn-sm" data-go="voicefirst">Voice-first mode</button></div></div></section>`;
}
/* ---------- 8.5 connections, 9.2 Phase 3 knowledge graph explorer ---------- */
const KIND = { conversation: 'Chat', memory: 'Memory', lesson: 'Lesson', story: 'Story', project: 'Project', document: 'Document', research: 'Research',
  goal: 'Goal', note: 'Note', task: 'To-do', transcript: 'Transcript' };   // 9.9 dev.4
const LINK_KIND = { yours: 'Added by you', recorded: 'Recorded', confirmed: 'Confirmed by you', suggested: 'Suggested' };
/* 8.9 "Hide this link" lived here (browser storage); 9.2 corrections take over and move those hidden links in once */
const HIDDEN_KEY = 'abhify.connections.hidden.v1';
const GRAPH_KEY = 'abhify.graph.corrections.v1';                     // 9.2: your graph corrections in this browser
const MOVED_KEY = 'abhify.graph.hidden-moved.v1';                    // 9.2 Windows: the 8.9 hidden links were sent to this computer
const DAY_MS = 86_400_000;
const RANGES = { any: null, week: 7, month: 30, year: 365 };
const gs = { q: '', kinds: new Set(), range: 'any', focus: null, view: 'list', res: null, items: null, linking: false, showHidden: false };

async function moveHiddenOnce() {                                    // Windows: the links hidden in 8.9 were kept in this browser
  if (web() || store.json(MOVED_KEY, false)) return;
  const old = store.json(HIDDEN_KEY, []) || [];
  if (old.length) await O.correct({ op: 'import_hidden', keys: old.slice(-500) });
  store.setJson(MOVED_KEY, true);
}
const PREFIX = /^(Project|Goal|Research|To-do|Memory): /;
const itemTitle = (id) => { const x = gs.res?.items?.[id] || gs.items?.find((it) => it.id === id) || {}; return String(x.title || id).replace(PREFIX, '').slice(0, 60); };
const itemKind = (id) => (gs.res?.items?.[id] || gs.items?.find((it) => it.id === id) || {}).kind || id.split(':')[0];
function itemBtn(id) {
  const x = gs.res.items[id] || {};
  return `<span class="conn-end"><button type="button" class="btn btn-ghost btn-sm conn-item" data-open="${esc(x.kind || '')}" data-ref="${esc(x.ref ?? '')}" title="Open">
      <span class="muted">${esc(KIND[x.kind] || x.kind || '')}</span> ${esc(itemTitle(id))}</button>
    <button type="button" class="mini-btn" data-focus="${esc(id)}" aria-label="Show what is related to ${esc(itemTitle(id))}" title="Related to this">◎</button></span>`;
}
function linkActions(l) {
  const ab = `data-a="${esc(l.a)}" data-b="${esc(l.b)}"`;
  if (l.kind === 'yours') return `<button type="button" class="btn btn-ghost btn-sm" data-gop="remove" ${ab}>Remove</button>`;
  return (l.kind === 'suggested' ? `<button type="button" class="btn btn-ghost btn-sm" data-gop="confirm" ${ab}>Confirm</button>` : '')
    + (l.kind === 'confirmed' ? `<button type="button" class="btn btn-ghost btn-sm" data-gop="unconfirm" ${ab}>Undo confirm</button>` : '')
    + `<button type="button" class="btn btn-ghost btn-sm" data-gop="hide" ${ab} title="Hide this link (not useful)">Hide</button>`;
}
/** 9.2: a simple map with no library: the focused item in the middle (or the best-connected items on a circle). Pure SVG. */
function mapSvg(r) {
  const ids = Object.keys(r.items); if (!ids.length) return '';
  const deg = {}; for (const l of r.links) { deg[l.a] = (deg[l.a] || 0) + 1; deg[l.b] = (deg[l.b] || 0) + 1; }
  const order = ids.sort((x, y) => (deg[y] || 0) - (deg[x] || 0) || (x < y ? -1 : 1)).slice(0, 30);
  const W = 640, H = 420, cx = W / 2, cy = H / 2, pos = {};
  const ring = gs.focus && order.includes(gs.focus) ? order.filter((x) => x !== gs.focus) : order;
  if (gs.focus && order.includes(gs.focus)) pos[gs.focus] = [cx, cy];
  ring.forEach((id, k) => { const t = (2 * Math.PI * k) / Math.max(1, ring.length) - Math.PI / 2; pos[id] = [cx + 250 * Math.cos(t), cy + 170 * Math.sin(t)]; });
  const edges = r.links.filter((l) => pos[l.a] && pos[l.b]).map((l) => `<line x1="${pos[l.a][0].toFixed(1)}" y1="${pos[l.a][1].toFixed(1)}" x2="${pos[l.b][0].toFixed(1)}" y2="${pos[l.b][1].toFixed(1)}"
      class="g-edge g-${l.kind}"><title>${esc(LINK_KIND[l.kind])}: ${esc(l.reason)}</title></line>`).join('');
  const nodes = Object.entries(pos).map(([id, [x, y]]) => `<g class="g-node${id === gs.focus ? ' g-focus' : ''}" tabindex="0" role="button" data-focus="${esc(id)}"
      aria-label="${esc(KIND[itemKind(id)] || '')} ${esc(itemTitle(id))}: show what is related" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})">
      <circle r="${id === gs.focus ? 11 : 7}"></circle><text y="22" text-anchor="middle">${esc(itemTitle(id).slice(0, 22))}</text></g>`).join('');
  return `<svg class="g-map" viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of ${r.links.length} links">${edges}${nodes}</svg>
    <p class="muted small">Solid lines: recorded, added or confirmed by you. Dashed: suggestions from shared words. Select a point to see what is related to it.</p>`;
}
function hiddenHtml() {
  const h = gs.res.corrections.hidden;
  if (!h.length) return '<p class="muted small">Nothing hidden.</p>';
  return `<ul class="conn-list">${h.map((k) => { const i = k.indexOf('|'), a = k.slice(0, i), b = k.slice(i + 1);
    return `<li><span>${esc(itemTitle(a))} ↔ ${esc(itemTitle(b))}</span><button type="button" class="btn btn-ghost btn-sm" data-gop="unhide" data-a="${esc(a)}" data-b="${esc(b)}">Show again</button></li>`; }).join('')}</ul>`;
}
function linkFormHtml() {
  const opts = (gs.items || []).map((it) => `<option value="${esc(it.id)}">${esc(KIND[it.kind] || it.kind)}: ${esc(String(it.title || '').replace(PREFIX, '').slice(0, 60))}</option>`).join('');
  return `<form class="g-link-form" id="gLinkForm"><label class="small">First item <select class="select" id="gLinkA" required>${opts}</select></label>
    <label class="small">Second item <select class="select" id="gLinkB" required>${opts}</select></label>
    <label class="small">Why (optional) <input class="input" id="gLinkNote" maxlength="200" placeholder="e.g. same client"></label>
    <div class="row-tight"><button type="submit" class="btn btn-primary btn-sm">Link them</button><button type="button" class="btn btn-ghost btn-sm" data-glink="cancel">Cancel</button></div></form>`;
}
function graphHtml() {
  const r = gs.res, src = r.sources || {};
  const chips = Object.keys(KIND).filter((k) => src[k]).map((k) => `<button type="button" class="chip" data-gkind="${k}" aria-pressed="${gs.kinds.has(k)}">${KIND[k]} (${src[k]})</button>`).join('');
  const bar = `<div class="g-bar"><input type="search" class="input grow" id="gQ" placeholder="Search links by topic or title" value="${esc(gs.q)}" aria-label="Search links">
      <select class="select" id="gRange" aria-label="Date"><option value="any">Any time</option><option value="week">Last 7 days</option><option value="month">Last 30 days</option><option value="year">Last 12 months</option></select>
      <div class="row-tight" role="group" aria-label="View"><button type="button" class="chip" data-gview="list" aria-pressed="${gs.view === 'list'}">List</button><button type="button" class="chip" data-gview="map" aria-pressed="${gs.view === 'map'}">Map</button></div></div>
    <div class="row-tight g-kinds" role="group" aria-label="Filter by source">${chips}</div>
    ${gs.focus ? `<p class="small g-focus-bar">Related to <b>${esc(itemTitle(gs.focus))}</b> <button type="button" class="btn btn-ghost btn-sm" data-focus="">Show all</button></p>` : ''}
    <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-glink="open">Link two items…</button>
      <button type="button" class="btn btn-ghost btn-sm" data-ghidden>${gs.showHidden ? 'Hide the hidden list' : `Hidden links (${r.corrections.hidden.length})`}</button></div>
    ${gs.linking ? linkFormHtml() : ''}${gs.showHidden ? hiddenHtml() : ''}`;
  if (!r.links.length) return `${bar}<p class="small muted">No links${gs.q || gs.kinds.size || gs.range !== 'any' || gs.focus ? ' match this search or filter' : ` yet (${r.scanned} item${r.scanned === 1 ? '' : 's'} checked)`}. Suggestions appear when two items share at least two distinctive words.</p>`;
  const list = `<ul class="conn-list">${r.links.map((l) => `<li>${itemBtn(l.a)}<span aria-hidden="true">↔</span>${itemBtn(l.b)}
      <span class="badge g-badge g-${l.kind}">${LINK_KIND[l.kind]}</span>${linkActions(l)}
      <p class="muted small">${esc(l.reason)}</p></li>`).join('')}</ul>`;
  return `${bar}${gs.view === 'map' ? mapSvg(r) : list}
    <p class="muted small">${r.links.length}${r.total > r.links.length ? ` of ${r.total}` : ''} link${r.total === 1 ? '' : 's'} from ${r.scanned} items${r.pruned ? ` · ${r.pruned} correction${r.pruned === 1 ? '' : 's'} removed because the item was deleted` : ''}.
      Built on this ${web() ? 'device' : 'computer'}; suggestions are guesses from shared words. Nothing is sent anywhere.</p>`;
}
async function loadConnections() {
  const box = $('#osConn'); if (!box) return;
  if (!gs.res) box.innerHTML = stateHtml('loading', 'Finding connections…');
  try {
    await moveHiddenOnce();
    const days = RANGES[gs.range];
    gs.res = await O.graph({ q: gs.q, kinds: [...gs.kinds], since: days ? Date.now() - days * DAY_MS : null, focus: gs.focus });
    const had = document.activeElement?.id;
    box.innerHTML = graphHtml();
    const rg = $('#gRange'); if (rg) rg.value = gs.range;
    if (had === 'gQ') { const q = $('#gQ'); q?.focus(); q?.setSelectionRange(q.value.length, q.value.length); }
  } catch (e) { box.innerHTML = stateHtml('error', "Couldn't find connections", errText(e)); }
}
let qTimer = 0;
async function graphClick(ev) {
  const f = ev.target.closest('[data-focus]'); if (f) { gs.focus = f.dataset.focus || null; loadConnections(); return true; }
  const k = ev.target.closest('[data-gkind]'); if (k) { const v = k.dataset.gkind; gs.kinds.has(v) ? gs.kinds.delete(v) : gs.kinds.add(v); loadConnections(); return true; }
  const v = ev.target.closest('[data-gview]'); if (v) { gs.view = v.dataset.gview; loadConnections(); return true; }
  if (ev.target.closest('[data-ghidden]')) { gs.showHidden = !gs.showHidden; if (gs.showHidden && !gs.items) gs.items = await O.graphItems().catch(() => []); loadConnections(); return true; }
  const lk = ev.target.closest('[data-glink]');
  if (lk) { gs.linking = lk.dataset.glink === 'open'; if (gs.linking && !gs.items) gs.items = await O.graphItems().catch(() => []); loadConnections(); return true; }
  const op = ev.target.closest('[data-gop]');
  if (op) {
    try {
      await O.correct({ op: op.dataset.gop, a: op.dataset.a, b: op.dataset.b });
      toast({ confirm: 'Confirmed.', unconfirm: 'Back to a suggestion.', hide: "Hidden. It won't be shown again.", unhide: 'Shown again.', remove: 'Your link was removed.' }[op.dataset.gop] || 'Saved.');
      loadConnections();
    } catch (e) { toast(errText(e)); }
    return true;
  }
  return false;
}
function graphWire(box) {
  box.addEventListener('input', (e) => { if (e.target.id === 'gQ') { clearTimeout(qTimer); qTimer = setTimeout(() => { gs.q = e.target.value; loadConnections(); }, 300); } });
  box.addEventListener('change', (e) => { if (e.target.id === 'gRange') { gs.range = e.target.value; loadConnections(); } });
  box.addEventListener('keydown', (e) => { const n = e.target.closest?.('.g-node'); if (n && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); gs.focus = n.dataset.focus; loadConnections(); } });
  box.addEventListener('submit', async (e) => {
    if (e.target.id !== 'gLinkForm') return;
    e.preventDefault();
    try {
      await O.correct({ op: 'add', a: $('#gLinkA').value, b: $('#gLinkB').value, note: $('#gLinkNote').value.trim() });
      gs.linking = false; toast('Linked.'); loadConnections();
    } catch (err) { toast(errText(err)); }
  });
}
function openItem(kind, ref) {
  closeSheet('osSheet');
  const go = { conversation: () => openConversation(web() ? null : ref), memory: () => openMemory(), lesson: () => switchTab('study'), story: () => switchTab('study'),
    project: async () => { await openProjects(); showProject(ref); }, document: () => $('#openKnowledge')?.click(), research: () => window.openResearch?.(),
    goal: () => window.openGoals?.(), transcript: () => window.openTranscripts?.(ref) }[kind];
  go?.();
}
async function load() {
  const box = $('#osBody');
  box.innerHTML = stateHtml('loading', 'Building your overview…');
  try { box.innerHTML = render(await O.overview()); } catch (e) { box.innerHTML = stateHtml('error', "Couldn't build the overview", errText(e)); }
}
async function click(ev) {
  if (ev.target.closest('[data-conn]')) { gs.res = null; loadConnections(); return; }
  if (ev.target.closest('#osConn') && await graphClick(ev)) return;
  const o = ev.target.closest('[data-open]'); if (o) { openItem(o.dataset.open, o.dataset.ref); return; }
  const b = ev.target.closest('[data-go]'); if (!b) return;
  closeSheet('osSheet');
  const go = { goals: () => window.openGoals?.(), focus: () => window.openFocus?.(), calendar: () => window.openCalendar?.(), skills: () => window.openSkills?.(),
    research: () => window.openResearch?.(), actions: () => window.openActions?.(), voicefirst: () => window.startVoiceFirst?.() }[b.dataset.go];
  go?.();
}
let wired = false;
/** 10.0 dev.2 (D3): Home's Review section: the monthly review's highlights and numbers, with the full overview one tap away.
 *  Pure (tested): the HTML for an overview object. */
export function homeReviewHtml(o) {
  const m = o?.monthly; if (!m) return '';
  const lt = m.learning?.this || {}, hi = (m.highlights || []).slice(0, 3);
  return `<div class="card-head"><h3 class="set-h">Your review <span class="muted small">${esc(m.from)} – ${esc(m.to)}</span></h3></div>
    ${hi.length ? `<ul>${hi.map((h) => `<li class="small">${esc(h)}</li>`).join('')}</ul>` : '<p class="small muted">Nothing to review yet this month.</p>'}
    <p class="small">${n(lt.active_days)} study days · ${n(lt.lessons)} lessons · ${n(m.focus?.this?.minutes)} focus minutes · ${n(m.goals?.done_recent)} goals completed</p>
    <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-review="open">Open the full review</button></div>`;
}
let reviewAt = 0;
export async function renderHomeReview(force = false) {
  const box = document.getElementById('homeReview'); if (!box || box.classList.contains('user-hidden')) return;
  if (!force && Date.now() - reviewAt < 300000 && box.innerHTML) return;          // at most every 5 minutes
  reviewAt = Date.now();
  try {
    const html = homeReviewHtml(await O.overview());
    box.innerHTML = html; box.classList.toggle('hidden', !html);
    if (!box.dataset.wired) { box.dataset.wired = '1'; box.addEventListener('click', (e) => { if (e.target.closest('[data-review=open]')) openOverview(); }); }
  } catch { box.classList.add('hidden'); }
}

export async function openOverview() {
  closePages(); openSheet('osSheet');
  if (!wired) {
    wired = true;
    $('#osBody').addEventListener('click', click);
    graphWire($('#osBody'));                                             // 9.2 explorer inputs
    $('#osClose').addEventListener('click', () => closeSheet('osSheet'));
    $('#osRefresh').addEventListener('click', load);
  }
  $('#osWhere').textContent = web() ? 'Built from what is stored in this browser on this device. Nothing is sent anywhere.' : 'Built from what is stored on this computer. Nothing is sent anywhere.';
  load();
}

/* ---------- 8.0 Home: shortcuts to existing features (icons taken from the sidebar/tabs, so they always match) ---------- */
// 8.2: the one row of launch buttons on Home (the hero chips and header chips that repeated them are gone). Every page can
// be pinned here (Customize Home > Shortcuts); the default is 8. Icons come from the sidebar/launcher/tabs so they always match.
const SHORTCUTS = [
  ['chat', 'New chat', '.tab[data-tab="chat"] svg', () => { window.newChat?.(); window.switchTab('chat'); }],
  ['study', 'Study', '.tab[data-tab="study"] svg', () => window.switchTab('study')],
  ['documents', 'Knowledge', '.side-go[data-go="documents"] svg'], ['tasks', 'AI tasks', '.side-go[data-go="tasks"] svg'],
  ['focus', 'Focus', '.side-go[data-go="focus"] svg'], ['calendar', 'Calendar', '.side-go[data-go="calendar"] svg'],
  ['news', 'News', '.tab[data-tab="news"] svg', () => window.switchTab('news')], ['actions', 'Abhi actions', '.side-go[data-go="actions"] svg'],
  ['overview', 'Overview', '.side-go[data-go="overview"] svg'], ['voicefirst', 'Voice-first', '.side-go[data-go="voicefirst"] svg'],
  ['projects', 'Projects', '.side-go[data-go="projects"] svg'], ['goals', 'Goals & habits', '.side-go[data-go="goals"] svg'],
  ['skills', 'Skills & jobs', '.side-go[data-go="skills"] svg'], ['research', 'Research', '.side-go[data-go="research"] svg'],
  ['memory', 'Memory', '.launch-item[data-go="memory"] svg'], ['models', 'AI models', '.side-go[data-go="models"] svg'],
  ['interview', 'Question Bank', '.launch-item[data-go="interview"] svg'], ['mcq', 'MCQs', '.launch-item[data-go="mcq"] svg'],
];
export const SHORTCUT_CHOICES = SHORTCUTS.map(([k, label]) => [k, label]);
export const DEFAULT_SHORTCUTS = ['chat', 'study', 'documents', 'tasks', 'focus', 'calendar', 'news', 'voicefirst'];
const SC_KEY = 'abhify_home_shortcuts';
export function pinnedShortcuts() {
  const v = store.json(SC_KEY, null);
  const keys = Array.isArray(v) ? v.filter((k) => SHORTCUTS.some((s) => s[0] === k)) : [];
  return keys.length ? keys : DEFAULT_SHORTCUTS.slice();
}
export function setPinnedShortcuts(keys) { store.setJson(SC_KEY, keys); renderShortcuts(true); }
export function renderShortcuts(force = false) {
  const box = document.getElementById('homeShortcuts');
  if (!box || (box.dataset.ready && !force)) return;
  box.innerHTML = pinnedShortcuts().map((k) => SHORTCUTS.find((s) => s[0] === k)).map(([k, label, sel]) => {
    const svg = document.querySelector(sel)?.outerHTML || '';
    return `<button type="button" class="home-sc" data-sc="${k}">${svg}<span>${esc(label)}</span></button>`;
  }).join('');
  if (!box.dataset.ready) box.addEventListener('click', (e) => {
    const b = e.target.closest('[data-sc]'); if (!b) return;
    const sc = SHORTCUTS.find((s) => s[0] === b.dataset.sc);
    if (sc[3]) sc[3](); else window.launchTo?.(sc[0]);
  });
  box.dataset.ready = '1';
}

/* ---------- 8.0 Home: a better AI model for THIS device (Part 9) ----------
   Windows: /setup/recommendation (the hardware advisor's verified catalog and fit rules). Web: the browser's own report
   (WebGPU, memory, storage) and the on-device catalog. Shown only for a genuinely compatible, not-installed, better model;
   Dismiss and Remind me later (7 days) are remembered on this device; after it has been seen once it stays quiet for a day
   unless opened again. Install always asks first and never changes the current model. */
const REC_KEY = 'abhify.modelrec.v1';
const recState = () => { const d = store.json(REC_KEY, null); return d && typeof d === 'object' ? { dismissed: [], later: {}, seen: {}, ...d } : { dismissed: [], later: {}, seen: {} }; };
export function recVisible(name, st = recState(), now = Date.now(), session = false) {
  if (!name || st.dismissed.includes(name)) return false;
  if ((st.later[name] || 0) > now) return false;
  return session || !st.seen[name] || now - st.seen[name] > 86400000;
}
async function webRecommendation() {
  const od = await onDevice();
  const cap = await od.capabilities();
  const pick = od.chooseModel(cap);
  if (!pick.ok) return null;
  const ids = Object.keys(od.MODELS);
  const have = [];
  for (const id of ids) { try { if (await od.isDownloaded(id)) have.push(id); } catch { /* unknown: not counted */ } }
  if (!have.length || have.includes(pick.modelId)) return null;                     // nothing set up yet, or already the best fit
  if (od.MODELS[pick.modelId].memoryMB <= Math.max(...have.map((id) => od.MODELS[id].memoryMB))) return null;   // not an upgrade
  return { name: pick.label, id: pick.modelId, download_gb: +(pick.downloadMB / 1000).toFixed(2), compatibility: 'compatible',
    execution: 'In this browser · WebGPU', benefit: pick.note, current: have.map((id) => od.MODELS[id].label).join(', '), web: true };
}
export async function renderModelRec() {
  const box = document.getElementById('homeModelRec'); if (!box) return;
  let rec = null;
  try { rec = web() ? await webRecommendation() : (state.online && !state.remote ? (await api('/setup/recommendation', { timeout: 15000 })).recommendation : null); }
  catch { rec = null; }
  const session = sessionStorage?.getItem?.('abhify.modelrec.session') === rec?.name;
  if (!rec || !recVisible(rec.name, recState(), Date.now(), session)) { box.classList.add('hidden'); return; }
  const st = recState(); st.seen[rec.name] = st.seen[rec.name] && !session ? st.seen[rec.name] : Date.now(); store.setJson(REC_KEY, st);
  try { sessionStorage.setItem('abhify.modelrec.session', rec.name); } catch { /* storage blocked */ }
  box.innerHTML = `<div class="rec-head"><b>A better AI model is available for your device</b><span class="tag ok">Compatible</span></div>
    <p class="small">Your ${web() ? 'browser and device support' : 'computer supports'} this model. Nothing is downloaded or changed until you choose.</p>
    <dl class="rec-facts"><dt>Model</dt><dd>${esc(rec.name)}</dd><dt>Download</dt><dd>about ${esc(rec.download_gb)} GB</dd>
      <dt>Benefit</dt><dd>${esc(rec.benefit || rec.use || '')}</dd><dt>Runs</dt><dd>${esc(rec.execution)}</dd><dt>Current</dt><dd>${esc(rec.current || 'default')}</dd>
      ${rec.license ? `<dt>Licence</dt><dd>${esc(rec.license)}</dd>` : ''}</dl>
    <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-rec="details">View details</button>
      <button type="button" class="btn btn-primary btn-sm" data-rec="install">Install model</button>
      <button type="button" class="btn btn-ghost btn-sm" data-rec="later">Remind me later</button>
      <button type="button" class="btn btn-ghost btn-sm" data-rec="dismiss">Dismiss</button></div>`;
  box.classList.remove('hidden');
  box.onclick = async (e) => {
    const b = e.target.closest('[data-rec]'); if (!b) return;
    const s = recState();
    if (b.dataset.rec === 'dismiss') { s.dismissed.push(rec.name); store.setJson(REC_KEY, s); box.classList.add('hidden'); return; }
    if (b.dataset.rec === 'later') { s.later[rec.name] = Date.now() + 7 * 86400000; store.setJson(REC_KEY, s); box.classList.add('hidden'); toast('Okay, I\'ll remind you in a week.'); return; }
    if (b.dataset.rec === 'details') { if (web()) window.openSettings?.(); else window.openModelLib?.(); return; }
    if (b.dataset.rec === 'install') {
      if (web()) { toast('Choose the model in Settings → Where the AI runs. It downloads only after you confirm there.'); window.openSettings?.(); return; }
      if (!confirm(`Download ${rec.name} (about ${rec.download_gb} GB) with Ollama on this computer?\n\nYour current model stays the default until you choose another.`)) return;
      try { await api('/setup/models/pull', { method: 'POST', body: { model: rec.name, confirm: true } }); toast(`Downloading ${rec.name}. Progress is shown in AI Models.`); window.openModelLib?.(); }
      catch (err) { toast(`Not started: ${errText(err)}`, 7000); }
    }
  };
}

/* Test hooks (the Node harness): the Web app's local engine only. */
export const _local = local;
