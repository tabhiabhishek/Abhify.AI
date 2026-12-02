/* 7.4 Focus Mode rules for the Web app: the same rules as backend/focus_core.py (shared cases in
   backend/tests/data/focus_cases.json). A session is timestamps, never a running timer, so it survives a reload. */

export const MIN = 60000, DAY = 86400000;
export const DEFAULTS = { focus: 25, short_break: 5, long_break: 15, long_every: 4 };
export const KINDS = ['focus', 'short_break', 'long_break'];

export function start(kind, minutes, now, sid, label = '', task = null) {
  if (!KINDS.includes(kind)) throw new Error('Unknown session type.');
  if (!(minutes >= 1 && minutes <= 240)) throw new Error('Choose between 1 and 240 minutes.');
  return { id: sid, kind, label: String(label || '').trim().slice(0, 120), task, planned_ms: Math.trunc(minutes) * MIN,
    started_at: now, paused_total_ms: 0, paused_at: null, ended_at: null, state: 'running' };
}
export function elapsed(s, now) {
  const end = s.ended_at !== null ? s.ended_at : (s.paused_at !== null ? s.paused_at : now);
  return Math.max(0, Math.min(s.planned_ms, end - s.started_at - s.paused_total_ms));
}
export function remaining(s, now) { return s.planned_ms - elapsed(s, now); }
export function settle(s, now) {
  if (s.state === 'running' && now - s.started_at - s.paused_total_ms >= s.planned_ms) return { ...s, state: 'completed', ended_at: s.started_at + s.paused_total_ms + s.planned_ms };
  return s;
}
export function pause(s, now) { s = settle(s, now); return s.state === 'running' ? { ...s, state: 'paused', paused_at: now } : s; }
export function resume(s, now) {
  if (s.state !== 'paused') return s;
  return { ...s, state: 'running', paused_total_ms: s.paused_total_ms + (now - s.paused_at), paused_at: null };
}
export function cancel(s, now) {
  s = settle(s, now);
  if (s.state === 'completed' || s.state === 'cancelled') return s;
  const paused = s.paused_total_ms + (s.paused_at !== null ? now - s.paused_at : 0);
  return { ...s, state: 'cancelled', ended_at: now, paused_total_ms: paused, paused_at: null };
}
export function nextKind(history, settings = {}) {
  const st = { ...DEFAULTS, ...settings };
  const done = history.filter((h) => h.state === 'completed');
  if (!done.length || done[done.length - 1].kind !== 'focus') return 'focus';
  let sinceLong = 0;
  for (let i = done.length - 1; i >= 0; i--) { if (done[i].kind === 'long_break') break; if (done[i].kind === 'focus') sinceLong++; }
  return sinceLong % st.long_every === 0 ? 'long_break' : 'short_break';
}
export function stats(history, now, offsetMin = 0) {
  const day = (ts) => Math.floor((ts + offsetMin * MIN) / DAY);
  const today = day(now), days = new Map();
  for (let i = 0; i < 7; i++) days.set(today - i, { minutes: 0, sessions: 0 });
  for (const h of history) {
    if (h.kind === 'focus' && h.state === 'completed' && h.ended_at !== null && h.ended_at !== undefined) {
      const d = days.get(day(h.ended_at));
      if (d) { d.minutes += Math.round(elapsed(h, h.ended_at) / MIN); d.sessions += 1; }
    }
  }
  const week = []; for (let i = 6; i >= 0; i--) week.push(days.get(today - i));
  return { today_minutes: days.get(today).minutes, today_sessions: days.get(today).sessions,
    week_minutes: week.reduce((a, x) => a + x.minutes, 0), week_sessions: week.reduce((a, x) => a + x.sessions, 0), week: week.map((x) => x.minutes) };
}
