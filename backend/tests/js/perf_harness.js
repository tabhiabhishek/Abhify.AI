/* 10.2 (P5): frontend/perf-core.js, the Performance Center's pure part (Windows and Web).
   Usage: node perf_harness.js [frontend dir]. Prints one JSON line { passed, failed }. */
'use strict';
const path = require('path');
const { pathToFileURL } = require('url');
const FRONT = process.argv[2] || path.resolve(__dirname, '..', '..', '..', 'frontend');
let passed = 0; const failed = [];
function ok(name, cond, extra) { if (cond) passed++; else failed.push({ name, extra: extra === undefined ? '' : JSON.stringify(extra).slice(0, 400) }); }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

(async () => {
  const P = await import(pathToFileURL(path.join(FRONT, 'perf-core.js')).href);

  // history: bounded, only real measurements, damaged values dropped
  let h = [];
  for (let i = 1; i <= P.HISTORY_MAX + 7; i++) h = P.addEntry(h, { k: 'switch', v: i, t: i });
  ok('bounded', h.length === P.HISTORY_MAX && h[0].v === 8, h.length);
  ok('NaN ignored', P.addEntry([], { k: 'switch', v: NaN, t: 1 }).length === 0);
  ok('missing value ignored', P.addEntry([], { k: 'switch', t: 1 }).length === 0);
  ok('clean drops junk', eq(P.cleanHistory([{ k: 'switch', v: 5, t: 1 }, { k: 'cpu', v: 1, t: 1 }, null, 'x', { k: 'home', v: 'slow', t: 1 }]), [{ k: 'switch', v: 5, t: 1 }]));
  ok('clean non-array', eq(P.cleanHistory({ a: 1 }), []) && eq(P.cleanHistory(null), []));

  // statistics
  ok('median odd', P.median([3, 1, 2]) === 2);
  ok('median even', P.median([1, 2, 3, 4]) === 2.5);
  ok('median empty', P.median([]) === null);
  ok('p90', P.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 90) === 9);
  const list = [{ k: 'switch', v: 10, t: 1, x: { tab: 'home' } }, { k: 'switch', v: 30, t: 2, x: { tab: 'study' } }, { k: 'switch', v: 20, t: 3, x: { tab: 'home' } },
    { k: 'model', v: 7.5, t: 4, x: { model: 'qwen2.5' } }];
  const s = P.summarize(list, 'switch');
  ok('summary', s.count === 3 && s.median === 20 && s.last === 20 && s.lastAt === 3 && s.firstAt === 1, s);
  const none = P.summarize(list, 'startup');
  ok('summary empty says unknown', none.count === 0 && none.median === null && none.last === null, none);
  ok('summary since', P.summarize(list, 'switch', { since: 2 }).count === 2);
  const tabs = P.switchesByTab(list);
  ok('by tab slowest first', tabs[0].tab === 'study' && tabs[1].tab === 'home' && tabs[1].median === 15, tabs);

  // request paths grouped without ids or queries
  ok('path query', P.normalizePath('/hub/today?offset=330') === '/hub/today');
  ok('path hex id', P.normalizePath('/learn/courses/47403af5733a42f6adb490d5aa9ee673/dashboard') === '/learn/courses/:id/dashboard');
  ok('path uuid', P.normalizePath('/x/123e4567-e89b-12d3-a456-426614174000') === '/x/:id');
  ok('path number', P.normalizePath('/memories/42') === '/memories/:n');
  ok('path short word kept', P.normalizePath('/learn/state') === '/learn/state');
  const api = P.apiSummary({ '/a': [10, 20, 30], '/b': [100], '/c': [] });
  ok('api summary', api.length === 2 && api[0].path === '/b' && api[1].median === 20 && api[1].count === 3, api);

  // formatting: unknown is shown as unknown, never as 0
  ok('fmt unknown', P.fmtMs(null) === '–' && P.fmtMs(undefined) === '–' && P.fmtMs(NaN) === '–');
  ok('fmt ms', P.fmtMs(84.6) === '85 ms');
  ok('fmt s', P.fmtMs(1450) === '1.4 s' && P.fmtMs(12500) === '13 s');
  ok('age', P.fmtAge(1000, 1000 + 10e3) === 'just now' && P.fmtAge(0, 5 * 60e3) === '5 min ago' && P.fmtAge(null) === '–');

  // browser timing
  ok('nav none', P.navTiming(null) === null && P.navTiming({}) === null);
  const nav = P.navTiming({ domContentLoadedEventEnd: 412.3, loadEventEnd: 655, requestStart: 5, responseEnd: 25 });
  ok('nav', nav.dom_ms === 412 && nav.load_ms === 655 && nav.response_ms === 20, nav);
  const res = P.resourceSummary([{ name: 'http://x/app.js?v=1', duration: 40, transferSize: 2048 }, { name: 'http://x/s.css', duration: 90, transferSize: 0 }, { name: 'bad' }]);
  ok('resources', res.count === 2 && res.transferred_kb === 2 && res.slowest.name === 's.css' && res.slowest.ms === 90, res);
  ok('resources empty', P.resourceSummary([]).slowest === null);

  console.log(JSON.stringify({ passed, failed }));
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', extra: String(e && e.stack || e) }] })); });
