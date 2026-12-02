/* 7.5: frontend/hub-core.js against backend/tests/data/hub_cases.json (the Python reference's output).
   Usage: node hub_harness.js <data dir> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'hub_cases.json'), 'utf8'));
let passed = 0; const failed = [];
const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
function check(name, got, want) { if (canon(got) === canon(want)) passed++; else failed.push({ name, got: canon(got).slice(0, 800), want: canon(want).slice(0, 800) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-75-'));
  let hub;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const f of ['hub-core.js', 'ics-core.js']) fs.copyFileSync(path.join(FRONT, f), path.join(tmp, f));
    hub = await import(pathToFileURL(path.join(tmp, 'hub-core.js')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  const T = hub.dayOf(C.today);
  check('day of today', [T, hub.isoOf(T), hub.weekday(T)], [20789, C.today, 2]);
  for (const c of C.habits) check(`habit: ${c.name}`, hub.habitStats(c.habit, T), c.expect);
  for (const c of C.toggle) { let got; try { got = hub.toggle(c.checkins, c.day, T); } catch (e) { got = 'error'; } check(`toggle: ${c.name}`, got, c.expect); }
  for (const c of C.goals) check(`goal: ${c.name}`, hub.goalProgress(c.goal), c.expect);
  check('agenda', hub.agenda(C.agenda.events, C.agenda.now, C.agenda.offset_min), C.agenda.expect);
  for (const c of C.sections) check(`sections: ${c.name}`, hub.sections(c.input), c.expect);
  let bad = 0; for (const x of ['2026-02-30', 'nope', '']) { try { hub.dayOf(x); } catch (e) { bad++; } }
  check('invalid dates are refused', bad, 3);
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
