/* 7.5 Personal Intelligence Hub rules for the Web app and the desktop Home: the same rules as backend/hub_core.py
   (shared cases in backend/tests/data/hub_cases.json). Pure functions; days are epoch days (1970-01-01 = a Thursday). */
import { expand } from './ics-core.js';

export const MIN = 60000, DAY = 86400000, EDIT_WINDOW_DAYS = 7;

export function dayOf(iso) { const [y, m, d] = String(iso).slice(0, 10).split('-').map(Number);
  if (!y || !m || !d) throw new Error('Use a YYYY-MM-DD date.');
  const t = Date.UTC(y, m - 1, d); const back = new Date(t);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== m - 1 || back.getUTCDate() !== d) throw new Error('Use a YYYY-MM-DD date.');
  return Math.round(t / DAY); }
export function isoOf(day) { return new Date(day * DAY).toISOString().slice(0, 10); }
export function today(now, offsetMin = 0) { return Math.floor((now + offsetMin * MIN) / DAY); }
export function weekday(day) { return (((day + 3) % 7) + 7) % 7; }
export function weekOf(day) { return Math.floor((day + 3) / 7); }
export function pct(done, total) { return Math.floor((done * 200 + total) / (2 * total)); }

// ---------------------------------------------------------------- goals
export function goalProgress(goal) {
  const ms = goal.milestones || [];
  if (ms.length) return pct(ms.filter((m) => m.done).length, ms.length);
  return Math.max(0, Math.min(100, Math.trunc(Number(goal.progress) || 0)));
}
export function validateGoal(goal) {
  const title = String(goal.title || '').trim();
  if (!title) throw new Error('Give the goal a title.');
  if (goal.target_date) dayOf(goal.target_date);
  if (!['active', 'done', 'archived'].includes(goal.status || 'active')) throw new Error('Unknown goal status.');
  return { ...goal, title: title.slice(0, 120), why: String(goal.why || '').trim().slice(0, 500) };
}

// ---------------------------------------------------------------- habits
export function isDue(habit, day) {
  const s = habit.schedule || { type: 'daily' };
  return s.type === 'weekdays' ? (s.days || []).includes(weekday(day)) : true;
}
export function validateHabit(habit) {
  const title = String(habit.title || '').trim();
  if (!title) throw new Error('Give the habit a name.');
  let s = habit.schedule || { type: 'daily' };
  if (s.type === 'weekdays') {
    const days = [...new Set((s.days || []).map((d) => Math.trunc(Number(d))))].sort((a, b) => a - b);
    if (!days.length || days.some((d) => !(d >= 0 && d <= 6))) throw new Error('Choose at least one weekday.');
    s = { type: 'weekdays', days };
  } else if (s.type === 'weekly') {
    const t = Math.trunc(Number(s.times) || 0);
    if (!(t >= 1 && t <= 7)) throw new Error('Choose between 1 and 7 times a week.');
    s = { type: 'weekly', times: t };
  } else if (s.type === 'daily') s = { type: 'daily' };
  else throw new Error('Unknown schedule.');
  return { ...habit, title: title.slice(0, 80), schedule: s };
}
export function canCheck(day, todayDay) { return todayDay - day >= 0 && todayDay - day <= EDIT_WINDOW_DAYS; }
export function toggle(checkins, iso, todayDay) {
  const d = dayOf(iso);
  if (!canCheck(d, todayDay)) throw new Error('Only today and the last 7 days can be changed.');
  const have = [...new Set(checkins)].sort(); const key = isoOf(d);
  return have.includes(key) ? have.filter((x) => x !== key) : [...have, key].sort();
}
export function habitStats(habit, todayDay) {
  const done = new Set((habit.checkins || []).map(dayOf));
  let created = habit.created ? dayOf(habit.created) : (done.size ? Math.min(...done) : todayDay);
  for (const d of done) created = Math.min(created, d);
  const s = habit.schedule || { type: 'daily' };
  const doneToday = done.has(todayDay);
  if (s.type === 'weekly') {
    const target = Math.trunc(s.times); const counts = new Map();
    for (const d of done) if (d <= todayDay) counts.set(weekOf(d), (counts.get(weekOf(d)) || 0) + 1);
    const thisWeek = weekOf(todayDay); const met = (w) => (counts.get(w) || 0) >= target;
    let w = met(thisWeek) ? thisWeek : thisWeek - 1; let current = 0;
    while (w >= weekOf(created) && met(w)) { current++; w--; }
    let best = 0, run = 0;
    for (let x = weekOf(created); x <= thisWeek; x++) { run = met(x) ? run + 1 : (x === thisWeek ? run : 0); best = Math.max(best, run); }
    return { unit: 'weeks', current, best, done_today: doneToday, due_today: (counts.get(thisWeek) || 0) < target && !doneToday,
      week_done: counts.get(thisWeek) || 0, week_target: target, rate_7: null, rate_30: null };
  }
  const dueDays = (lo, hi) => { const out = []; for (let d = Math.max(lo, created); d <= hi; d++) if (isDue(habit, d) && !(d === todayDay && !done.has(d))) out.push(d); return out; };
  let current = 0; let d = doneToday || !isDue(habit, todayDay) ? todayDay : todayDay - 1;
  while (d >= created) { if (isDue(habit, d)) { if (!done.has(d)) break; current++; } d--; }
  let best = 0, run = 0;
  for (const x of dueDays(created, todayDay)) { run = done.has(x) ? run + 1 : 0; best = Math.max(best, run); }
  const rate = (n) => { const ds = dueDays(todayDay - n + 1, todayDay); return ds.length ? pct(ds.filter((x) => done.has(x)).length, ds.length) : null; };
  return { unit: 'days', current, best, done_today: doneToday, due_today: isDue(habit, todayDay) && !doneToday,
    week_done: null, week_target: null, rate_7: rate(7), rate_30: rate(30) };
}

// ---------------------------------------------------------------- agenda
function wallMs(local) { const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?/.exec(local);
  return Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0)); }
function hhmm(ms) { const m = Math.floor((((ms % DAY) + DAY) % DAY) / MIN); return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; }
export function agenda(events, now, offsetMin = 0) {
  const t = today(now, offsetMin); const until = isoOf(t + 2); const out = [];
  for (const e of events) {
    const occ = expand(e, 5000, until);
    if (e.all_day) {
      const span = e.end ? Math.max(1, dayOf(e.end) - dayOf(e.start)) : 1;
      if (occ.some((o) => dayOf(o) <= t && t < dayOf(o) + span)) out.push({ title: e.title || '(no title)', all_day: true, start: null, end: null, location: e.location || '', _k: -1 });
      continue;
    }
    const dur = e.end ? wallMs(e.end) - wallMs(e.start) : 0;
    const shift = e.offset === null || e.offset === undefined ? 0 : (offsetMin - Math.trunc(e.offset)) * MIN;
    for (const o of occ) {
      const st = wallMs(o) + shift;
      if (Math.floor(st / DAY) === t) out.push({ title: e.title || '(no title)', all_day: false, start: hhmm(st), end: dur > 0 ? hhmm(st + dur) : null, location: e.location || '', _k: ((st % DAY) + DAY) % DAY });
    }
  }
  out.sort((a, b) => a._k - b._k || (a.title.toLowerCase() < b.title.toLowerCase() ? -1 : a.title.toLowerCase() > b.title.toLowerCase() ? 1 : 0));
  return out.map(({ _k, ...a }) => a);
}

// ---------------------------------------------------------------- briefing sections
const plural = (n, w) => (n === 1 ? `${n} ${w}` : `${n} ${w}s`);
const cmpStr = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
export function sections(inp) {
  const now = inp.now, off = inp.offset_min || 0; const t = today(now, off); const tIso = isoOf(t); const out = [];
  const sec = (id, title, items) => { if (items.length) out.push({ id, title, items }); };
  const ag = agenda(inp.events || [], now, off);
  let items = ag.slice(0, 6).map((a) => ({ text: (a.all_day ? 'All day · ' : a.start + (a.end ? '–' + a.end : '') + ' · ') + a.title, source: 'your imported calendar' }));
  if (ag.length > 6) items.push({ text: `+${ag.length - 6} more`, source: 'your imported calendar' });
  sec('agenda', "Today's agenda", items);
  const f = inp.focus;
  if (f && f.week_minutes) sec('focus', 'Focus', [{ text: `Today: ${f.today_minutes} min in ${plural(f.today_sessions, 'session')}`, source: 'Focus Mode' },
    { text: `Last 7 days: ${f.week_minutes} min`, source: 'Focus Mode' }]);
  const goals = (inp.goals || []).filter((g) => (g.status || 'active') === 'active')
    .sort((a, b) => cmpStr(a.target_date || '9999-12-31', b.target_date || '9999-12-31') || cmpStr(a.title.toLowerCase(), b.title.toLowerCase()));
  items = goals.slice(0, 3).map((g) => { const td = g.target_date; const due = !td ? '' : (td >= tIso ? ` · due ${td}` : ` · overdue since ${td}`);
    return { text: `${g.title} — ${goalProgress(g)}%${due}`, source: 'your goals' }; });
  if (goals.length > 3) items.push({ text: `+${goals.length - 3} more active`, source: 'your goals' });
  sec('goals', 'Goals', items);
  const habits = (inp.habits || []).filter((h) => !h.archived);
  if (habits.length) {
    const st = habits.map((h) => [h, habitStats(h, t)]);
    const todo = st.filter(([, s]) => s.due_today).map(([h]) => h.title); const done = st.filter(([, s]) => s.done_today).map(([h]) => h.title);
    items = [];
    if (todo.length) items.push({ text: 'Still to do today: ' + todo.join(', '), source: 'your habits' });
    if (done.length) items.push({ text: 'Done today: ' + done.join(', '), source: 'your habits' });
    if (!items.length) items.push({ text: 'Nothing due today.', source: 'your habits' });
    const streaks = st.filter(([, s]) => s.current >= 2).map(([h, s]) => [s.current, h.title, s.unit])
      .sort((a, b) => b[0] - a[0] || cmpStr(a[1].toLowerCase(), b[1].toLowerCase()));
    if (streaks.length) { const [n, title, unit] = streaks[0]; items.push({ text: `${title}: ${n}-${unit.slice(0, -1)} streak`, source: 'your habits' }); }
    sec('habits', 'Habits', items);
  }
  const study = (inp.study || []).filter((c) => c.total);
  sec('study', 'Study', study.slice(0, 3).map((c) => ({ text: `${c.title} — ${c.done}/${c.total} lessons` + ((c.streak || 0) >= 2 ? ` · ${c.streak}-day streak` : ''), source: 'Study courses' })));
  const mems = inp.memories;
  if (mems !== null && mems !== undefined) {
    const titles = new Set((inp.goals || []).map((g) => g.title.trim().toLowerCase()));
    const picked = mems.map((m) => String(m.text || '').trim()).filter((x) => x && !titles.has(x.toLowerCase())).slice(0, 2);
    sec('memories', 'From your memories', picked.map((x) => ({ text: x.length > 140 ? x.slice(0, 137) + '...' : x, source: 'saved memory (goal)' })));
  }
  return out;
}
