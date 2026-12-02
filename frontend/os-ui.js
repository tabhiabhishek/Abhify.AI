/* 8.0 Personal AI OS: the Abhi overview page and habit reminders while the app is open.
   - Abhi overview: one page across Today (agenda, habits, focus), goals, the monthly review (last 30 days vs the 30 before),
     skills, research notebooks and Abhi actions, with shortcuts to each feature. Read-only: built on request from each
     feature's own local records; nothing new is collected.
   - Habit reminders: a habit can have a reminder time (Goals & habits). While Abhify is open, it checks once a minute and
     shows each due reminder once per day (a toast and a note on the overview). Windows: the local backend
     (/os/overview, /os/monthly, /os/reminders/check). Web app: the same rules (os-core.js) in this browser only.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, store, stateHtml, PLATFORM, state). */
import * as oc from './os-core.js';
import * as hc from './hub-core.js';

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
  async overview() {
    const [H, C, R, A] = await Promise.all([mod('hub-ui'), mod('career-ui'), mod('research-ui'), mod('actions-ui')]);
    const [today, monthly, sk, st] = await Promise.all([H.today(), this.monthly(), C.skills().catch(() => null), A.settings()]);
    const nbs = R.list().notebooks;
    return { today, monthly,
      skills: sk ? { overall: sk.overall, counts: sk.counts, strongest: sk.strongest, focus: sk.focus, rated: sk.skills.length } : { overall: 0, counts: null, strongest: [], focus: [], rated: 0 },
      research: { notebooks: nbs.length, recent: nbs.slice(0, 3).map((n) => ({ id: n.id, title: n.title, sources: n.sources })) },
      actions: { permission: st.permission, suggest: st.suggest, enabled: Object.values(st.enabled).filter(Boolean).length } };
  },
  async checkReminders() {
    const H = await mod('hub-ui'), t = todayDay(), now = new Date(Date.now());
    const d = store.json(KEY, null) || { schema: 1, fired: [] };
    const fired = oc.pruneFired(Array.isArray(d.fired) ? d.fired : [], t);
    const due = oc.dueReminders(H.habitsData().habits, t, now.getHours() * 60 + now.getMinutes(), fired);
    store.setJson(KEY, { schema: 1, fired: [...fired, ...due.map((r) => r.key)] });
    return { due };
  },
};

const O = {
  overview: () => (web() ? local.overview() : api(`/os/overview?offset=${offsetMin()}`, { timeout: 10000 })),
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
    toast(`⏰ Habit reminder: ${x.title} (${x.time}). Check it off in Goals & habits.`, 12000);
  }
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
      ${shown.length ? `<p class="small">Reminders shown today: ${shown.map((s) => `${esc(s.title)} (${esc(s.time)})`).join(', ')}</p>` : ''}
      <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-go="goals">Goals & habits</button><button type="button" class="btn btn-ghost btn-sm" data-go="focus">Focus</button><button type="button" class="btn btn-ghost btn-sm" data-go="calendar">Calendar</button></div></div></section>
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
    <section aria-label="Abhi actions"><h3 class="set-h">Abhi actions</h3><div class="card">
      <p class="small">${o.actions.permission ? `On · ${o.actions.enabled} action type${o.actions.enabled === 1 ? '' : 's'} switched on${o.actions.suggest ? ' · AI suggestions on' : ''}` : 'Off (nothing is ever proposed)'}</p>
      <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-go="actions">Abhi actions</button><button type="button" class="btn btn-ghost btn-sm" data-go="voicefirst">Voice-first mode</button></div></div></section>`;
}
async function load() {
  const box = $('#osBody');
  box.innerHTML = stateHtml('loading', 'Building your overview…');
  try { box.innerHTML = render(await O.overview()); } catch (e) { box.innerHTML = stateHtml('error', "Couldn't build the overview", errText(e)); }
}
function click(ev) {
  const b = ev.target.closest('[data-go]'); if (!b) return;
  closeSheet('osSheet');
  const go = { goals: () => window.openGoals?.(), focus: () => window.openFocus?.(), calendar: () => window.openCalendar?.(), skills: () => window.openSkills?.(),
    research: () => window.openResearch?.(), actions: () => window.openActions?.(), voicefirst: () => window.startVoiceFirst?.() }[b.dataset.go];
  go?.();
}
let wired = false;
export async function openOverview() {
  closePages(); openSheet('osSheet');
  if (!wired) {
    wired = true;
    $('#osBody').addEventListener('click', click);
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
