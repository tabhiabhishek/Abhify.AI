/* actions-core.js: 7.8 Personal AI Agents ("Abhi actions") rules (pure). Same rules as backend/actions_core.py and Android
   agent/ActionsCore.kt; shared cases in backend/tests/data/actions_cases.json. Proposals come only from fixed phrase patterns
   on the user's own words; nothing is proposed without the permission and that action type's switch (all off by default). */
import { dayOf, isoOf, DAY } from './hub-core.js';

export const ACTIONS = {
  'goal.create': { label: 'Create a goal', platforms: ['windows', 'android', 'web'], undo: 'goal.delete' },
  'habit.create': { label: 'Add a habit', platforms: ['windows', 'android', 'web'], undo: 'habit.delete' },
  'habit.check': { label: 'Check off a habit for today', platforms: ['windows', 'android', 'web'], undo: 'habit.uncheck' },
  'focus.start': { label: 'Start a focus session', platforms: ['windows', 'android', 'web'], undo: 'focus.cancel' },
  'calendar.add': { label: 'Add a calendar event', platforms: ['windows', 'android', 'web'], undo: 'calendar.delete' },
  'task.create': { label: 'Add a to-do', platforms: ['android'], undo: 'task.delete' },
  'memory.save': { label: 'Save a memory you dictate', platforms: ['windows', 'android', 'web'], undo: 'memory.delete' },
};
export const STATUSES = ['done', 'declined', 'undone', 'failed'];
export const LOG_MAX = 500, UNDO_DAYS = 7, FOCUS_DEFAULT = 25, FOCUS_MAX = 180, EVENT_DEFAULT = 60;
const DATE = '(?<date>\\d{4}-\\d{2}-\\d{2}|today|tomorrow)';
const P_GOAL = new RegExp(`^(?:add|create|new|set)\\s+(?:a\\s+)?(?:new\\s+)?goal\\s*:?\\s+(?<title>.+?)(?:\\s+by\\s+${DATE})?$`, 'i');
const P_HABIT = /^(?:add|create|new|start)\s+(?:a\s+)?(?:new\s+)?(?:daily\s+)?habit\s*:?\s+(?<title>.+)$/i;
const P_CHECK = /^(?:check(?:\s+off)?|tick(?:\s+off)?|mark|complete)\s+(?:the\s+|my\s+)?habit\s*:?\s+(?<title>.+?)(?:\s+(?:as\s+)?done)?$/i;
const P_FOCUS = /^(?<start>start\s+)?(?:a\s+)?focus(?:\s+session)?(?:\s+for)?(?:\s+(?<min>\d{1,3})\s*(?:m|min|mins|minutes))?(?:\s+on\s+(?<label>.+))?$/i;
const P_EVENT = new RegExp(`^(?:add|create|schedule|new)\\s+(?:an?\\s+)?(?:event|meeting|appointment)\\s*:?\\s+(?<title>.+?)\\s+(?:on\\s+)?${DATE}`
  + '(?:\\s+at\\s+(?<time>\\d{1,2}(?::\\d{2})?\\s*(?:am|pm)?))?(?:\\s+for\\s+(?<dur>\\d{1,3})\\s*(?<unit>m|min|mins|minutes|h|hr|hrs|hour|hours))?$', 'i');
const P_TASK = new RegExp(`^(?:add|create|new)\\s+(?:a\\s+)?(?:to-?do|task)\\s*:?\\s+(?<title>.+?)(?:\\s+(?:due|by)\\s+${DATE})?$`, 'i');
const P_MEMORY = /^save\s+(?:a\s+|this\s+)?(?:as\s+a\s+)?memory\s*:?\s+(?<text>.+)$/i;
const P_LEAD = /^(?:(?:hey|ok|okay)\s+)?(?:abhi\s*[,:]?\s+)?(?:please\s+)?/i;
const P_TIME = /^(?<h>\d{1,2})(?::(?<m>\d{2}))?\s*(?<ap>am|pm)?$/i;
const squash = (s) => String(s ?? '').split(/\s+/).filter(Boolean).join(' ');
const pad = (n) => String(n).padStart(2, '0');

export function normalize(text) { return squash(text).replace(P_LEAD, '').replace(/[.!]+$/, '').trim(); }

function dayWord(word, today) {
  if (!word) return null;
  const w = word.toLowerCase();
  if (w === 'today') return today;
  if (w === 'tomorrow') return today + 1;
  return dayOf(word);
}

function clock(s) {
  if (!s) return null;
  const m = P_TIME.exec(s.trim()); if (!m) return null;
  let h = Number(m.groups.h); const mi = Number(m.groups.m || 0), ap = (m.groups.ap || '').toLowerCase();
  if (ap) { if (h < 1 || h > 12) return null; h = (h === 12 ? 0 : h) + (ap === 'pm' ? 12 : 0); }
  if (h > 23 || mi > 59) return null;
  return h * 60 + mi;
}

export function hhmm(minutes) { return `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`; }
const title = (s, n = 120) => squash(s).slice(0, n);

export function parse(text, today, platform, enabled = null) {
  const t = normalize(text);
  if (!t || t.length > 600) return null;
  const ok = Object.keys(ACTIONS).filter((a) => ACTIONS[a].platforms.includes(platform) && (enabled === null || enabled === undefined || enabled.includes(a)));
  let p = null, m;
  try {
    if ((m = P_EVENT.exec(t)) && ok.includes('calendar.add')) {
      const g = m.groups, start = clock(g.time);
      if (g.time && start === null) return null;
      let dur = null;
      if (start !== null) {
        dur = EVENT_DEFAULT;
        if (g.dur) dur = Number(g.dur) * (g.unit.toLowerCase().startsWith('h') ? 60 : 1);
        if (dur < 1 || dur > 24 * 60) return null;
      }
      p = { action: 'calendar.add', params: { title: title(g.title), date: isoOf(dayWord(g.date, today)), start_min: start, minutes: dur } };
    } else if ((m = P_GOAL.exec(t)) && ok.includes('goal.create')) {
      const d = dayWord(m.groups.date, today);
      p = { action: 'goal.create', params: { title: title(m.groups.title), target_date: d !== null ? isoOf(d) : null } };
    } else if ((m = P_CHECK.exec(t)) && ok.includes('habit.check')) {
      p = { action: 'habit.check', params: { title: title(m.groups.title, 80), day: isoOf(today) } };
    } else if ((m = P_HABIT.exec(t)) && ok.includes('habit.create')) {
      p = { action: 'habit.create', params: { title: title(m.groups.title, 80), schedule: { type: 'daily' } } };
    } else if ((m = P_FOCUS.exec(t)) && ok.includes('focus.start') && (m.groups.start || m.groups.min)) {
      const mins = Number(m.groups.min || FOCUS_DEFAULT);
      if (mins < 1 || mins > FOCUS_MAX) return null;
      p = { action: 'focus.start', params: { minutes: mins, label: title(m.groups.label, 80) } };
    } else if ((m = P_TASK.exec(t)) && ok.includes('task.create')) {
      const d = dayWord(m.groups.date, today);
      p = { action: 'task.create', params: { title: title(m.groups.title), due: d !== null ? isoOf(d) : null } };
    } else if ((m = P_MEMORY.exec(t)) && ok.includes('memory.save')) {
      p = { action: 'memory.save', params: { text: squash(m.groups.text).slice(0, 500) } };
    }
  } catch { return null; }                                    // an impossible date such as 2026-02-30
  if (!p) return null;
  if (!(p.params.title || p.params.text || p.action === 'focus.start')) return null;
  return { ...p, preview: preview(p.action, p.params), risk: 'reversible' };
}

export function preview(action, q) {
  switch (action) {
    case 'goal.create': return `Create the goal "${q.title}"` + (q.target_date ? ` with target date ${q.target_date}` : '');
    case 'habit.create': return `Add the daily habit "${q.title}"`;
    case 'habit.check': return `Check off the habit "${q.title}" for today (${q.day})`;
    case 'focus.start': return `Start a ${q.minutes}-minute focus session` + (q.label ? ` on "${q.label}"` : '');
    case 'calendar.add': return `Add the event "${q.title}" on ${q.date}` + (q.start_min !== null && q.start_min !== undefined ? ` at ${hhmm(q.start_min)} for ${q.minutes} min` : ' (all day)');
    case 'task.create': return `Add the to-do "${q.title}"` + (q.due ? ` due ${q.due}` : '');
    case 'memory.save': return `Save this memory: "${q.text}"`;
    default: throw new Error('Unknown action.');
  }
}

export function resolveHabit(q0, habits) {
  const q = squash(q0).toLowerCase();
  const act = habits.filter((h) => !h.archived);
  const exact = act.filter((h) => squash(h.title).toLowerCase() === q);
  if (exact.length === 1) return { id: exact[0].id, candidates: [exact[0].title] };
  const near = act.filter((h) => q && (squash(h.title).toLowerCase().includes(q) || q.includes(squash(h.title).toLowerCase())));
  return { id: near.length === 1 ? near[0].id : null, candidates: (exact.length ? exact : near).map((h) => h.title).slice(0, 5) };
}

const icsText = (s) => s.replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n');
function stamp(day, minute) { const iso = isoOf(day).replace(/-/g, ''); return minute === null ? iso : `${iso}T${pad(Math.floor(minute / 60))}${pad(minute % 60)}00`; }

export function icsOf(q, uid) {
  const d = dayOf(q.date);
  let start, end;
  if (q.start_min === null || q.start_min === undefined) { start = `DTSTART;VALUE=DATE:${stamp(d, null)}`; end = `DTEND;VALUE=DATE:${stamp(d + 1, null)}`; }
  else { const e = q.start_min + q.minutes; start = `DTSTART:${stamp(d, q.start_min)}`; end = `DTEND:${stamp(d + Math.floor(e / 1440), e % 1440)}`; }
  return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Abhify.AI//Abhi actions//EN', 'BEGIN:VEVENT', `UID:${uid}`, `SUMMARY:${icsText(q.title)}`, start, end, 'END:VEVENT', 'END:VCALENDAR', ''].join('\r\n');
}

export function defaultSettings() { return { schema: 1, enabled: Object.fromEntries(Object.keys(ACTIONS).map((a) => [a, false])) }; }

export function enabledActions(settings, platform, permission) {
  if (!permission) return [];
  const en = (settings && settings.enabled) || {};
  return Object.keys(ACTIONS).filter((a) => ACTIONS[a].platforms.includes(platform) && en[a] === true);
}

export function logEntry(id, action, status, at, ref = null) {
  if (!ACTIONS[action]) throw new Error('Unknown action.');
  if (!STATUSES.includes(status)) throw new Error('Unknown status.');
  return { id: String(id).slice(0, 40), action, status, at: Math.trunc(at), ref: ref === null || ref === undefined ? null : String(ref).slice(0, 80) };
}
export function append(log, entry) { return [...log, entry].slice(-LOG_MAX); }
export function canUndo(entry, now) { return entry.status === 'done' && !!entry.ref && now - Number(entry.at || 0) <= UNDO_DAYS * DAY; }
export function mark(log, id, status) {
  if (!STATUSES.includes(status)) throw new Error('Unknown status.');
  return log.map((e) => (e.id === id ? { ...e, status } : e));
}
