/* 7.5 Personal Intelligence Hub: the Home "Today with Abhi" section (agenda, focus, goals, today's habits), the Goals & habits
   page (goals with milestones and read-only links, habits with check-ins and streaks) and the Web app's briefing.
   Windows: the local backend (/hub/today, /goals…, /habits…; files data/goals.json and data/habits.json on this computer).
   Web app: the same rules (hub-core.js) in this browser's storage only. Nothing is synced or sent anywhere.
   Uses app.js globals ($, $$, esc, api, toast, openSheet, closeSheet, closePages, store, stateHtml, PLATFORM, consentMod,
   onDevice). Loaded on first use. */
import * as hc from './hub-core.js';
import * as fc from './focus-core.js';
import { _local as prod } from './productivity-ui.js';
import { cleanRemind, cleanPriorities } from './os-core.js';

const GOALS_KEY = 'abhify.goals.v1', HABITS_KEY = 'abhify.habits.v1', PRIO_KEY = 'abhify.priorities.v1';   // 8.3
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const offsetMin = () => -new Date().getTimezoneOffset();
const todayDay = () => hc.today(Date.now(), offsetMin());
const rid = (p) => p + (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)).replace(/-/g, '').slice(0, 10);
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));

/* ---------- the Web app's local store: the same shapes the backend returns ---------- */
const local = {
  priorities() {                                             // 8.3: a new day starts empty
    const day = hc.isoOf(todayDay()), d = store.json(PRIO_KEY, null);
    let items = d && d.day === day && Array.isArray(d.items) ? d.items : [];
    try { items = cleanPriorities(items); } catch { items = cleanPriorities((items || []).slice(0, 3)); }
    return { day, items };
  },
  setPriorities(items) { const day = hc.isoOf(todayDay()), clean = cleanPriorities(items); store.setJson(PRIO_KEY, { schema: 1, day, items: clean }); return { day, items: clean }; },
  goalsData() { const d = store.json(GOALS_KEY, null); return d && Array.isArray(d.goals) ? d : { schema: 1, goals: [] }; },
  habitsData() { const d = store.json(HABITS_KEY, null); return d && Array.isArray(d.habits) ? d : { schema: 1, habits: [] }; },
  goals() { return this.goalsData().goals.map((g) => ({ ...g, progress_pct: hc.goalProgress(g) })); },
  saveGoal(body, id = null) {
    const d = this.goalsData(), now = Date.now(), old = id ? d.goals.find((g) => g.id === id) : null;
    if (id && !old) throw new Error('Goal not found');
    if (!old && d.goals.length >= 200) throw new Error('Up to 200 goals.');
    const g = { ...(old || { id: rid('g-'), created_at: now, status: 'active', milestones: [], links: [], progress: 0 }) };
    for (const k of ['title', 'why', 'target_date', 'status', 'progress']) if (body[k] !== undefined && body[k] !== null) g[k] = body[k];
    if ('target_date' in body && !body.target_date) g.target_date = null;
    if (Array.isArray(body.milestones)) g.milestones = body.milestones.slice(0, 50).map((m) => ({ id: String(m.id || rid('m-')).slice(0, 20), title: String(m.title || '').trim().slice(0, 120), done: !!m.done })).filter((m) => m.title);
    if (Array.isArray(body.links)) g.links = body.links.slice(0, 10).map((l) => ({ kind: l.kind, ref: String(l.ref || '').slice(0, 80), label: String(l.label || '').trim().slice(0, 160) }));
    g.progress = Math.max(0, Math.min(100, Math.trunc(Number(g.progress) || 0)));
    const v = { ...hc.validateGoal(g), updated_at: now };
    d.goals = old ? d.goals.map((x) => (x.id === v.id ? v : x)) : [...d.goals, v];
    store.setJson(GOALS_KEY, d); return { ...v, progress_pct: hc.goalProgress(v) };
  },
  deleteGoal(id) { const d = this.goalsData(), n = d.goals.length; d.goals = d.goals.filter((g) => g.id !== id); store.setJson(GOALS_KEY, d); return n !== d.goals.length; },
  habits() { const t = todayDay(); return this.habitsData().habits.map((h) => ({ ...h, stats: hc.habitStats(h, t) })); },
  saveHabit(body, id = null) {
    const d = this.habitsData(), now = Date.now(), old = id ? d.habits.find((h) => h.id === id) : null;
    if (id && !old) throw new Error('Habit not found');
    if (!old && d.habits.length >= 100) throw new Error('Up to 100 habits.');
    const h = { ...(old || { id: rid('h-'), created: hc.isoOf(todayDay()), created_at: now, checkins: [], archived: false }) };
    for (const k of ['title', 'schedule', 'archived']) if (body[k] !== undefined && body[k] !== null) h[k] = body[k];
    h.archived = !!h.archived;
    if (body.remind !== undefined) h.remind = cleanRemind(body.remind);          // 8.0: optional reminder time ("HH:MM"; null clears it)
    const v = { ...hc.validateHabit(h), updated_at: now };
    d.habits = old ? d.habits.map((x) => (x.id === v.id ? v : x)) : [...d.habits, v];
    store.setJson(HABITS_KEY, d); return { ...v, stats: hc.habitStats(v, todayDay()) };
  },
  check(id, day = null) {
    const d = this.habitsData(), h = d.habits.find((x) => x.id === id); if (!h) throw new Error('Habit not found');
    const t = todayDay(); h.checkins = hc.toggle(h.checkins || [], day || hc.isoOf(t), t).slice(-3660); h.updated_at = Date.now();
    store.setJson(HABITS_KEY, d); return { ...h, stats: hc.habitStats(h, t) };
  },
  deleteHabit(id) { const d = this.habitsData(), n = d.habits.length; d.habits = d.habits.filter((h) => h.id !== id); store.setJson(HABITS_KEY, d); return n !== d.habits.length; },
  async study() {                                   // this browser's Study courses that are not finished, most recently active first
    let sd; try { sd = JSON.parse(localStorage.getItem('abhify.study.v1') || '{}'); } catch { return []; }
    const t = hc.isoOf(todayDay()), rows = [];
    let sc = null; try { sc = await import('./study-core.js'); } catch { /* streaks left out */ }
    for (const c of Object.values(sd.courses || {})) {
      const total = (c.modules || []).reduce((n, m) => n + (m.lessons || []).length, 0), done = (c.done || []).length;
      if (!total || done >= total) continue;                                // track courses keep their outline in the app files
      const active = [...new Set([...Object.keys(c.days || {}), ...(c.history || []).filter((h) => h.at).map((h) => hc.isoOf(hc.today(h.at, offsetMin())))])].sort();
      rows.push({ title: String(c.title || 'Course'), done, total, streak: sc && active.length ? sc.streak(active, t) : 0, _last: active[active.length - 1] || '' });
    }
    rows.sort((a, b) => (b._last > a._last ? 1 : b._last < a._last ? -1 : b.title.toLowerCase() > a.title.toLowerCase() ? 1 : -1));
    return rows.map(({ _last, ...r }) => r);
  },
  async memories() {                                // null unless the memories permission is granted (read now)
    try { if (!(await consentMod()).allows('assistant.memories.local')) return null;
      return ((await (await onDevice()).local.memories()) || []).filter((m) => m.category === 'goal' && !(m.expires_at && m.expires_at < Date.now())).map((m) => ({ text: m.content })); } catch { return null; }
  },
  focusStats() {                                    // read-only: nothing is written while the Hub is built
    const d = prod.focusData(), now = Date.now(), cur = d.current ? fc.settle(d.current, now) : null;
    return fc.stats([...d.history, ...(cur && cur.state === 'completed' ? [cur] : [])], now, offsetMin());
  },
  async inputs() {
    return { now: Date.now(), offset_min: offsetMin(), events: prod.cal().events, focus: this.focusStats(), goals: this.goalsData().goals,
      habits: this.habitsData().habits, study: await this.study(), memories: await this.memories() };
  },
  async today() {
    const inp = await this.inputs(), t = hc.today(inp.now, inp.offset_min);
    const active = inp.goals.filter((g) => (g.status || 'active') === 'active')
      .sort((a, b) => ((a.target_date || '9999-12-31') < (b.target_date || '9999-12-31') ? -1 : (a.target_date || '9999-12-31') > (b.target_date || '9999-12-31') ? 1 : a.title.toLowerCase() < b.title.toLowerCase() ? -1 : 1));
    return { today: hc.isoOf(t), agenda: hc.agenda(inp.events, inp.now, inp.offset_min), focus: inp.focus,
      goals: active.slice(0, 3).map((g) => ({ id: g.id, title: g.title, target_date: g.target_date || null, progress_pct: hc.goalProgress(g) })), goals_active: active.length,
      habits: inp.habits.filter((h) => !h.archived).map((h) => ({ id: h.id, title: h.title, schedule: h.schedule, stats: hc.habitStats(h, t) })) };
  },
  async briefing() { const s = hc.sections(await this.inputs()); return { kind: 'now', sections: s, empty: !s.length }; },
  links() {                                         // read-only link targets: this browser's Study courses
    try { return Object.values(JSON.parse(localStorage.getItem('abhify.study.v1') || '{}').courses || {}).slice(0, 30)
      .map((c) => ({ kind: 'study_course', ref: c.id, label: String(c.title || 'Course').slice(0, 160) })); } catch { return []; }
  },
  async goalMemories() { try { return ((await (await onDevice()).local.memories()) || []).filter((m) => m.category === 'goal').map((m) => ({ id: m.id, content: m.content })); } catch { return []; } },
  async fromMemory(m) { return this.saveGoal({ title: String(m.content).replace(/\s+/g, ' ').trim().slice(0, 120), why: 'From a saved memory',
    links: [{ kind: 'text', ref: `memory:${m.id}`, label: String(m.content).slice(0, 160) }] }); },
};

/* ---------- one adapter: the backend on Windows, the local store in the Web app ---------- */
const o = () => `offset=${offsetMin()}`;
const H = {
  today: () => (web() ? local.today() : api(`/hub/today?${o()}`, { timeout: 8000 })),
  priorities: () => (web() ? local.priorities() : api(`/hub/priorities?${o()}`, { timeout: 8000 })),                                   // 8.3
  setPriorities: (items) => (web() ? local.setPriorities(items) : api(`/hub/priorities?${o()}`, { method: 'PUT', body: { items } })),
  goals: async () => (web() ? local.goals() : (await api('/goals')).goals),
  saveGoal: (body, id) => (web() ? local.saveGoal(body, id) : api(id ? `/goals/${encodeURIComponent(id)}` : '/goals', { method: id ? 'PATCH' : 'POST', body })),
  deleteGoal: (id) => (web() ? local.deleteGoal(id) : api(`/goals/${encodeURIComponent(id)}`, { method: 'DELETE' })),
  habits: async () => (web() ? local.habits() : (await api(`/habits?${o()}`)).habits),
  saveHabit: (body, id) => (web() ? local.saveHabit(body, id) : api(id ? `/habits/${encodeURIComponent(id)}?${o()}` : `/habits?${o()}`, { method: id ? 'PATCH' : 'POST', body })),
  check: (id, day) => (web() ? local.check(id, day) : api(`/habits/${encodeURIComponent(id)}/check?${o()}`, { method: 'POST', body: day ? { day } : {} })),
  deleteHabit: (id) => (web() ? local.deleteHabit(id) : api(`/habits/${encodeURIComponent(id)}`, { method: 'DELETE' })),
  links: async () => (web() ? local.links() : (await api('/hub/links')).links),
  goalMemories: async () => (web() ? local.goalMemories() : ((await api('/memory')).memories || []).filter((m) => m.category === 'goal').map((m) => ({ id: m.id, content: m.content }))),
  fromMemory: (m) => (web() ? local.fromMemory(m) : api(`/goals/from-memory/${encodeURIComponent(m.id)}`, { method: 'POST' })),
};

/* ---------- small views ---------- */
const scheduleText = (s) => (!s || s.type === 'daily' ? 'Every day' : s.type === 'weekly' ? `${s.times} time${s.times === 1 ? '' : 's'} a week` : s.days.map((d) => DAYS[d]).join(', '));
const streakText = (st) => (st.current ? `${st.current}-${st.unit.slice(0, -1)} streak` : 'No streak yet') + (st.best > st.current ? ` · best ${st.best}` : '');
const bar = (v, label) => `<div class="hub-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${v}" aria-label="${esc(label)}"><span style="width:${v}%"></span></div>`;
const checkBtn = (h) => `<button type="button" class="chip hub-check" data-hub-check="${esc(h.id)}" aria-pressed="${h.stats.done_today}" aria-label="${esc(h.title)}, ${h.stats.done_today ? 'done today' : 'not done today'}">${h.stats.done_today ? '✓ ' : ''}${esc(h.title)}</button>`;

/* ---------- Home: Today with Abhi ---------- */
const CHECKIN_KEY = 'abhify.checkin.v1';                              // 8.9: the day the check-in was answered or hidden
const CHECKIN = [['good', '😊 Good', "I'm feeling good today 😊"], ['okay', '😐 Okay', "I'm feeling okay today."], ['low', '😔 A bit low', "I'm feeling a bit low today."]];
export async function renderHub() {
  const box = $('#homeHub'); if (!box) return;
  let s; try { s = await H.today(); } catch (e) { box.innerHTML = `<h3 class="set-h">Today with Abhi</h3>${stateHtml('error', "Couldn't read today's records", errText(e), true)}`; return; }
  const ag = s.agenda.length ? `<ul class="b-list">${s.agenda.slice(0, 5).map((a) => `<li>${a.all_day ? 'All day' : esc(a.start + (a.end ? '–' + a.end : ''))} · ${esc(a.title)}</li>`).join('')}</ul>${s.agenda.length > 5 ? `<small class="muted">+${s.agenda.length - 5} more</small>` : ''}`
    : '<p class="muted small">No events today.</p><button type="button" class="link-btn" data-hub-go="calendar">Import a calendar</button>';
  const f = s.focus;
  const fo = f.week_minutes ? `<p><b>${f.today_minutes} min</b> today · ${f.today_sessions} session${f.today_sessions === 1 ? '' : 's'}</p><small class="muted">Last 7 days: ${f.week_minutes} min</small>`
    : '<p class="muted small">No focus sessions this week.</p><button type="button" class="link-btn" data-hub-go="focus">Start a focus session</button>';
  const go = s.goals.length ? s.goals.map((g) => `<div class="hub-goal"><span>${esc(g.title)} <span class="muted small">· ${g.progress_pct}%${g.target_date ? ` · ${g.target_date < s.today ? 'overdue since' : 'due'} ${esc(g.target_date)}` : ''}</span></span>${bar(g.progress_pct, `${g.title} progress`)}</div>`).join('')
      + (s.goals_active > 3 ? `<small class="muted">+${s.goals_active - 3} more active</small>` : '')
    : '<p class="muted small">No goals yet.</p>';
  const due = s.habits.filter((h) => h.stats.due_today || h.stats.done_today);
  const ha = s.habits.length ? (due.length ? `<div class="chips" role="group" aria-label="Today's habits">${due.map(checkBtn).join('')}</div>` : '<p class="muted small">Nothing due today.</p>')
    : '<p class="muted small">No habits yet.</p>';
  let pr = { items: [] }; try { pr = await H.priorities(); } catch { /* shown empty */ }
  const prio = `<div class="hub-prio" aria-label="Today's top 3 priorities"><span class="b-label">Top 3 today</span>
      ${pr.items.length ? `<div class="chips" role="group">${pr.items.map((p, i) => `<button type="button" class="chip hub-check" data-prio="${i}" aria-pressed="${p.done}">${p.done ? '✓ ' : ''}${esc(p.text)}</button>`).join('')}</div>` : '<p class="muted small">What matters most today? Set up to three priorities.</p>'}
      <button type="button" class="link-btn" data-prio-edit="1">${pr.items.length ? 'Edit' : 'Set priorities'}</button></div>`;
  // 8.9 companion check-in: once a day, "how are you feeling?"; a tap starts a chat (Abhi answers as your companion)
  const ci = store.json(CHECKIN_KEY, null), todayIso = hc.isoOf(todayDay()), hr = new Date().getHours();
  const hello = hr < 12 ? 'Good morning' : hr < 17 ? 'Good afternoon' : 'Good evening';
  const checkin = ci === todayIso ? '' : `<div class="hub-checkin" aria-label="Check-in"><span>${hello}${state.userName ? `, ${esc(state.userName)}` : ''}. How are you feeling today?</span>
      <span class="chips" role="group">${CHECKIN.map(([k, l]) => `<button type="button" class="chip" data-checkin="${k}">${l}</button>`).join('')}
      <button type="button" class="link-btn" data-checkin="hide" aria-label="Hide the check-in for today">Not now</button></span></div>`;
  box.innerHTML = `<div class="card-head"><h3 class="set-h">Today with Abhi</h3><button type="button" class="link-btn" data-hub-go="goals">Goals & habits</button></div>
    ${checkin}${prio}
    <div class="hub-grid">
      <div class="b-card" data-acc="study"><span class="b-label">Agenda</span>${ag}</div>
      <div class="b-card" data-acc="study"><span class="b-label">Focus</span>${fo}</div>
      <div class="b-card" data-acc="chat"><span class="b-label">Goals</span>${go}${s.goals.length ? '' : '<button type="button" class="link-btn" data-hub-go="goals">Add a goal</button>'}</div>
      <div class="b-card" data-acc="chat"><span class="b-label">Habits</span>${ha}${s.habits.length ? '' : '<button type="button" class="link-btn" data-hub-go="goals">Add a habit</button>'}</div>
    </div>`;
  if (!box._wired) {
    box._wired = true;
    box.addEventListener('click', (ev) => {
      const b = ev.target.closest('button'); if (!b) return;
      if (b.dataset.hubCheck) { Promise.resolve(H.check(b.dataset.hubCheck)).then(renderHub).catch((e) => toast(errText(e))); return; }
      if (b.dataset.prio !== undefined || b.dataset.prioEdit) { editPriorities(b.dataset.prio); return; }   // 8.3
      if (b.dataset.checkin) {                                                                                  // 8.9 check-in
        store.setJson(CHECKIN_KEY, hc.isoOf(todayDay()));
        const said = CHECKIN.find(([k]) => k === b.dataset.checkin)?.[2];
        if (said) { window.switchTab?.('chat'); setTimeout(() => window.sendChat?.(said), 50); }
        renderHub(); return;
      }
      const g = b.dataset.hubGo; if (g === 'calendar') window.openCalendar?.(); else if (g === 'focus') window.openFocus?.(); else if (g === 'goals') openGoals();
    });
  }
}

/* 8.3: tick a priority, or edit the list (one per line, up to 3) */
async function editPriorities(tick) {
  try {
    const cur = (await H.priorities()).items;
    if (tick !== undefined) { const i = Number(tick); cur[i] = { ...cur[i], done: !cur[i].done }; await H.setPriorities(cur); renderHub(); return; }
    const box = $('#homeHub .hub-prio'); if (!box) return;
    box.innerHTML = `<form class="prio-form"><span class="b-label">Top 3 today</span>
      ${[0, 1, 2].map((i) => `<label class="sr-only" for="prio${i}">Priority ${i + 1}</label><input class="input" id="prio${i}" maxlength="120" placeholder="Priority ${i + 1}" value="${esc(cur[i]?.text || '')}">`).join('')}
      <div class="row-tight"><button class="btn btn-primary btn-sm" type="submit">Save</button><button class="btn btn-ghost btn-sm" type="button" data-prio-cancel="1">Cancel</button></div></form>`;
    const f = box.querySelector('form');
    f.querySelector('input').focus();
    f.querySelector('[data-prio-cancel]').onclick = (e) => { e.stopPropagation(); renderHub(); };
    f.onsubmit = async (e) => {
      e.preventDefault();
      const next = [0, 1, 2].map((i) => { const t = f.querySelector(`#prio${i}`).value; return { text: t, done: cur.find((p) => p.text === t.trim())?.done || false }; });
      try { await H.setPriorities(next); renderHub(); } catch (err) { toast(errText(err)); }
    };
  } catch (e) { toast(errText(e)); }
}

/* ---------- Web app briefing (desktop keeps its own, with these sections appended by the backend) ---------- */
export async function webBriefing() { return local.briefing(); }

/* ---------- Goals & habits page ---------- */
let G = [], HB = [], LINKS = [];
async function load() {
  const box = $('#hubBody');
  try { [G, HB] = await Promise.all([H.goals(), H.habits()]); } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load goals and habits", errText(e)); return; }
  render();
}
function goalCard(g) {
  const ms = g.milestones || [];
  return `<div class="card" data-goal="${esc(g.id)}"><div class="card-head"><b>${esc(g.title)}</b><span class="tag">${esc(g.status)}</span></div>
    ${g.why ? `<p class="muted small">${esc(g.why)}</p>` : ''}
    <p class="small">${g.progress_pct}% ${ms.length ? `· ${ms.filter((m) => m.done).length} of ${ms.length} milestones` : '· set by hand'}${g.target_date ? ` · target ${esc(g.target_date)}` : ''}</p>${bar(g.progress_pct, `${g.title} progress`)}
    ${ms.length ? `<div class="list">${ms.map((m) => `<label class="field check"><input type="checkbox" data-ms="${esc(m.id)}" ${m.done ? 'checked' : ''}><span>${esc(m.title)}</span></label>`).join('')}</div>`
      : `<label class="field">Progress (%)<input class="input" type="number" min="0" max="100" data-goal-progress value="${g.progress || 0}"></label>`}
    ${(g.links || []).length ? `<p class="muted small">Linked (read-only): ${g.links.map((l) => esc(l.label || l.ref)).join(' · ')}</p>` : ''}
    <div class="row-tight"><button class="btn btn-ghost btn-sm" data-goal-edit>Edit</button>
      ${g.status === 'active' ? '<button class="btn btn-ghost btn-sm" data-goal-status="done">Mark done</button><button class="btn btn-ghost btn-sm" data-goal-status="archived">Archive</button>' : '<button class="btn btn-ghost btn-sm" data-goal-status="active">Reactivate</button>'}
      <button class="btn btn-ghost btn-sm" data-goal-del>Delete</button></div></div>`;
}
function goalForm(g = {}) {
  const ms = (g.milestones || []).map((m) => m.title).join('\n');
  return `<div class="card" data-goal-form="${esc(g.id || '')}"><h3>${g.id ? 'Edit goal' : 'New goal'}</h3>
    <label class="field">Goal<input class="input" data-f="title" maxlength="120" value="${esc(g.title || '')}" required></label>
    <label class="field">Why it matters (optional)<input class="input" data-f="why" maxlength="500" value="${esc(g.why || '')}"></label>
    <label class="field">Target date (optional)<input class="input" type="date" data-f="target_date" value="${esc(g.target_date || '')}"></label>
    <label class="field">Milestones, one per line (optional)<textarea class="input" rows="3" data-f="milestones">${esc(ms)}</textarea></label>
    <label class="field">Link (optional, nothing in it changes)<select class="select" data-f="link"><option value="">None</option>${LINKS.map((l, i) => `<option value="${i}" ${(g.links || []).some((x) => x.ref === l.ref && x.kind === l.kind) ? 'selected' : ''}>${esc(l.label)}</option>`).join('')}</select></label>
    <div class="row-tight"><button class="btn btn-primary btn-sm" data-goal-save>Save</button><button class="btn btn-ghost btn-sm" data-cancel>Cancel</button></div></div>`;
}
function habitCard(h) {
  const t = todayDay(), st = h.stats;
  const days = [...Array(hc.EDIT_WINDOW_DAYS + 1).keys()].reverse().map((i) => {
    const d = t - i, iso = hc.isoOf(d), on = (h.checkins || []).includes(iso);
    return `<button type="button" class="chip hub-day" data-habit-day="${iso}" aria-pressed="${on}" aria-label="${esc(h.title)}, ${DAYS[hc.weekday(d)]} ${iso}, ${on ? 'done' : 'not done'}">${DAYS[hc.weekday(d)].slice(0, 2)}${on ? ' ✓' : ''}</button>`;
  }).join('');
  return `<div class="card" data-habit="${esc(h.id)}"><div class="card-head"><b>${esc(h.title)}</b>${h.archived ? '<span class="tag">archived</span>' : ''}</div>
    <p class="small">${esc(scheduleText(h.schedule))} · ${esc(streakText(st))}${st.unit === 'weeks' ? ` · this week ${st.week_done} of ${st.week_target}` : ''}${st.rate_30 != null ? ` · last 30 days ${st.rate_30}%` : ''}</p>
    <div class="chips" role="group" aria-label="${esc(h.title)}: the last 8 days">${days}</div>
    ${h.archived ? '' : `<label class="field inline small">Reminder${remindHint()}<input class="input" type="time" data-habit-remind value="${esc(h.remind || '')}" aria-label="${esc(h.title)}: reminder time (empty: none)"></label>`}
    <div class="row-tight"><button class="btn btn-ghost btn-sm" data-habit-arch>${h.archived ? 'Restore' : 'Archive'}</button><button class="btn btn-ghost btn-sm" data-habit-del>Delete</button></div></div>`;
}
/* 8.0: habit reminders show only while Abhify is open here (Android shows a notification). */
const remindHint = () => ` <span class="muted small">(shown while Abhify is open${web() ? ' in this browser' : ''})</span>`;
const habitForm = () => `<div class="card" data-habit-form><h3>New habit</h3>
  <label class="field">Habit<input class="input" data-f="title" maxlength="80" required></label>
  <label class="field">How often<select class="select" data-f="type"><option value="daily">Every day</option><option value="weekdays">On chosen days</option><option value="weekly">A number of times a week</option></select></label>
  <div class="chips hidden" data-f="days" role="group" aria-label="Days">${DAYS.map((d, i) => `<label class="chip"><input type="checkbox" value="${i}"> ${d}</label>`).join('')}</div>
  <label class="field hidden" data-f="timesField">Times a week (1–7)<input class="input" type="number" min="1" max="7" value="3" data-f="times"></label>
  <label class="field">Reminder (optional)${remindHint()}<input class="input" type="time" data-f="remind"></label>
  <div class="row-tight"><button class="btn btn-primary btn-sm" data-habit-save>Save</button><button class="btn btn-ghost btn-sm" data-cancel>Cancel</button></div></div>`;

function render() {
  const box = $('#hubBody');
  const active = G.filter((g) => g.status === 'active'), other = G.filter((g) => g.status !== 'active');
  box.innerHTML = `<section aria-label="Goals"><div class="card-head"><h3 class="set-h">Goals</h3><span class="row-tight"><button class="btn btn-ghost btn-sm" id="goalAdd">Add a goal</button><button class="btn btn-ghost btn-sm" id="goalFromMem">From a memory…</button></span></div>
      <div id="goalFormBox"></div>${active.length ? `<div class="list">${active.map(goalCard).join('')}</div>` : stateHtml('empty', 'No active goals', 'Add a goal, with milestones if you like. Progress is counted from them.', true)}
      ${other.length ? `<details><summary>Done and archived (${other.length})</summary><div class="list">${other.map(goalCard).join('')}</div></details>` : ''}</section>
    <section aria-label="Habits"><div class="card-head"><h3 class="set-h">Habits</h3><button class="btn btn-ghost btn-sm" id="habitAdd">Add a habit</button></div>
      <div id="habitFormBox"></div>${HB.length ? `<div class="list">${HB.filter((h) => !h.archived).concat(HB.filter((h) => h.archived)).map(habitCard).join('')}</div>`
        : stateHtml('empty', 'No habits yet', 'Check in once a day. You can fix the last 7 days. A missed day is just a missed day.', true)}</section>`;
}

function readGoalForm(card) {
  const v = (k) => card.querySelector(`[data-f="${k}"]`).value;
  const id = card.dataset.goalForm || null, old = G.find((g) => g.id === id);
  const titles = v('milestones').split('\n').map((x) => x.trim()).filter(Boolean);
  const milestones = titles.map((t) => { const m = (old?.milestones || []).find((x) => x.title === t); return m ? { ...m } : { title: t, done: false }; });
  const li = v('link'); const keep = (old?.links || []).filter((l) => l.kind === 'text');
  return { id, body: { title: v('title'), why: v('why'), target_date: v('target_date') || '', milestones, links: li === '' ? keep : [...keep, LINKS[+li]] } };
}

function click(ev) {
  const b = ev.target.closest('button'); if (!b) return;
  const run = (p) => Promise.resolve().then(p).then(load).catch((e) => toast(errText(e)));
  const gc = b.closest('[data-goal]'), g = gc && G.find((x) => x.id === gc.dataset.goal);
  const hcard = b.closest('[data-habit]'), h = hcard && HB.find((x) => x.id === hcard.dataset.habit);
  if (b.dataset.cancel !== undefined) { b.closest('.card').remove(); return; }
  if (b.id === 'goalAdd') { $('#goalFormBox').innerHTML = goalForm(); $('#goalFormBox [data-f="title"]').focus(); return; }
  if (b.id === 'habitAdd') { $('#habitFormBox').innerHTML = habitForm(); $('#habitFormBox [data-f="title"]').focus(); return; }
  if (b.id === 'goalFromMem') {
    Promise.resolve(H.goalMemories()).then((ms) => {
      $('#goalFormBox').innerHTML = `<div class="card"><h3>Make a goal from a memory</h3><p class="muted small">The memory itself is not changed.</p>${ms.length ? `<div class="list">${ms.map((m, i) =>
        `<div class="row-tight"><span class="small">${esc(m.content)}</span><button class="btn btn-ghost btn-sm" data-mem="${i}">Make a goal</button></div>`).join('')}</div>` : '<p class="muted small">No memories in the "goal" category.</p>'}
        <button class="btn btn-ghost btn-sm" data-cancel>Close</button></div>`;
      $('#goalFormBox')._mems = ms;
    }).catch((e) => toast(errText(e)));
    return;
  }
  if (b.dataset.mem !== undefined) { run(() => H.fromMemory($('#goalFormBox')._mems[+b.dataset.mem])); return; }
  if (b.dataset.goalSave !== undefined) {
    const { id, body } = readGoalForm(b.closest('[data-goal-form]'));
    if (!body.title.trim()) { toast('Give the goal a title.'); return; }
    run(() => H.saveGoal(body, id)); return;
  }
  if (b.dataset.habitSave !== undefined) {
    const c = b.closest('[data-habit-form]'), type = c.querySelector('[data-f="type"]').value;
    const schedule = type === 'weekdays' ? { type, days: [...c.querySelectorAll('[data-f="days"] input:checked')].map((x) => +x.value) }
      : type === 'weekly' ? { type, times: Number(c.querySelector('[data-f="times"]').value) } : { type: 'daily' };
    const title = c.querySelector('[data-f="title"]').value, remind = c.querySelector('[data-f="remind"]').value || null;
    if (!title.trim()) { toast('Give the habit a name.'); return; }
    run(() => H.saveHabit(remind ? { title, schedule, remind } : { title, schedule })); return;
  }
  if (g && b.dataset.goalEdit !== undefined) { gc.outerHTML = goalForm(g); return; }
  if (g && b.dataset.goalStatus) { run(() => H.saveGoal({ status: b.dataset.goalStatus }, g.id)); return; }
  if (g && b.dataset.goalDel !== undefined) { if (confirm(`Delete this goal?\n\n${g.title}`)) run(() => H.deleteGoal(g.id)); return; }
  if (h && b.dataset.habitDay) { run(() => H.check(h.id, b.dataset.habitDay)); return; }
  if (h && b.dataset.habitArch !== undefined) { run(() => H.saveHabit({ archived: !h.archived }, h.id)); return; }
  if (h && b.dataset.habitDel !== undefined) { if (confirm(`Delete this habit and its check-ins?\n\n${h.title}`)) run(() => H.deleteHabit(h.id)); }
}
function change(ev) {
  const t = ev.target;
  if (t.matches('[data-habit-form] [data-f="type"]')) {
    const c = t.closest('[data-habit-form]');
    c.querySelector('[data-f="days"]').classList.toggle('hidden', t.value !== 'weekdays');
    c.querySelector('[data-f="timesField"]').classList.toggle('hidden', t.value !== 'weekly');
    return;
  }
  if (t.dataset.habitRemind !== undefined) {                                  // 8.0: change or clear a habit's reminder time
    const hid = t.closest('[data-habit]').dataset.habit;
    Promise.resolve(H.saveHabit({ remind: t.value || null }, hid)).then(() => { toast(t.value ? `Reminder set for ${t.value}` : 'Reminder removed'); load(); }).catch((e) => toast(errText(e)));
    return;
  }
  const gc = t.closest('[data-goal]'), g = gc && G.find((x) => x.id === gc.dataset.goal); if (!g) return;
  const save = (body) => Promise.resolve(H.saveGoal(body, g.id)).then(load).catch((e) => toast(errText(e)));
  if (t.dataset.ms) save({ milestones: g.milestones.map((m) => (m.id === t.dataset.ms ? { ...m, done: t.checked } : m)) });
  else if (t.dataset.goalProgress !== undefined) save({ progress: Math.max(0, Math.min(100, Math.trunc(Number(t.value) || 0))) });
}

let wired = false;
export async function openGoals() {
  closePages(); openSheet('hubSheet');
  if (!wired) {
    wired = true;
    $('#hubBody').addEventListener('click', click);
    $('#hubBody').addEventListener('change', change);
    $('#hubClose').addEventListener('click', () => { closeSheet('hubSheet'); window.renderHome?.(); });
  }
  $('#hubWhere').textContent = web() ? 'Goals and habits stay in this browser on this device; nothing is synced.' : 'Goals and habits stay on this computer; nothing is synced or sent.';
  try { LINKS = await H.links(); } catch { LINKS = []; }
  load();
}

/* Test hooks (the Node harness): the Web app's local store only. */
export const _local = local;
