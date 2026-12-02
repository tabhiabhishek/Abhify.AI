/* 7.4 Productivity: Calendar (.ics import with preview and selective import, edit, delete) and Focus Mode (Pomodoro and
   custom sessions, pause/resume/cancel, a read-only task link, history, daily and weekly totals).
   Windows: the local backend (/calendar…, /focus…, files data/calendar.json and data/focus.json on this computer).
   Web app: the same rules (ics-core.js, focus-core.js) in this browser's storage only. Nothing is synced or sent anywhere.
   Uses app.js globals ($, esc, api, toast, openSheet, closePages, store, PLATFORM). Loaded on first use. */
import * as ics from './ics-core.js';
import * as fc from './focus-core.js';

const CAL_KEY = 'abhify.calendar.v1', FOCUS_KEY = 'abhify.focus.v1';
const KIND = { focus: 'Focus', short_break: 'Short break', long_break: 'Long break' };
const offsetMin = () => -new Date().getTimezoneOffset();
const rid = (p) => p + (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)).replace(/-/g, '').slice(0, 10);

/** Timed events by their UTC start; all-day (and floating) events by midnight UTC of their date (same as the backend). */
const sortKey = (e) => e.start_utc ?? (Date.parse(`${String(e.start).slice(0, 10)}T00:00:00Z`) || 0);

/* ---------- the Web app's local store: the same shapes the backend returns ---------- */
const local = {
  cal() { const d = store.json(CAL_KEY, null); return d && Array.isArray(d.events) ? d : { schema: 1, events: [] }; },
  saveCal(d) { store.setJson(CAL_KEY, d); },
  preview(text) {
    const r = ics.parse(text), have = new Set(this.cal().events.map((e) => e.key)), seen = new Set();
    for (const e of r.events) { e.duplicate = have.has(e.key) || seen.has(e.key); seen.add(e.key); e.occurrences = ics.expand(e, 3); }
    return r;
  },
  importEvents(text, keys, source) {
    const r = ics.parse(text), d = this.cal(), have = new Set(d.events.map((e) => e.key)), want = new Set(keys);
    let added = 0, skipped = 0;
    for (const e of r.events) {
      if (!want.has(e.key)) continue;
      if (have.has(e.key)) { skipped++; continue; }
      d.events.push({ ...e, id: rid('e-'), source: String(source || '').slice(0, 120), imported_at: Date.now() }); have.add(e.key); added++;
    }
    this.saveCal(d); return { added, skipped_duplicates: skipped, errors: r.errors };
  },
  events() {
    return this.cal().events.map((e) => ({ ...e, occurrences: ics.expand(e, 12) }))
      .sort((a, b) => sortKey(a) - sortKey(b) || String(a.start).localeCompare(String(b.start)));
  },
  edit(id, ch) {
    const d = this.cal(), e = d.events.find((x) => x.id === id); if (!e) throw new Error('Event not found');
    e.title = String(ch.title || '').slice(0, 300).trim() || '(no title)'; e.location = String(ch.location || '').slice(0, 300);
    e.description = String(ch.description || '').slice(0, 5000); e.edited_at = Date.now(); this.saveCal(d); return e;
  },
  remove(id) { const d = this.cal(), n = d.events.length; d.events = d.events.filter((e) => e.id !== id); this.saveCal(d); return n !== d.events.length; },

  focusData() {
    const d = store.json(FOCUS_KEY, null) || {};
    return { schema: 1, current: d.current || null, history: Array.isArray(d.history) ? d.history : [], settings: { ...fc.DEFAULTS, ...(d.settings || {}) } };
  },
  settle(d) {                                       // a session that ran out (also while the page was closed) completes at its real end
    if (!d.current) return d;
    const c = fc.settle(d.current, Date.now());
    if (c.state === 'completed' || c.state === 'cancelled') { d.history = [...d.history, c].slice(-2000); d.current = null; } else d.current = c;
    store.setJson(FOCUS_KEY, d); return d;
  },
  state(d = this.settle(this.focusData())) {
    const now = Date.now(), cur = d.current;
    return { current: cur && { ...cur, elapsed_ms: fc.elapsed(cur, now), remaining_ms: fc.remaining(cur, now) }, next_kind: fc.nextKind(d.history, d.settings),
      settings: d.settings, stats: fc.stats(d.history, now, offsetMin()), history: d.history.slice(-30).reverse() };
  },
  start(kind, minutes, label, task) {
    const d = this.settle(this.focusData());
    if (d.current) throw new Error('A session is already running. Pause, finish or cancel it first.');
    d.current = fc.start(kind, Number(minutes || d.settings[kind] || 25), Date.now(), rid('f-'), label, task);
    store.setJson(FOCUS_KEY, d); return this.state(d);
  },
  act(action) {
    const d = this.settle(this.focusData()); if (!d.current) throw new Error('No session is running.');
    d.current = fc[action](d.current, Date.now()); store.setJson(FOCUS_KEY, d); return this.state();
  },
  settings(ch) {
    const d = this.focusData();
    for (const [k, v] of Object.entries(ch)) { if (!(k in fc.DEFAULTS) || !(v >= 1 && v <= (k === 'long_every' ? 12 : 240))) throw new Error('Out of range.'); d.settings[k] = v; }
    store.setJson(FOCUS_KEY, d); return this.state();
  },
  tasks() {                                         // read-only links: this browser's Study courses
    try { return Object.values(JSON.parse(localStorage.getItem('abhify.study.v1') || '{}').courses || {}).slice(0, 20)
      .map((c) => ({ type: 'study_course', ref: c.id, title: String(c.title || 'Course').slice(0, 160) })); } catch { return []; }
  },
};

/* ---------- one adapter: the backend on Windows, the local store in the Web app ---------- */
const web = () => PLATFORM === 'web';
const P = {
  preview: (text) => (web() ? local.preview(text) : api('/calendar/preview', { method: 'POST', body: { text } })),
  importEvents: (text, keys, filename) => (web() ? local.importEvents(text, keys, filename) : api('/calendar/import', { method: 'POST', body: { text, keys, filename } })),
  events: async () => (web() ? local.events() : (await api('/calendar/events')).events),
  edit: (id, ch) => (web() ? local.edit(id, ch) : api(`/calendar/events/${encodeURIComponent(id)}`, { method: 'PATCH', body: ch })),
  remove: (id) => (web() ? local.remove(id) : api(`/calendar/events/${encodeURIComponent(id)}`, { method: 'DELETE' })),
  focus: () => (web() ? local.state() : api(`/focus?offset=${offsetMin()}`)),
  start: async (kind, minutes, label, task) => { if (web()) return local.start(kind, minutes, label, task); await api('/focus/start', { method: 'POST', body: { kind, minutes, label, task } }); return P.focus(); },
  act: async (a) => { if (web()) return local.act(a); await api(`/focus/${a}`, { method: 'POST' }); return P.focus(); },
  settings: async (ch) => { if (web()) return local.settings(ch); await api('/focus/settings', { method: 'PUT', body: ch }); return P.focus(); },
  tasks: async () => (web() ? local.tasks() : (await api('/focus/tasks')).tasks),
};
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));

/* ---------- Calendar ---------- */
function when(e) {
  if (e.all_day) return `${e.start} (all day)`;
  const t = String(e.start).replace('T', ' ').slice(0, 16);
  return t + (e.tz_unresolved ? ' (time zone not in the file)' : e.tzid === 'UTC' ? ' UTC' : e.tzid ? ` ${e.tzid}` : '');
}
const occ = (list) => (list || []).slice(0, 3).map((o) => String(o).replace('T', ' ').slice(0, 16)).join(', ');
let pending = null;                                  // {name, text, result}: kept in memory only until imported or cancelled

async function renderCalendar() {
  const box = $('#calBody');
  let list;
  try { list = await P.events(); } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load the calendar", errText(e)); return; }
  const pv = pending ? `<div class="card cal-preview"><h3>Preview: ${pending.result.events.length} event(s)${pending.result.name ? ` · ${esc(pending.result.name)}` : ''}</h3>
      ${pending.result.errors.map((x) => `<p class="small err">⚠ ${esc(x.message)}</p>`).join('')}
      <div class="list">${pending.result.events.map((e, i) => `<label class="field check"><input type="checkbox" data-cal-key="${i}" ${e.duplicate ? 'disabled' : 'checked'}>
        <span><b>${esc(e.title)}</b><br><span class="muted small">${esc(when(e))}${e.rrule ? ' · repeats' : ''}${e.duplicate ? ' · already imported' : ''}</span></span></label>`).join('')}</div>
      <div class="row"><button class="btn btn-primary" id="calImportGo">Import selected</button><button class="btn btn-ghost" id="calImportCancel">Cancel</button></div></div>` : '';
  const rows = list.map((e) => `<div class="card" data-cal-id="${esc(e.id)}"><b>${esc(e.title)}</b>
      <div class="muted small">${esc(when(e))}${e.location ? ` · ${esc(e.location)}` : ''}</div>
      ${e.rrule ? `<div class="small">Next: ${esc(occ(e.occurrences))}</div>` : ''}
      <div class="row-tight"><button class="btn btn-ghost btn-sm" data-cal-edit="${esc(e.id)}">Edit</button><button class="btn btn-ghost btn-sm" data-cal-del="${esc(e.id)}">Delete</button></div></div>`).join('');
  box.innerHTML = pv + (list.length ? `<div class="list">${rows}</div>` : (pending ? '' : stateHtml('empty', 'No events yet', 'Import an .ics file to see your events here.')));
  box._events = list;
}

async function calFile(file) {
  if (!file) return;
  if (file.size > 5_000_000) { toast('That file is larger than 5 MB.'); return; }
  try { const text = await file.text(); pending = { name: file.name.slice(0, 120), text, result: await P.preview(text) }; }
  catch (e) { toast(errText(e)); pending = null; }
  renderCalendar();
}

function calClick(ev) {
  const b = ev.target.closest('button'); if (!b) return;
  const box = $('#calBody');
  if (b.id === 'calImportCancel') { pending = null; renderCalendar(); return; }
  if (b.id === 'calImportGo') {
    const keys = [...box.querySelectorAll('[data-cal-key]:checked')].map((c) => pending.result.events[+c.dataset.calKey].key);
    if (!keys.length) { toast('Choose at least one event to import.'); return; }
    Promise.resolve(P.importEvents(pending.text, keys, pending.name)).then((r) => {
      toast(`Imported ${r.added} event(s)${r.skipped_duplicates ? `, ${r.skipped_duplicates} duplicate(s) skipped` : ''}.`); pending = null; renderCalendar();
    }).catch((e) => toast(errText(e)));
    return;
  }
  const e = (box._events || []).find((x) => x.id === (b.dataset.calEdit || b.dataset.calDel)); if (!e) return;
  if (b.dataset.calDel) {
    if (!confirm(`Delete this event?\n\n${e.title}`)) return;
    Promise.resolve(P.remove(e.id)).then(renderCalendar).catch((x) => toast(errText(x)));
    return;
  }
  const card = b.closest('.card');
  card.innerHTML = `<label class="field">Title<input class="input" data-f="title" maxlength="300" value="${esc(e.title)}"></label>
    <label class="field">Location<input class="input" data-f="location" maxlength="300" value="${esc(e.location || '')}"></label>
    <label class="field">Description<textarea class="input" data-f="description" rows="3" maxlength="5000">${esc(e.description || '')}</textarea></label>
    <div class="row-tight"><button class="btn btn-primary btn-sm" data-cal-save>Save</button><button class="btn btn-ghost btn-sm" data-cal-cancel>Cancel</button></div>`;
  card.querySelector('[data-cal-cancel]').onclick = renderCalendar;
  card.querySelector('[data-cal-save]').onclick = () => {
    const ch = Object.fromEntries([...card.querySelectorAll('[data-f]')].map((i) => [i.dataset.f, i.value]));
    Promise.resolve(P.edit(e.id, ch)).then(renderCalendar).catch((x) => toast(errText(x)));
  };
}

let calWired = false;
export function openCalendar() {
  closePages(); openSheet('calendarSheet');
  if (!calWired) {
    calWired = true;
    $('#calFile').addEventListener('change', (e) => { calFile(e.target.files[0]); e.target.value = ''; });
    $('#calBody').addEventListener('click', calClick);
    $('#calendarClose').addEventListener('click', () => closeSheet('calendarSheet'));
  }
  $('#calWhere').textContent = web() ? 'Events stay in this browser on this device; nothing is synced.' : 'Events stay on this computer; nothing is synced or sent.';
  renderCalendar();
}

/* ---------- Focus ---------- */
const mmss = (ms) => { const s = Math.max(0, Math.round(ms / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
let F = null, timer = null, links = [];

function stopTimer() { clearInterval(timer); timer = null; }
function tick() {
  if ($('#focusSheet').classList.contains('hidden') || !F?.current || F.current.state !== 'running') { stopTimer(); return; }
  const left = fc.remaining(F.current, Date.now());
  const el = $('#focusLeft'); if (el) el.textContent = mmss(left);
  if (left <= 0) { stopTimer(); loadFocus(); }
}

function renderFocus() {
  const box = $('#focusBody'), c = F.current, s = F.settings, st = F.stats;
  const pick = F.next_kind;
  const cur = c ? `<div class="card focus-now"><h3>${KIND[c.kind]}${c.label ? ` · ${esc(c.label)}` : ''}${c.task ? ` · ${esc(c.task.title)}` : ''}</h3>
      <div class="focus-time" id="focusLeft" aria-live="off">${mmss(c.remaining_ms)}</div>
      <p class="muted small">${c.state === 'paused' ? 'Paused' : 'Running · keeps time even if you close the app'}</p>
      <div class="row-tight">${c.state === 'running' ? '<button class="btn btn-primary" data-focus-act="pause">Pause</button>' : '<button class="btn btn-primary" data-focus-act="resume">Resume</button>'}
      <button class="btn btn-ghost" data-focus-act="cancel">Cancel</button></div></div>`
    : `<div class="card"><h3>Start a session</h3><p class="muted small">Suggested next: ${KIND[pick]}</p>
      <div class="chips" role="radiogroup" aria-label="Session type">${fc.KINDS.map((k) => `<button type="button" class="chip" role="radio" data-focus-kind="${k}" aria-checked="${k === pick}" aria-pressed="${k === pick}">${KIND[k]}</button>`).join('')}</div>
      <label class="field">Minutes (1–240)<input class="input" id="focusMin" type="number" min="1" max="240" value="${s[pick]}"></label>
      <label class="field" id="focusLabelField">What are you focusing on? (optional)<input class="input" id="focusLabel" maxlength="120"></label>
      <label class="field" id="focusTaskField">Link a task (optional, nothing in it changes)<select class="select" id="focusTask"><option value="">None</option>
        ${links.map((t, i) => `<option value="${i}">${esc(t.title)}</option>`).join('')}</select></label>
      <div class="row"><button class="btn btn-primary" id="focusStart">Start</button></div></div>`;
  const hist = F.history.slice(0, 10).map((h) => `<li class="small">${KIND[h.kind]} · ${h.state} · ${Math.round(fc.elapsed(h, h.ended_at ?? h.started_at) / 60000)} min${h.label ? ` · ${esc(h.label)}` : ''}${h.task ? ` · ${esc(h.task.title)}` : ''}</li>`).join('');
  box.innerHTML = cur + `<div class="card"><h3>Your focus</h3>
      <p>Today: ${st.today_minutes} min in ${st.today_sessions} session(s) · Last 7 days: ${st.week_minutes} min</p>
      <p class="muted small">Daily minutes (oldest → today): ${st.week.join(' · ')}</p>${hist ? `<ul class="focus-hist">${hist}</ul>` : ''}</div>
    <details class="card"><summary>Pomodoro lengths</summary><div class="row">
      ${[['focus', 'Focus'], ['short_break', 'Short break'], ['long_break', 'Long break'], ['long_every', 'Long break every']].map(([k, l]) => `<label class="field">${l}<input class="input" type="number" data-focus-set="${k}" min="1" max="${k === 'long_every' ? 12 : 240}" value="${s[k]}"></label>`).join('')}
      </div><button class="btn btn-ghost btn-sm" id="focusSaveSet">Save lengths</button></details>`;
  if (c?.state === 'running' && !timer) timer = setInterval(tick, 1000);
}

async function loadFocus() {
  try { F = await P.focus(); renderFocus(); } catch (e) { $('#focusBody').innerHTML = stateHtml('error', "Couldn't load Focus", errText(e)); }
}

function focusClick(ev) {
  const b = ev.target.closest('button'); if (!b) return;
  const run = (p) => Promise.resolve().then(p).then((d) => { F = d; stopTimer(); renderFocus(); }).catch((e) => toast(errText(e)));
  if (b.dataset.focusKind) {
    const k = b.dataset.focusKind;
    $$('[data-focus-kind]').forEach((x) => { const on = x === b; x.setAttribute('aria-checked', on); x.setAttribute('aria-pressed', on); });
    $('#focusMin').value = F.settings[k];
    $('#focusLabelField').classList.toggle('hidden', k !== 'focus'); $('#focusTaskField').classList.toggle('hidden', k !== 'focus');
    return;
  }
  if (b.id === 'focusStart') {
    const k = $('[data-focus-kind][aria-checked="true"]')?.dataset.focusKind || 'focus', ti = $('#focusTask')?.value;
    const task = k === 'focus' && ti !== '' && ti != null ? links[+ti] : null;
    run(() => P.start(k, Number($('#focusMin').value) || null, k === 'focus' ? $('#focusLabel').value : '', task));
    return;
  }
  if (b.dataset.focusAct) { if (b.dataset.focusAct === 'cancel' && !confirm('Cancel this session? It is kept in your history as cancelled.')) return; run(() => P.act(b.dataset.focusAct)); return; }
  if (b.id === 'focusSaveSet') run(() => P.settings(Object.fromEntries([...$$('[data-focus-set]')].map((i) => [i.dataset.focusSet, Number(i.value)]))));
}

let focusWired = false;
export async function openFocus() {
  closePages(); openSheet('focusSheet');
  if (!focusWired) {
    focusWired = true;
    $('#focusBody').addEventListener('click', focusClick);
    $('#focusClose').addEventListener('click', () => { stopTimer(); closeSheet('focusSheet'); });
  }
  try { links = await P.tasks(); } catch { links = []; }
  stopTimer(); loadFocus();
}

/* Test hooks (the Node harness): the Web app's local store only. */
export const _local = local;
