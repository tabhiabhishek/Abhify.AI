/* 9.8 Learning & Career: the shared rules (port of backend/learning_core.py; backend/tests/data/learning_cases.json pins
   both). Pure functions, no I/O: the four-button review scheduler with migration from the 7.2 ladder, the Due today
   queue with a daily cap, the forecast, review statistics, job gaps linked to the module that teaches them, and the
   dashboard series. Days are ISO strings ("2026-12-22"), counted in UTC so time zones can't shift them. */

export const GRADES = ['again', 'hard', 'good', 'easy'];
export const LEGACY_STEPS = [1, 3, 7, 14, 30];
export const EASE_START = 2.5, EASE_MIN = 1.3, EASE_MAX = 3.0;
export const MAX_DAYS = 180.0;
export const DAILY_CAP = 50;
export const LOG_MAX = 5000;
export const MATURE_DAYS = 21.0;

const DAY_MS = 86400000;
const toMs = (s) => { const [y, m, d] = s.split('-').map(Number); return Date.UTC(y, m - 1, d); };
const iso = (ms) => new Date(ms).toISOString().slice(0, 10);
const plus = (today, days) => iso(toMs(today) + days * DAY_MS);
const diffDays = (a, b) => Math.round((toMs(a) - toMs(b)) / DAY_MS);
const roundDays = (x) => Math.trunc(x + 0.5);

/* ---------------- review ---------------- */
export function srsState(card) {
  if (card.ease !== undefined && card.ease !== null) {
    return { interval: Number(card.interval || 0), ease: Number(card.ease), lapses: Number(card.lapses || 0), reviews: Number(card.reviews || 0) };
  }
  const t = Number(card.times_right || 0);
  let interval;
  if (card.done || t >= LEGACY_STEPS.length) interval = LEGACY_STEPS[LEGACY_STEPS.length - 1];
  else if (t > 0) interval = LEGACY_STEPS[t];
  else interval = 0;
  const lapses = Number(card.lapses || 0);
  return { interval, ease: EASE_START, lapses, reviews: t + lapses };
}

export function srsNext(state, grade, today) {
  if (!GRADES.includes(grade)) throw new Error('grade must be again, hard, good or easy');
  let i = Number(state.interval), e = Number(state.ease), lapses = Number(state.lapses);
  if (grade === 'again') { i = 0; e = Math.max(EASE_MIN, e - 0.20); lapses += 1; }
  else if (grade === 'hard') { i = Math.max(1, i * 1.2); e = Math.max(EASE_MIN, e - 0.15); }
  else if (grade === 'good') { i = i < 1 ? 1 : i < 3 ? 3 : i * e; }
  else { i = i < 1 ? 3 : i * e * 1.3; e = Math.min(EASE_MAX, e + 0.15); }
  i = Math.min(i, MAX_DAYS);
  const due = grade === 'again' ? today : plus(today, Math.max(1, roundDays(i)));
  return { interval: i, ease: e, lapses, reviews: Number(state.reviews) + 1, due };
}

export const legacyGrade = (correct) => (correct ? 'good' : 'again');

/** The fields saved after one answer (srsNext plus times_right and done for older readers); a quiz question missed for the
 *  first time comes back tomorrow, as before 9.8. */
export function reviewFields(card, grade, today, quiz = false) {
  const n = srsNext(srsState(card), grade, today);
  if (quiz && grade === 'again' && Math.trunc(Number(card.lapses) || 0) === 0) n.due = plus(today, 1);
  return { ...n, times_right: grade === 'again' ? 0 : Math.trunc(Number(card.times_right) || 0) + 1, done: false };
}
export const mature = (interval) => Number(interval) >= MATURE_DAYS;

export function dueQueue(items, today, cap = DAILY_CAP) {
  const due = items.filter((it) => !it.retired && (it.due === null || it.due === undefined || it.due <= today))
    .sort((a, b) => ((a.due || '') < (b.due || '') ? -1 : (a.due || '') > (b.due || '') ? 1 : String(a.id) < String(b.id) ? -1 : String(a.id) > String(b.id) ? 1 : 0));
  return { today: due.slice(0, cap).map((it) => String(it.id)), waiting: Math.max(0, due.length - cap) };
}

export function forecast(items, today, days = 30) {
  const out = new Array(days).fill(0);
  for (const it of items) {
    if (it.retired) continue;
    const k = it.due === null || it.due === undefined ? 0 : diffDays(it.due, today);
    if (k < days) out[Math.max(0, k)] += 1;
  }
  return out;
}

export const logAppend = (log, entry, cap = LOG_MAX) => [...log, entry].slice(-cap);

export function reviewStats(log, today) {
  const age = log.map((e) => diffDays(today, e.day));
  const last30 = log.filter((_, k) => age[k] >= 0 && age[k] < 30);
  const days = new Set(log.map((e) => e.day));
  let streak = 0, d = days.has(today) ? today : plus(today, -1);
  while (days.has(d)) { streak += 1; d = plus(d, -1); }
  const kept = last30.filter((e) => e.grade !== 'again').length;
  return { today: age.filter((a) => a === 0).length, last_7: age.filter((a) => a >= 0 && a < 7).length, last_30: last30.length,
    retention_30: last30.length ? Math.round(100 * kept / last30.length) : null, streak };
}

/* ---------------- "what do I still need for this job?" ---------------- */
const lt = (a, b) => { for (let k = 0; k < a.length; k++) { if (a[k] < b[k]) return true; if (a[k] > b[k]) return false; } return false; };

export function moduleForSkill(skill, tracks, jobSkills = [], started = []) {
  const s = String(skill ?? '').trim().toLowerCase();
  if (!s) return null;
  const job = new Set(jobSkills.map((x) => String(x).trim().toLowerCase()));
  let best = null, key = null;
  tracks.forEach((tr, ti) => {
    if (tr.hidden && !started.includes(tr.id)) return;                   // 10.1.0-dev.3: a retired bundle only for those who started it
    const covers = new Set(tr.modules.flatMap((m) => (m.skills || []).map((k) => k.toLowerCase())));
    let affinity = 0; for (const j of job) if (covers.has(j)) affinity += 1;
    tr.modules.forEach((m, mi) => {
      const ms = (m.skills || []).map((k) => k.toLowerCase());
      if (!ms.includes(s)) return;
      const k = [started.includes(tr.id) ? 0 : 1, -affinity, String(m.title || '').toLowerCase().includes(s) ? 0 : 1, ms.length, ti, mi];
      if (key === null || lt(k, key)) { best = { track: tr.id, module: m.id, track_title: tr.title || tr.id, module_title: m.title || m.id }; key = k; }
    });
  });
  return best;
}
/** dev.4: the skills a job asks for that you don't have yet (required first, missing before weak), each with the module
 *  that teaches it best and your course for that track (null: not started). */
export function jobGaps(match, tracks, courses = []) {
  const req = match.required || [], pref = match.preferred || [];
  const job = [...req, ...pref].map((r) => r.skill);
  const started = [], byTrack = {};
  for (const c of courses) if (c.track && !(c.track in byTrack)) { byTrack[c.track] = c.id; started.push(c.track); }
  const rows = [], seen = new Set();
  for (const [isReq, part] of [[true, req], [false, pref]]) {
    for (const r of part) { if (r.status === 'have' || seen.has(r.skill)) continue; seen.add(r.skill); rows.push([isReq, r]); }
  }
  const key = ([isReq, r]) => (isReq ? 0 : 2) + (r.status !== 'missing' ? 1 : 0);
  rows.sort((a, b) => key(a) - key(b));                         // stable, as Python's sort
  return rows.map(([isReq, r]) => {
    const link = moduleForSkill(r.skill, tracks, job, started);
    return { skill: r.skill, status: r.status ?? null, score: r.score ?? null, required: isReq, link, course_id: link ? (byTrack[link.track] ?? null) : null };
  });
}

/* ---------- course practice interview (dev.3) ---------- */
function roundRobin(groups) {
  const out = [];
  for (let k = 0; groups.some((g) => k < g.length); k++) for (const g of groups) if (k < g.length) out.push(g[k]);
  return out;
}

/** The questions of a practice interview for a course (or one module): written questions not asked before first, spread
 *  across modules; a course without written questions gets one per lesson; about one STAR question in four. */
export function interviewQuestions(bank, track, modules, moduleId = null, count = 6, asked = [], competencies = [], sessionNo = 0) {
  count = Math.max(3, Math.min(12, Math.trunc(Number(count) || 6)));
  const mods = modules.filter((m) => moduleId == null || m.id === moduleId);
  const titles = Object.fromEntries(modules.map((m) => [m.id, m.title ?? m.id]));
  const written = ((bank.courses || {})[track || ''] || []).filter((q) => q.module in titles);
  let pool = written.filter((q) => moduleId == null || q.module === moduleId)
    .map((q) => ({ kind: 'technical', id: q.id, module: q.module, skill: titles[q.module], question: q.q, outline: [...(q.outline || [])] }));
  if (!pool.length) {
    pool = mods.flatMap((m) => (m.lessons || []).map((l) => ({ kind: 'technical', id: `lesson:${l.id}`, module: m.id, skill: titles[m.id],
      question: `Explain ${l.title}, and give an example of where you would use it.`, outline: [] })));
  }
  const seen = new Set(asked), order = mods.map((m) => m.id);
  const groups = (qs) => order.map((mid) => qs.filter((q) => q.module === mid));
  const ranked = [...roundRobin(groups(pool.filter((q) => !seen.has(q.id)))), ...roundRobin(groups(pool.filter((q) => seen.has(q.id))))];
  const comps = [...competencies];
  const nBeh = comps.length ? Math.min(comps.length, Math.max(1, Math.trunc(count / 4))) : 0;
  const tech = ranked.slice(0, count - nBeh);
  const beh = Array.from({ length: nBeh }, (_, k) => { const c = comps[(sessionNo + k) % comps.length]; return { kind: 'behavioural', competency: c.id, question: c.question }; });
  const out = []; let b = 0;
  tech.forEach((q, k) => { out.push(q); if ((k + 1) % 3 === 0 && b < beh.length) out.push(beh[b++]); });
  return [...out, ...beh.slice(b)];
}

export const gapLinks =(gaps, tracks, jobSkills = [], started = []) => gaps.map((g) => ({ skill: g, link: moduleForSkill(g, tracks, jobSkills, started) }));

/* ---------------- dashboard series ---------------- */
export function daySeries(events, today, days) {
  const counts = new Map();
  for (const e of events) counts.set(e.day, (counts.get(e.day) || 0) + Number(e.n ?? 1));
  const out = [];
  for (let k = days - 1; k >= 0; k--) { const d = plus(today, -k); out.push({ day: d, n: counts.get(d) || 0 }); }
  return out;
}
export function weekSeries(events, today, weeks) {
  const days = daySeries(events, today, weeks * 7), out = [];
  for (let w = 0; w < weeks; w++) out.push({ start: days[w * 7].day, n: days.slice(w * 7, (w + 1) * 7).reduce((a, d) => a + d.n, 0) });
  return out;
}
export const heatLevel = (n) => (n <= 0 ? 0 : n <= 2 ? 1 : n <= 5 ? 2 : n <= 9 ? 3 : 4);
export const calendar = (events, today, weeks = 12) => daySeries(events, today, weeks * 7).map((d) => ({ ...d, level: heatLevel(d.n) }));

/** A chart's text for screen readers. */
export function barsText(series, what, key = 'day') {
  const total = series.reduce((a, x) => a + x.n, 0);
  if (!total) return `${what}: none yet.`;
  const top = series.reduce((b, x) => (x.n > b.n ? x : b), series[0]);
  return `${what}: ${total} in all, most on ${top[key]} (${top.n}).`;
}

/** dev.5 Learning progress: one view across courses from the user's own records. */
export function dashboard(inp, today) {
  const log = inp.review_log || [], items = inp.review_items || [];
  const reviews = log.map((e) => ({ day: e.day, n: 1 }));
  const lessons = (inp.lesson_days || []).map((d) => ({ day: d, n: 1 }));
  const ivs = (inp.interviews || []).filter((x) => x.percent != null).map((x, k) => [x, k])
    .sort((a, b) => (a[0].day < b[0].day ? -1 : a[0].day > b[0].day ? 1 : a[1] - b[1])).map(([x]) => x);   // stable, as Python
  const counts = {};
  for (const e of [...reviews, ...lessons, ...ivs.map((x) => ({ day: x.day, n: 1 }))]) counts[e.day] = (counts[e.day] || 0) + e.n;
  for (const d of new Set(inp.active_days || [])) if (!(d in counts)) counts[d] = 1;
  const cal = calendar(Object.entries(counts).map(([day, n]) => ({ day, n })), today);
  const perDay = daySeries(reviews, today, 14), perWeek = weekSeries(lessons, today, 8), q = dueQueue(items, today);
  const groups = new Map();
  for (const x of ivs) {
    if (!groups.has(x.course)) groups.set(x.course, { course: x.course, title: x.title || x.course, scores: [] });
    groups.get(x.course).scores.push(Math.trunc(x.percent));
  }
  const interviews = [...groups.values()].map((g) => { const s = g.scores.slice(-10); return { ...g, scores: s, trend: trend(s, 5) }; });
  const courses = (inp.courses || []).map((c) => ({ id: c.id, title: c.title, done: Math.trunc(c.done), total: Math.trunc(c.total),
    percent: Math.trunc(c.total) ? roundDays((100 * Math.trunc(c.done)) / Math.trunc(c.total)) : 0 }));
  const active = cal.filter((d) => d.n > 0).length;
  return {
    courses,
    reviews: { due: q.today.length, waiting: q.waiting, stats: reviewStats(log, today), forecast: forecast(items, today, 30), per_day: perDay,
      per_day_text: barsText(perDay, 'Reviews per day, last 14 days') },
    lessons: { per_week: perWeek, per_week_text: barsText(perWeek, 'Lessons finished per week, last 8 weeks', 'start'), total: lessons.length },
    interviews, calendar: cal, active_days: active, calendar_text: `Active on ${active} of the last 84 days.`,
  };
}

export function trend(values, tolerance) {
  if (values.length < 2) return null;
  const h = Math.floor(values.length / 2);
  const a = values.slice(0, h).reduce((x, y) => x + y, 0) / h;
  const b = values.slice(h).reduce((x, y) => x + y, 0) / (values.length - h);
  return b - a > tolerance ? 'up' : a - b > tolerance ? 'down' : 'flat';
}
