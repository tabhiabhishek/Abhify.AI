/* 10.2 (P5): the Performance Center's pure part (Windows and Web; tested by backend/tests/js/perf_harness.js).
   Measurements are kept in this browser's storage on this device only (key abhify_perf_history, at most HISTORY_MAX
   entries); nothing is sent anywhere, and the Windows app, the Web app and the phone each keep their own.
   An entry: { k: kind, v: value (ms, or tokens per second for 'model'), t: when (epoch ms), x: optional details }. */

export const HISTORY_KEY = 'abhify_perf_history';
export const HISTORY_MAX = 400;
export const KINDS = {
  startup: 'App start-up',
  switch: 'Page switch',
  home: 'Home loading',
  study: 'Study loading',
  model: 'AI answer speed',
};

/** Adds an entry, keeping the newest [max]. Ignores values that aren't finite numbers (nothing is ever made up). */
export function addEntry(list, entry, max = HISTORY_MAX) {
  const out = Array.isArray(list) ? list.slice() : [];
  if (!entry || !Number.isFinite(entry.v)) return out;
  out.push(entry);
  return out.length > max ? out.slice(out.length - max) : out;
}

/** Only well-formed entries of known kinds (a damaged or foreign stored value is dropped, never shown). */
export function cleanHistory(raw) {
  if (!Array.isArray(raw)) return [];
  return raw.filter((e) => e && typeof e === 'object' && KINDS[e.k] && Number.isFinite(e.v) && Number.isFinite(e.t)).slice(-HISTORY_MAX);
}

export function median(xs) {
  const a = xs.filter(Number.isFinite).sort((p, q) => p - q);
  if (!a.length) return null;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

/** The p-th percentile (nearest rank), or null without values. */
export function percentile(xs, p) {
  const a = xs.filter(Number.isFinite).sort((x, y) => x - y);
  if (!a.length) return null;
  return a[Math.min(a.length - 1, Math.max(0, Math.ceil((p / 100) * a.length) - 1))];
}

/** count, median, 90th percentile and the latest value of one kind (optionally since a time, or only some entries). */
export function summarize(list, kind, { since = 0, where = null } = {}) {
  const es = cleanHistory(list).filter((e) => e.k === kind && e.t >= since && (!where || where(e)));
  const vs = es.map((e) => e.v);
  const last = es[es.length - 1] || null;
  return { count: es.length, median: median(vs), p90: percentile(vs, 90), last: last ? last.v : null, lastAt: last ? last.t : null,
    firstAt: es.length ? es[0].t : null };
}

/** Page switches by page: [{ tab, count, median, last }], slowest first. */
export function switchesByTab(list) {
  const by = {};
  for (const e of cleanHistory(list)) if (e.k === 'switch') (by[e.x?.tab || '?'] ||= []).push(e.v);
  return Object.entries(by).map(([tab, vs]) => ({ tab, count: vs.length, median: median(vs), last: vs[vs.length - 1] }))
    .sort((a, b) => b.median - a.median);
}

/** A request path as one group: no query, and ids and numbers replaced, so /learn/courses/abc123… is one line. */
export function normalizePath(path) {
  return String(path || '').split('?')[0]
    .replace(/\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?=\/|$)/gi, '/:id')
    .replace(/\/[0-9a-f]{12,}(?=\/|$)/gi, '/:id')
    .replace(/\/\d+(?=\/|$)/g, '/:n') || '/';
}

/** Local API response times: { path: [ms, …] } -> [{ path, count, median, p90, last }], slowest first, at most [limit]. */
export function apiSummary(times, limit = 8) {
  return Object.entries(times || {}).filter(([, vs]) => Array.isArray(vs) && vs.length)
    .map(([path, vs]) => ({ path, count: vs.length, median: median(vs), p90: percentile(vs, 90), last: vs[vs.length - 1] }))
    .sort((a, b) => b.median - a.median).slice(0, limit);
}

/** Milliseconds for people: "–" when unknown, "85 ms", "1.4 s". */
export function fmtMs(ms) {
  if (!Number.isFinite(ms)) return '–';
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0)} s`;
}

/** "just now", "3 min ago", "2 h ago", or a date: how old a measurement is. */
export function fmtAge(t, now = Date.now()) {
  if (!Number.isFinite(t)) return '–';
  const s = Math.max(0, (now - t) / 1000);
  if (s < 45) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return new Date(t).toLocaleDateString();
}

/** What the browser itself measured while loading this page (a PerformanceNavigationTiming entry), or null. */
export function navTiming(nav) {
  if (!nav || !Number.isFinite(nav.domContentLoadedEventEnd)) return null;
  const n = (x) => (Number.isFinite(x) && x > 0 ? Math.round(x) : null);
  return { dom_ms: n(nav.domContentLoadedEventEnd), load_ms: n(nav.loadEventEnd), response_ms: n(nav.responseEnd - nav.requestStart) };
}

/** Files the page loaded (PerformanceResourceTiming entries): count, total size actually transferred, and the slowest. */
export function resourceSummary(entries) {
  const es = (entries || []).filter((e) => e && Number.isFinite(e.duration));
  const kb = es.reduce((s, e) => s + (Number.isFinite(e.transferSize) ? e.transferSize : 0), 0) / 1024;
  const slow = es.slice().sort((a, b) => b.duration - a.duration)[0];
  return { count: es.length, transferred_kb: Math.round(kb), slowest: slow ? { name: String(slow.name).split('/').pop().split('?')[0], ms: Math.round(slow.duration) } : null };
}
