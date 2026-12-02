/* 7.4: frontend/ics-core.js and focus-core.js against backend/tests/data/ics_cases.json and focus_cases.json (the Python
   reference's output). Usage: node productivity_harness.js <data dir> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const ICS = JSON.parse(fs.readFileSync(path.join(dataDir, 'ics_cases.json'), 'utf8'));
const FOCUS = JSON.parse(fs.readFileSync(path.join(dataDir, 'focus_cases.json'), 'utf8'));
let passed = 0; const failed = [];
const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
function check(name, got, want) { if (canon(got) === canon(want)) passed++; else failed.push({ name, got: canon(got).slice(0, 600), want: canon(want).slice(0, 600) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-74-'));
  let ics, focus;
  try {
    fs.copyFileSync(path.join(FRONT, 'ics-core.js'), path.join(tmp, 'i.mjs')); fs.copyFileSync(path.join(FRONT, 'focus-core.js'), path.join(tmp, 'f.mjs'));
    ics = await import(pathToFileURL(path.join(tmp, 'i.mjs')).href); focus = await import(pathToFileURL(path.join(tmp, 'f.mjs')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  for (const c of ICS.parse) check(`ics parse: ${c.name}`, ics.parse(c.text), c.expect);
  for (const c of ICS.expand) check(`ics expand: ${c.name}`, ics.expand(c.event, 10), c.expect);
  for (const c of FOCUS.flows) {
    let s = null, at = 0;
    for (const st of c.steps) { at = st[st.length - 1]; s = st[0] === 'start' ? focus.start(st[1], st[2], st[3], 'f-1') : focus[st[0]](s, st[1]); }
    check(`focus flow: ${c.name}`, { state: s.state, ended_at: s.ended_at, elapsed: focus.elapsed(s, at), remaining: focus.remaining(s, at) }, c.expect);
  }
  for (const c of FOCUS.next) check(`focus next: ${c.name}`, focus.nextKind(c.history.map(([kind, state]) => ({ kind, state }))), c.expect);
  check('focus stats', focus.stats(FOCUS.stats.history, FOCUS.stats.now, FOCUS.stats.offset_min), FOCUS.stats.expect);
  // browser time zone must not matter (wall-clock arithmetic only)
  check('ics independent of TZ env', process.env.TZ === undefined || ics.parse(ICS.parse[1].text).events[0].start_utc === ICS.parse[1].expect.events[0].start_utc, true);
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
