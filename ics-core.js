/* 7.4 local calendar import for the Web app: the same rules as backend/ics_core.py (shared cases in
   backend/tests/data/ics_cases.json). Pure: no network, no storage. Wall-clock times are handled as UTC arithmetic so the
   browser's own time zone never changes the result; TZIDs are resolved only from the file's VTIMEZONE (like Windows/Android). */

export const MAX_EVENTS = 5000;
const DAYS = { MO: 0, TU: 1, WE: 2, TH: 3, FR: 4, SA: 5, SU: 6 };
const MIN = 60000, DAY = 86400000;

export function unfold(text) {
  const out = [];
  for (const raw of String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')) {
    if ((raw[0] === ' ' || raw[0] === '\t') && out.length) out[out.length - 1] += raw.slice(1);
    else if (raw.trim()) out.push(raw);
  }
  return out;
}
export function splitLine(line) {
  const i = line.indexOf(':'), head = i >= 0 ? line.slice(0, i) : line, value = i >= 0 ? line.slice(i + 1) : '';
  const parts = head.split(';'), params = {};
  for (const p of parts.slice(1)) { const j = p.indexOf('='); const k = (j >= 0 ? p.slice(0, j) : p).toUpperCase(); params[k] = (j >= 0 ? p.slice(j + 1) : '').replace(/^"|"$/g, ''); }
  return [parts[0].toUpperCase(), params, value];
}
export function unescape(v) { return String(v).replace(/\\([nN\\;,])/g, (_, c) => (c === 'n' || c === 'N' ? '\n' : c)); }
export function parseOffset(s) {
  s = s.trim(); const sign = s.startsWith('-') ? -1 : 1; s = s.replace(/^[+-]+/, '');
  return sign * (Number(s.slice(0, 2)) * 60 + Number(s.slice(2, 4)) + (s.length >= 6 ? Number(s.slice(4, 6)) / 60 : 0));
}
/** "20261201T093000" -> wall-clock ms (as if UTC). */
function wall(v) { return Date.UTC(+v.slice(0, 4), +v.slice(4, 6) - 1, +v.slice(6, 8), +v.slice(9, 11), +v.slice(11, 13), +v.slice(13, 15)); }
const iso = (ms) => new Date(ms).toISOString().slice(0, 19);
const isoDate = (ms) => new Date(ms).toISOString().slice(0, 10);
const dateMs = (d) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10));
const wd = (ms) => (new Date(ms).getUTCDay() + 6) % 7;          // Monday = 0

function nthWeekday(year, month, byday) {
  const m = /^([+-]?\d*)([A-Z]{2})$/.exec(byday);
  const n = m && m[1] !== '' && m[1] !== '+' && m[1] !== '-' ? Number(m[1]) : 1;
  const want = m ? DAYS[m[2]] : 6;
  if (n > 0) { let d = Date.UTC(year, month - 1, 1); d += ((want - wd(d) + 7) % 7) * DAY; return d + (n - 1) * 7 * DAY; }
  const last = Date.UTC(year, month, 1) - DAY;                 // Date.UTC rolls month 12 -> next January
  return last - ((wd(last) - want + 7) % 7) * DAY - (-n - 1) * 7 * DAY;
}
function onsets(comp, year) {
  const start = comp.dtstart, rule = comp.rrule;
  if (!rule) return [start];
  const r = Object.fromEntries(rule.split(';').filter((p) => p.includes('=')).map((p) => [p.slice(0, p.indexOf('=')), p.slice(p.indexOf('=') + 1)]));
  if (r.FREQ !== 'YEARLY' || !('BYMONTH' in r)) return [start];
  const sy = new Date(start).getUTCFullYear(), tod = start - Date.UTC(sy, new Date(start).getUTCMonth(), new Date(start).getUTCDate());
  const out = [];
  for (const y of [year - 1, year]) { if (y < sy) continue; out.push(nthWeekday(y, Number(r.BYMONTH), r.BYDAY || '1SU') + tod); }
  return out;
}
export function tzOffset(tz, local) {
  let best = null, bestOff = null;
  const year = new Date(local).getUTCFullYear();
  for (const c of tz.components) for (const o of onsets(c, year)) if (o <= local && (best === null || o > best)) { best = o; bestOff = c.to; }
  if (bestOff === null) return [...tz.components].sort((a, b) => a.dtstart - b.dtstart)[0].frm;
  return bestOff;
}
export function parseDuration(v) {
  const m = /^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$/.exec(String(v).trim());
  if (!m) return null;
  const [w, d, h, mi, s] = m.slice(2).map((x) => (x ? Number(x) : 0));
  return (m[1] === '-' ? -1 : 1) * (((w * 7 + d) * 24 + h) * 3600 + mi * 60 + s) * 1000;
}
function when(value, params, tzs) {
  const v = value.trim();
  if (params.VALUE === 'DATE' || /^\d{8}$/.test(v)) return { all_day: true, date: `${v.slice(0, 4)}-${v.slice(4, 6)}-${v.slice(6, 8)}` };
  const loc = wall(v);
  if (Number.isNaN(loc)) throw new Error('ValueError');
  if (v.endsWith('Z')) return { all_day: false, local: iso(loc), offset: 0, utc: loc, tzid: 'UTC' };
  const tzid = params.TZID;
  if (tzid && tzs[tzid]) { const off = tzOffset(tzs[tzid], loc); return { all_day: false, local: iso(loc), offset: off, utc: loc - off * MIN, tzid }; }
  return { all_day: false, local: iso(loc), offset: null, utc: null, tzid: tzid ?? null, tz_unresolved: Boolean(tzid) };
}
export function key(ev) { return ev.uid ? `uid:${ev.uid}` : `h:${[String(ev.title || '').toLowerCase().trim(), String(ev.start), String(ev.end)].join('|')}`; }
function shift(w, d) {
  if (w.all_day) return { all_day: true, date: isoDate(dateMs(w.date) + d) };
  return { ...w, local: iso(Date.parse(w.local + 'Z') + d), utc: w.utc === null || w.utc === undefined ? null : w.utc + d };
}
function event(cur, tzs, n) {
  const p = {};
  for (const [prop, params, value] of cur.props) if (!(prop in p)) p[prop] = [params, value];
  if ('RECURRENCE-ID' in p) return [null, { index: n, message: 'A changed occurrence of a repeating event was skipped (the series itself is imported).' }];
  if (!('DTSTART' in p)) return [null, { index: n, message: 'An event without a start time was skipped.' }];
  let start, end;
  try {
    start = when(p.DTSTART[1], p.DTSTART[0], tzs);
    if ('DTEND' in p) end = when(p.DTEND[1], p.DTEND[0], tzs);
    else if ('DURATION' in p && parseDuration(p.DURATION[1]) !== null) end = shift(start, parseDuration(p.DURATION[1]));
    else end = shift(start, start.all_day ? DAY : 0);
  } catch (e) { return [null, { index: n, message: `An event with an unreadable date was skipped (${e.message || 'ValueError'}).` }]; }
  const title = (unescape((p.SUMMARY || [{}, ''])[1]).trim() || '(no title)').slice(0, 300);
  const ev = { uid: ((p.UID || [{}, ''])[1].trim() || null), title, description: unescape((p.DESCRIPTION || [{}, ''])[1]).slice(0, 5000),
    location: unescape((p.LOCATION || [{}, ''])[1]).slice(0, 300), all_day: start.all_day, start: start.date || start.local, end: end.date || end.local,
    start_utc: start.utc ?? null, end_utc: end.utc ?? null, offset: start.offset ?? null, tzid: start.tzid ?? null,
    tz_unresolved: Boolean(start.tz_unresolved), rrule: p.RRULE ? p.RRULE[1] : null };
  if (ev.end_utc !== null && ev.start_utc !== null && ev.end_utc < ev.start_utc) return [null, { index: n, message: `"${title}" ends before it starts and was skipped.` }];
  ev.key = key(ev);
  return [ev, null];
}
export function parse(text) {
  const lines = unfold(text);
  if (!lines.length || !lines.some((l) => l.toUpperCase().startsWith('BEGIN:VCALENDAR'))) return { events: [], errors: [{ index: null, message: "This file isn't an iCalendar (.ics) file." }], name: null };
  const tzs = {}, events = [], errors = [], stack = [];
  let cur = {}, comp = {}, tz = {}, name = null, n = 0;
  for (const line of lines) {
    const [prop, params, value] = splitLine(line);
    if (prop === 'BEGIN') {
      const v = value.toUpperCase(); stack.push(v);
      if (v === 'VEVENT') cur = { props: [] }; else if (v === 'VTIMEZONE') tz = { id: null, components: [] };
      else if ((v === 'STANDARD' || v === 'DAYLIGHT') && stack.includes('VTIMEZONE')) comp = {};
      continue;
    }
    if (prop === 'END') {
      const top = stack.pop();
      if (top === 'VEVENT') {
        n += 1; const [ev, err] = event(cur, tzs, n);
        if (err) errors.push(err); else if (ev) events.push(ev);
        if (events.length >= MAX_EVENTS) { errors.push({ index: n, message: `Only the first ${MAX_EVENTS} events were read.` }); break; }
      } else if ((top === 'STANDARD' || top === 'DAYLIGHT') && comp.dtstart !== undefined) tz.components.push(comp);
      else if (top === 'VTIMEZONE' && tz.id && tz.components.length) tzs[tz.id] = tz;
      continue;
    }
    const where = stack.length ? stack[stack.length - 1] : null;
    if (where === 'VEVENT') cur.props.push([prop, params, value]);
    else if (where === 'VTIMEZONE' && prop === 'TZID') tz.id = value.trim();
    else if (where === 'STANDARD' || where === 'DAYLIGHT') {
      if (prop === 'DTSTART') comp.dtstart = wall(value.trim()); else if (prop === 'TZOFFSETTO') comp.to = parseOffset(value);
      else if (prop === 'TZOFFSETFROM') comp.frm = parseOffset(value); else if (prop === 'RRULE') comp.rrule = value.trim();
    } else if (where === 'VCALENDAR' && prop === 'X-WR-CALNAME') name = unescape(value);
  }
  for (const z of Object.values(tzs)) for (const c of z.components) { if (c.frm === undefined) c.frm = c.to ?? 0; if (c.to === undefined) c.to = c.frm ?? 0; }
  return { events, errors, name };
}
export function expand(ev, limit = 20, until = null) {
  const first = ev.start;
  if (!ev.rrule) return [first];
  const r = Object.fromEntries(ev.rrule.split(';').filter((x) => x.includes('=')).map((x) => [x.slice(0, x.indexOf('=')), x.slice(x.indexOf('=') + 1)]));
  const freq = r.FREQ || '', interval = Math.max(1, Number(r.INTERVAL || '1'));
  const count = /^\d+$/.test(r.COUNT || '') ? Number(r.COUNT) : null;
  const stop = r.UNTIL || (until ? until.replace(/-/g, '') : null);
  const isDate = ev.all_day;
  const base = isDate ? dateMs(first) : Date.parse(first + 'Z');
  const fmt = isDate ? isoDate : iso;
  const stopMs = stop ? Date.UTC(+stop.slice(0, 4), +stop.slice(4, 6) - 1, +stop.slice(6, 8)) + DAY : null;
  const days = freq === 'WEEKLY' ? (r.BYDAY || '').split(',').map((x) => x.slice(-2)).filter((x) => x in DAYS).map((x) => DAYS[x]).sort((a, b) => a - b) : [];
  const tod = base - Date.UTC(new Date(base).getUTCFullYear(), new Date(base).getUTCMonth(), new Date(base).getUTCDate());
  const b = new Date(base), out = [];
  for (let i = 0; out.length < limit && i < 5000; i++) {
    let cands;
    if (freq === 'DAILY') cands = [base + i * interval * DAY];
    else if (freq === 'WEEKLY') { const week = base + i * interval * 7 * DAY; const monday = week - wd(week) * DAY;   // same time of day
      cands = days.length ? days.map((d) => monday + d * DAY) : [week]; }
    else if (freq === 'MONTHLY') { const m = b.getUTCMonth() + i * interval, y = b.getUTCFullYear() + Math.floor(m / 12), mm = m % 12;
      const c = Date.UTC(y, mm, b.getUTCDate()) + tod; cands = new Date(c).getUTCMonth() === mm ? [c] : []; }
    else if (freq === 'YEARLY') { const y = b.getUTCFullYear() + i * interval; const c = Date.UTC(y, b.getUTCMonth(), b.getUTCDate()) + tod; cands = new Date(c).getUTCMonth() === b.getUTCMonth() ? [c] : []; }
    else return [first];
    for (const c of cands) {
      if (c < base) continue;
      if (stopMs !== null && c >= stopMs) return out;
      out.push(fmt(c));
      if ((count && out.length >= count) || out.length >= limit) return out;
    }
  }
  return out;
}
