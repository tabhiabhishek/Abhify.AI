/* 7.9 / 8.0 "Personal AI OS" rules (pure). Same rules as backend/os_core.py and Android agent/OsCore.kt; shared cases in
   backend/tests/data/os_cases.json. Voice-first stop phrases, AI-suggested actions (strict validation of the local model's
   reply), multi-step plans, the monthly review (last 30 days) and habit reminders. */
import { ACTIONS, FOCUS_DEFAULT, FOCUS_MAX, EVENT_DEFAULT, normalize, preview } from './actions-core.js';
import { DAY, dayOf, isoOf, today as todayOf, weekday, goalProgress, habitStats } from './hub-core.js';
import { elapsed, MIN } from './focus-core.js';
import { period } from './skills-core.js';

const squash = (s) => String(s ?? '').split(/\s+/).filter(Boolean).join(' ');

/* ---------- voice-first mode ---------- */
export const STOP_PHRASES = ['stop', 'stop listening', 'goodbye', 'bye', 'good bye', 'exit voice mode', 'end voice mode', 'stop voice mode',
  "that's all", 'thats all', 'that is all'];
export const SILENCE_LIMIT = 2;
export function isStop(text) {
  const t = normalize(text).toLowerCase().replace(/[^a-z' ]+/g, ' ');
  return STOP_PHRASES.includes(squash(t.replace(/abhi/g, ' ')));
}

/* ---------- AI-suggested actions ---------- */
export const SUGGESTABLE = ['goal.create', 'habit.create', 'habit.check', 'focus.start', 'calendar.add', 'task.create'];
export const REQUEST_VERBS = ['add', 'create', 'schedule', 'set', 'start', 'begin', 'remind', 'book', 'plan', 'log', 'track', 'put', 'new', 'check', 'tick', 'mark'];
const ISO = /^\d{4}-\d{2}-\d{2}$/, HM = /^([01]?\d|2[0-3]):([0-5]\d)$/;
const FIELDS = {
  'goal.create': '{"action":"goal.create","title":"...","date":"YYYY-MM-DD or null"}',
  'habit.create': '{"action":"habit.create","title":"..."}',
  'habit.check': '{"action":"habit.check","title":"the habit\'s name"}',
  'focus.start': '{"action":"focus.start","minutes":25,"label":"... or empty"}',
  'calendar.add': '{"action":"calendar.add","title":"...","date":"YYYY-MM-DD","time":"HH:MM or null","minutes":60}',
  'task.create': '{"action":"task.create","title":"...","date":"YYYY-MM-DD or null"}',
};
export function looksLikeRequest(text) {
  const t = normalize(text), words = t.split(' ').filter(Boolean);
  return words.length >= 2 && words.length <= 40 && !t.endsWith('?') && REQUEST_VERBS.includes(words[0].toLowerCase());
}
export function suggestPrompt(text, today, allowed) {
  const acts = SUGGESTABLE.filter((a) => allowed.includes(a));
  return [`You turn one request into at most one app action. Today is ${isoOf(today)}.`, 'Allowed actions:', ...acts.map((a) => `- ${FIELDS[a]}`),
    'If the request is not clearly one of these, reply {"action":"none"}.', 'Reply with one JSON object only.', `Request: ${squash(text).slice(0, 400)}`].join('\n');
}
const tokens = (s) => new Set((String(s ?? '').toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => w.length >= 3));
const overlaps = (a, b) => [...a].some((w) => b.has(w));
function firstJson(reply) {
  const m = String(reply ?? '').match(/\{[\s\S]*\}/);
  if (!m) return null;
  try { const o = JSON.parse(m[0]); return o && typeof o === 'object' && !Array.isArray(o) ? o : null; } catch { return null; }
}
const empty = (v) => v === null || v === undefined || v === '' || v === 'null';
function dateOrNone(v, today, required) {
  if (empty(v)) return [!required, null];
  const s = String(v).trim().toLowerCase();
  if (s === 'today' || s === 'tomorrow') return [true, isoOf(today + (s === 'tomorrow' ? 1 : 0))];
  if (!ISO.test(s)) return [false, null];
  let d; try { d = dayOf(s); } catch { return [false, null]; }
  return [d >= today, isoOf(d)];
}
function intIn(v, lo, hi, dflt) {
  if (empty(v)) return dflt;
  let n;
  if (typeof v === 'number') { if (!Number.isInteger(v)) return null; n = v; }
  else if (typeof v === 'string' && /^\s*[+-]?\d+\s*$/.test(v)) n = parseInt(v, 10);
  else return null;
  return n >= lo && n <= hi ? n : null;
}
export function fromModel(reply, text, today, platform, enabled) {
  const o = firstJson(reply);
  if (!o) return null;
  const a = String(o.action || '');
  if (!SUGGESTABLE.includes(a) || !enabled.includes(a) || !ACTIONS[a].platforms.includes(platform)) return null;
  const words = tokens(text);
  const title = squash(o.title || o.label || '');
  if (a !== 'focus.start' && (!title || title.length > 120 || !overlaps(tokens(title), words))) return null;
  let q;
  if (a === 'goal.create') { const [ok, d] = dateOrNone(o.date, today, false); if (!ok) return null; q = { title, target_date: d }; }
  else if (a === 'habit.create') q = { title: title.slice(0, 80), schedule: { type: 'daily' } };
  else if (a === 'habit.check') q = { title: title.slice(0, 80), day: isoOf(today) };
  else if (a === 'focus.start') {
    const mins = intIn(o.minutes, 1, FOCUS_MAX, FOCUS_DEFAULT), label = squash(o.label || '').slice(0, 80);
    if (mins === null || (label && !overlaps(tokens(label), words))) return null;
    q = { minutes: mins, label };
  } else if (a === 'calendar.add') {
    const [ok, d] = dateOrNone(o.date, today, true); if (!ok) return null;
    let start = null;
    if (!empty(o.time)) { const m = String(o.time).trim().match(HM); if (!m) return null; start = Number(m[1]) * 60 + Number(m[2]); }
    const mins = start !== null ? intIn(o.minutes, 1, 24 * 60, EVENT_DEFAULT) : null;
    if (start !== null && mins === null) return null;
    q = { title, date: d, start_min: start, minutes: mins };
  } else { const [ok, d] = dateOrNone(o.date, today, false); if (!ok) return null; q = { title, due: d }; }
  return { action: a, params: q, preview: preview(a, q), risk: 'reversible', source: 'ai' };
}

/* ---------- multi-step plans ---------- */
const DATE = '(?<date>\\d{4}-\\d{2}-\\d{2}|today|tomorrow)';
const P_WEEK = /^plan\s+(?:my|this|the)\s+week$/i;
const P_INTERVIEW = new RegExp(`^(?:plan|prepare)\\s+(?:me\\s+)?(?:for\\s+)?(?:my\\s+|an?\\s+|the\\s+)?interview(?:\\s+(?:for|as)\\s+(?<role>.+?))?\\s+on\\s+${DATE}$`, 'i');
const P_STUDY = new RegExp(`^plan\\s+(?:my\\s+)?(?:study|studying|revision|learning)\\s+(?:for\\s+|of\\s+)?(?<topic>.+?)\\s+by\\s+${DATE}$`, 'i');
export const PLAN_MAX_SESSIONS = 6;
function dayWord(w, today) {
  const x = w.toLowerCase();
  if (x === 'today') return today;
  if (x === 'tomorrow') return today + 1;
  return dayOf(w);
}
const step = (action, q, en) => ({ action, params: q, preview: preview(action, q), risk: 'reversible', allowed: en.includes(action) });
const ev = (title, day, start, minutes) => ({ title, date: isoOf(day), start_min: start, minutes });
export function plan(text, today, platform, enabled) {
  const t = normalize(text);
  if (!t || t.length > 300) return null;
  const en = enabled.filter((a) => (ACTIONS[a]?.platforms || []).includes(platform));
  let steps = [], kind, title, m;
  try {
    if (P_WEEK.test(t)) {
      kind = 'week'; title = 'Plan for the week';
      const days = []; let d = today + 1;
      while (days.length < 5) { if (weekday(d) < 5) days.push(d); d += 1; }
      steps = days.map((x) => step('calendar.add', ev('Focus block', x, 540, 50), en));
      steps.push(step('calendar.add', ev('Weekly review', days[4], 1020, 30), en));
    } else if ((m = t.match(P_INTERVIEW))) {
      const day = dayWord(m.groups.date, today);
      if (day <= today) return null;
      const role = squash(m.groups.role || '').slice(0, 60), sfx = role ? `: ${role}` : '';
      kind = 'interview'; title = `Interview preparation${sfx}`;
      steps = [step('goal.create', { title: `Interview prep${sfx}`, target_date: isoOf(day) }, en)];
      for (const k of [3, 2, 1]) if (day - k > today) steps.push(step('calendar.add', ev(`Interview practice${sfx}`, day - k, 1080, 45), en));
      steps.push(step('calendar.add', ev(`Interview${sfx}`, day, 600, 60), en));
    } else if ((m = t.match(P_STUDY))) {
      const day = dayWord(m.groups.date, today), topic = squash(m.groups.topic).slice(0, 60);
      if (day < today + 2 || !topic) return null;
      kind = 'study'; title = `Study plan: ${topic}`;
      steps = [step('goal.create', { title: `Learn ${topic}`, target_date: isoOf(day) }, en),
        step('habit.create', { title: `Study ${topic}`.slice(0, 80), schedule: { type: 'daily' } }, en)];
      for (let d = today + 1; d < day && steps.length < 2 + PLAN_MAX_SESSIONS; d += 2) steps.push(step('calendar.add', ev(`Study: ${topic}`, d, 1140, 45), en));
    } else return null;
  } catch { return null; }                                   // an impossible date such as 2026-02-30
  if (!steps.some((s) => s.allowed)) return null;
  return { kind, title, steps };
}

/* ---------- monthly review (last 30 days) ---------- */
const pl = (n, w) => (n === 1 ? `${n} ${w}` : `${n} ${w}s`);
const signed = (n) => (n > 0 ? `+${n}` : String(n));
function msDay(ms, off) { const n = Number(ms); return ms === null || ms === undefined || ms === '' || !Number.isFinite(n) ? null : todayOf(Math.trunc(n), off); }
export function monthly(inp, today) {
  const off = Math.trunc(Number(inp.offset || 0)), lo = today - 29, prevLo = today - 59;
  const learn = { this: period(inp.events || [], lo, today), last: period(inp.events || [], prevLo, lo - 1) };
  const focusIn = (a, b) => {
    let s = 0, m = 0;
    for (const h of inp.focus || []) {
      if (h.kind === 'focus' && h.state === 'completed' && h.ended_at !== null && h.ended_at !== undefined) {
        const d = msDay(h.ended_at, off);
        if (d !== null && d >= a && d <= b) { s += 1; m += Math.floor((elapsed(h, h.ended_at) + MIN / 2) / MIN); }
      }
    }
    return { sessions: s, minutes: m };
  };
  const focus = { this: focusIn(lo, today), last: focusIn(prevLo, lo - 1) };
  const goals = (inp.goals || []).filter((g) => g.status !== 'archived');
  const active = goals.filter((g) => (g.status || 'active') === 'active');
  const doneRecent = goals.filter((g) => g.status === 'done' && (msDay(g.updated_at, off) ?? -1) >= lo).length;
  let overdue = 0;
  for (const g of active) { try { if (g.target_date && dayOf(String(g.target_date)) < today) overdue += 1; } catch { /* not a date */ } }
  const avg = active.length ? Math.floor((active.reduce((a, g) => a + goalProgress(g), 0) * 2 + active.length) / (2 * active.length)) : null;
  const habits = [];
  for (const h of inp.habits || []) {
    if (h.archived) continue;
    const st = habitStats(h, today);
    habits.push({ id: h.id ?? null, title: h.title ?? null, rate_30: st.rate_30, week_done: st.week_done, week_target: st.week_target });
  }
  const key = (x) => -(x.rate_30 !== null && x.rate_30 !== undefined ? x.rate_30 : -1);
  habits.sort((a, b) => key(a) - key(b) || (String(a.title ?? '') < String(b.title ?? '') ? -1 : String(a.title ?? '') > String(b.title ?? '') ? 1 : 0));
  const acts = { done: 0, undone: 0 };
  for (const e of inp.actions || []) {
    const d = msDay(e.at, off);
    if (d !== null && d >= lo && d <= today && (e.status === 'done' || e.status === 'undone')) { acts[e.status] += 1; if (e.status === 'undone') acts.done += 1; }
  }
  const hl = [], lt = learn.this, ll = learn.last;
  if (lt.active_days) { const diff = lt.active_days - ll.active_days; hl.push(`You studied on ${pl(lt.active_days, 'day')}` + (diff ? ` (${signed(diff)} vs the 30 days before).` : ' (same as the 30 days before).')); }
  if (lt.answered) hl.push(`${pl(lt.answered, 'practice answer')}, ${lt.accuracy}% correct.`);
  if (focus.this.minutes) hl.push(`${focus.this.minutes} minutes of focus in ${pl(focus.this.sessions, 'session')}.`);
  if (doneRecent) hl.push(`${pl(doneRecent, 'goal')} completed.`);
  if (overdue) hl.push(`${pl(overdue, 'goal')} past the target date.`);
  const best = habits.find((h) => h.rate_30);
  if (best) hl.push(`Best habit: "${best.title}" (${best.rate_30}% of due days).`);
  if (!hl.length) hl.push('Nothing recorded in the last 30 days yet. Study, focus, goals and habits will appear here.');
  return { from: isoOf(lo), to: isoOf(today), learning: learn, focus, goals: { active: active.length, done_recent: doneRecent, overdue, avg_progress: avg },
    habits, actions: acts, highlights: hl.slice(0, 6) };
}

/* ---------- 8.3 weekly progress (last 7 days vs the 7 before; same rules as backend/os_core.weekly and Android OsCore.weekly) ---------- */
export function weekly(inp, today) {
  const off = Math.trunc(Number(inp.offset || 0)), lo = today - 6, prevLo = today - 13;
  const learn = { this: period(inp.events || [], lo, today), last: period(inp.events || [], prevLo, lo - 1) };
  const focusIn = (a, b) => {
    let s = 0, m = 0;
    for (const h of inp.focus || []) {
      if (h.kind === 'focus' && h.state === 'completed' && h.ended_at !== null && h.ended_at !== undefined) {
        const d = msDay(h.ended_at, off);
        if (d !== null && d >= a && d <= b) { s += 1; m += Math.floor((elapsed(h, h.ended_at) + MIN / 2) / MIN); }
      }
    }
    return { sessions: s, minutes: m };
  };
  const focus = { this: focusIn(lo, today), last: focusIn(prevLo, lo - 1) };
  let hThis = 0, hLast = 0;
  for (const h of inp.habits || []) {
    if (h.archived) continue;
    for (const c of h.checkins || []) {
      let d; try { d = dayOf(String(c)); } catch { continue; }
      if (d >= lo && d <= today) hThis += 1; else if (d >= prevLo && d < lo) hLast += 1;
    }
  }
  const goalsDone = (inp.goals || []).filter((g) => { const d = msDay(g.updated_at, off) ?? -1; return g.status === 'done' && d >= lo && d <= today; }).length;
  let acts = 0;
  for (const e of inp.actions || []) { const d = msDay(e.at, off); if (d !== null && d >= lo && d <= today && (e.status === 'done' || e.status === 'undone')) acts += 1; }
  const vs = (diff) => (diff ? ` (${signed(diff)} vs last week).` : ' (same as last week).');
  const hl = [], lt = learn.this, ll = learn.last;
  if (lt.active_days) hl.push(`You studied on ${pl(lt.active_days, 'day')} this week` + vs(lt.active_days - ll.active_days));
  if (lt.answered) hl.push(`${pl(lt.answered, 'practice answer')}, ${lt.accuracy}% correct.`);
  if (focus.this.minutes) hl.push(`${focus.this.minutes} minutes of focus` + vs(focus.this.minutes - focus.last.minutes));
  if (hThis) hl.push(pl(hThis, 'habit check-in') + vs(hThis - hLast));
  if (goalsDone) hl.push(`${pl(goalsDone, 'goal')} completed.`);
  if (acts) hl.push(`${pl(acts, 'Abhi action')} done.`);
  if (!hl.length) hl.push('Nothing recorded this week yet. Study, focus, goals and habits will appear here.');
  return { from: isoOf(lo), to: isoOf(today), learning: learn, focus, habits: { this: hThis, last: hLast }, goals_done: goalsDone, actions_done: acts, highlights: hl.slice(0, 6) };
}

/* ---------- 8.3 today's top 3 priorities (same rule as backend/os_core.clean_priorities and Android OsCore.cleanPriorities) ---------- */
export const MAX_PRIORITIES = 3;
export function cleanPriorities(items) {
  const out = [], seen = new Set();
  for (const it of items || []) {
    const raw = it && typeof it === 'object' ? it.text : it;
    const t = Array.from((raw === null || raw === undefined || typeof raw === 'boolean' ? '' : String(raw)).split(/\s+/).filter(Boolean).join(' ')).slice(0, 120).join('');   // 120 code points, as Python
    if (!t || seen.has(t.toLowerCase())) continue;
    seen.add(t.toLowerCase());
    out.push({ text: t, done: it && typeof it === 'object' ? Boolean(it.done) : false });
  }
  if (out.length > MAX_PRIORITIES) throw new Error('Up to 3 priorities a day: keep the ones that matter most.');
  return out;
}

/* ---------- habit reminders ---------- */
export function cleanRemind(v) {
  if (v === null || v === undefined || v === '') return null;
  const m = String(v).trim().match(HM);
  if (!m) throw new Error('Use a reminder time like 08:30.');
  return `${m[1].padStart(2, '0')}:${m[2]}`;
}
export function dueReminders(habits, today, nowMin, fired) {
  const out = [], iso = isoOf(today);
  for (const h of habits) {
    if (h.archived || !h.remind) continue;
    let hm; try { hm = cleanRemind(h.remind); } catch { continue; }
    const mins = Number(hm.slice(0, 2)) * 60 + Number(hm.slice(3)), key = `${h.id}|${iso}`;
    if (mins <= nowMin && !fired.includes(key) && habitStats(h, today).due_today) out.push({ id: h.id, title: h.title, key, time: hm });
  }
  return out;
}
/* ---------- 8.6 routines: a saved AI task on a schedule (same rule as backend/os_core and Android OsCore) ---------- */
export const MAX_ROUTINES = 10;
export function cleanSchedule(s) {
  s = s && typeof s === 'object' ? s : {};
  let t = null; try { t = cleanRemind(s.time); } catch { t = null; }
  if (!t) throw new Error('Choose a time for the routine, like 08:30.');
  if (s.type === 'weekdays') {
    const day = (d) => (Number.isInteger(d) ? d : typeof d === 'string' && /^[0-9]+$/.test(d.trim()) ? Number(d.trim()) : NaN);   // never booleans
    let days = Array.isArray(s.days) ? s.days.map(day) : [NaN];
    days = days.some(Number.isNaN) ? [] : [...new Set(days)].sort((a, b) => a - b);
    if (!days.length || days.some((d) => d < 0 || d > 6)) throw new Error('Choose at least one weekday.');
    return { type: 'weekdays', days, time: t };
  }
  if (s.type !== undefined && s.type !== null && s.type !== 'daily') throw new Error('A routine runs daily or on chosen weekdays.');
  return { type: 'daily', time: t };
}
export function routineSlot(schedule, today, nowMin) {
  let s; try { s = cleanSchedule(schedule); } catch { return null; }
  if (s.type === 'weekdays' && !s.days.includes(weekday(today))) return null;
  const mins = Number(s.time.slice(0, 2)) * 60 + Number(s.time.slice(3));
  return mins <= nowMin ? `${isoOf(today)} ${s.time}` : null;
}
export const newRoutineSlot = routineSlot;
export function dueRoutines(routines, today, nowMin) {
  const out = [];
  for (const r of routines || []) {
    if (r.enabled === false) continue;
    const slot = routineSlot(r.schedule || {}, today, nowMin);
    if (slot && r.last_slot !== slot) out.push({ id: r.id ?? null, slot });
  }
  return out;
}
export function pruneFired(fired, today) { const iso = isoOf(today); return fired.filter((k) => k.endsWith(`|${iso}`)); }
/* ---------- honest answers (8.0 reliability fix): an answer that claims an app action while no tool ran gets a note ---------- */
export const ACTION_CLAIM_NOTE = 'Note from Abhify: nothing was actually created or changed. The AI only wrote text; no action ran. '
  + 'To let Abhi do this, turn on Abhi actions in the Privacy Center and ask with a phrase like '
  + '"add event Dentist tomorrow at 9am" or "add goal …".';
const CLAIM_PATTERNS = [
  /\bi(?:'ve| have| just)\s+(?:successfully\s+)?(?:created|added|scheduled|set up|set|saved|booked|logged|started|deleted|removed|updated|cancell?ed|marked|checked off)\b/i,
  /^[\s>*_#✅✔-]*(?:task|to-?do|reminder|event|meeting|appointment|goal|habit|alarm|timer|focus session)s?\b[\s*_]*(?:(?:has been|have been|was|were|is now)\s*)?(?:successfully\s+)?(?:created|added|scheduled|set|saved|booked|started)\b/im,
  /\b(?:task|to-?do|reminder|event|meeting|appointment|goal|habit|alarm|timer)s?\b[^.!?\n]{0,40}?\b(?:has|have)\s+been\s+(?:successfully\s+)?(?:created|added|scheduled|saved|booked|set)\b/i,
];
export function claimsAction(text) { const t = String(text ?? ''); return CLAIM_PATTERNS.some((p) => p.test(t)); }
export function honestAnswer(answer, toolsUsed) {
  const a = String(answer ?? '');
  if ((toolsUsed && toolsUsed.length) || a.includes(ACTION_CLAIM_NOTE) || !claimsAction(a)) return [a, false];
  return [`${a.replace(/\s+$/, '')}\n\n> ${ACTION_CLAIM_NOTE}`, true];
}
/* ---------- 8.5 connections: explainable links between your items (same rule as backend/os_core.relate and Android OsCore.relate) ---------- */
export const STOP_WORDS = new Set(`that this with from have what your about they will would there their which when were been into more some than them
then these like just also only over such very make made each most other does here much many well could should after before because while
where being using used need want know help please thanks thank abhi abhify chat question answer hello okay sure yes`.split(/\s+/).filter(Boolean));
export const MAX_LINKS = 20;
function relWords(text) {
  return new Set((String(text ?? '').toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => w.length >= 4 && !STOP_WORDS.has(w) && !/^[0-9]+$/.test(w)));
}
const cmpStr = (x, y) => {                                     // by code point, as Python (not UTF-16 units)
  const a = Array.from(x, (c) => c.codePointAt(0)), b = Array.from(y, (c) => c.codePointAt(0));
  for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] - b[i];
  return a.length - b.length;
};
export function relate(items, limit = MAX_LINKS) {
  const its = (items || []).filter((it) => it && it.id).slice(0, 400);
  const ws = its.map((it) => relWords(`${it.title || ''} ${it.text || ''}`));
  const df = new Map();
  for (const w of ws) for (const x of w) df.set(x, (df.get(x) || 0) + 1);
  const cap = Math.max(2, Math.floor((its.length * 3) / 10));
  let links = [];
  for (let i = 0; i < its.length; i++) {
    for (let j = i + 1; j < its.length; j++) {
      const shared = [...ws[i]].filter((w) => ws[j].has(w) && df.get(w) >= 2 && df.get(w) <= cap);
      if (shared.length < 2) continue;
      shared.sort((x, y) => df.get(x) - df.get(y) || cmpStr(x, y));
      const top = shared.slice(0, 3);
      links.push({ a: its[i].id, b: its[j].id, score: shared.length, words: top, reason: `Both mention ${top.join(', ')}` });
    }
  }
  links.sort((x, y) => y.score - x.score || cmpStr(x.a, y.a) || cmpStr(x.b, y.b));
  links = links.slice(0, limit);
  const used = new Set(links.flatMap((l) => [l.a, l.b]));
  const out = {};
  for (const it of its) if (used.has(it.id)) out[it.id] = { kind: it.kind ?? null, title: it.title ?? null };
  return { links, items: out };
}
/* ---------- 9.2 Phase 3: the personal knowledge graph (same rules and cases as backend/os_core.graph and Android OsCore.graph) ---------- */
export const REL_LABEL = { in_project: 'is part of', for_project: 'is a goal for', for_goal: 'belongs to', for_skill: 'practises', in_workspace: 'is a note in' };
const KIND_ORDER = { yours: 0, recorded: 1, confirmed: 2, suggested: 3 };
export const GRAPH_MAX = 60;
const cp = (s, n) => Array.from(String(s)).slice(0, n).join('');       // n code points, as Python
const isObj = (x) => !!x && typeof x === 'object' && !Array.isArray(x);
export function pairKey(a, b) { return cmpStr(a, b) <= 0 ? `${a}|${b}` : `${b}|${a}`; }
export function cleanCorrections(c) {
  c = isObj(c) ? c : {};
  const added = (Array.isArray(c.added) ? c.added : []).filter((x) => isObj(x) && x.a && x.b && x.a !== x.b)
    .map((x) => ({ a: String(x.a), b: String(x.b), note: cp(x.note || '', 200) })).slice(0, 500);
  const keys = (v) => {                                   // "a|b" in either order (8.9 hid links in list order) -> one key, no repeats
    const out = [];
    for (const k of (Array.isArray(v) ? v : []).slice(0, 500)) {
      const s = String(k), i = s.indexOf('|');
      if (i < 0) continue;
      const a = s.slice(0, i), b = s.slice(i + 1);
      if (a && b && a !== b && !out.includes(pairKey(a, b))) out.push(pairKey(a, b));
    }
    return out;
  };
  return { added, confirmed: keys(c.confirmed), hidden: keys(c.hidden) };
}
export function graph(items, corrections = null, { q = '', kinds = null, since = null, until = null, focus = null, limit = GRAPH_MAX } = {}) {
  const its = (items || []).filter((it) => it && it.id).slice(0, 400);
  const by = new Map(its.map((it) => [it.id, it]));
  let c = cleanCorrections(corrections);
  const before = c.added.length + c.confirmed.length + c.hidden.length;
  const both = (k) => { const i = k.indexOf('|'); return by.has(k.slice(0, i)) && by.has(k.slice(i + 1)); };
  c = { added: c.added.filter((x) => by.has(x.a) && by.has(x.b)), confirmed: c.confirmed.filter(both), hidden: c.hidden.filter(both) };
  const pruned = before - (c.added.length + c.confirmed.length + c.hidden.length);
  const hidden = new Set(c.hidden), confirmed = new Set(c.confirmed);
  const out = new Map();
  const put = (a, b, kind, reason, score = 0, rel = null) => {
    const k = pairKey(a, b);
    if (hidden.has(k)) return;
    const cur = out.get(k);
    if (!cur || KIND_ORDER[kind] < KIND_ORDER[cur.kind]) {
      const i = k.indexOf('|');
      out.set(k, { a: k.slice(0, i), b: k.slice(i + 1), kind, reason, score, ...(rel ? { rel } : {}) });
    }
  };
  for (const x of c.added) put(x.a, x.b, 'yours', `Linked by you${x.note ? `: ${x.note}` : ''}`);
  for (const it of its) {
    for (const r of it.links || []) {
      const to = r && r.to, rel = r && r.rel;
      if (by.has(to) && to !== it.id) {
        const label = rel && Object.prototype.hasOwnProperty.call(REL_LABEL, rel) ? REL_LABEL[rel] : 'is linked to';
        put(it.id, to, 'recorded', `${it.title || it.id} ${label} ${by.get(to).title || to}`, 0, rel);
      }
    }
  }
  for (const l of relate(its, 1e6).links) put(l.a, l.b, confirmed.has(pairKey(l.a, l.b)) ? 'confirmed' : 'suggested', l.reason, l.score);
  const words = String(q || '').toLowerCase().match(/[a-z0-9]+/g) || [];
  const ks = new Set(kinds || []);
  const dated = since !== null && since !== undefined || until !== null && until !== undefined;
  const keep = (l) => {
    const ends = [by.get(l.a), by.get(l.b)];
    if (focus && focus !== l.a && focus !== l.b) return false;
    if (ks.size && !ends.some((e) => ks.has(e.kind))) return false;
    if (dated && !ends.some((e) => e.at !== undefined && e.at !== null && (since === null || since === undefined || e.at >= since) && (until === null || until === undefined || e.at <= until))) return false;
    if (words.length) { const hay = `${ends[0].title || ''} ${ends[1].title || ''} ${l.reason}`.toLowerCase(); if (!words.every((w) => hay.includes(w))) return false; }
    return true;
  };
  let links = [...out.values()].filter(keep).sort((x, y) => KIND_ORDER[x.kind] - KIND_ORDER[y.kind] || y.score - x.score || cmpStr(x.a, y.a) || cmpStr(x.b, y.b));
  const total = links.length;
  links = links.slice(0, limit);
  const used = [...new Set(links.flatMap((l) => [l.a, l.b]))].sort(cmpStr);
  const counts = {};
  for (const l of links) counts[l.kind] = (counts[l.kind] || 0) + 1;
  const itemsOut = {};
  for (const i of used) { const it = by.get(i); itemsOut[i] = { kind: it.kind ?? null, title: it.title ?? null, at: it.at ?? null }; }
  return { links, total, counts, corrections: c, pruned, items: itemsOut };
}
export { DAY };
