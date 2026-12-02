/* 7.8: frontend/actions-core.js against backend/tests/data/actions_cases.json (the Python reference's output).
   Usage: node actions_harness.js <data dir> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'actions_cases.json'), 'utf8'));
let passed = 0; const failed = [];
const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
function check(name, got, want) { if (canon(got) === canon(want)) passed++; else failed.push({ name, got: canon(got).slice(0, 800), want: canon(want).slice(0, 800) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-78-'));
  let a;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const f of ['actions-core.js', 'hub-core.js', 'ics-core.js']) fs.copyFileSync(path.join(FRONT, f), path.join(tmp, f));
    a = await import(pathToFileURL(path.join(tmp, 'actions-core.js')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  for (const c of C.parse) check(`parse: ${c.text} (${c.platform})`, a.parse(c.text, C.today, c.platform), c.expect);
  for (const c of C.parse_enabled) check(`parse enabled: ${c.text} ${c.enabled}`, a.parse(c.text, C.today, c.platform, c.enabled), c.expect);
  for (const c of C.normalize) check(`normalize: ${c.text}`, a.normalize(c.text), c.expect);
  for (const c of C.resolve.cases) check(`resolve: ${c.q}`, a.resolveHabit(c.q, C.resolve.habits), c.expect);
  for (const c of C.ics) check(`ics: ${c.uid}`, a.icsOf(c.params, c.uid), c.expect);
  for (const c of C.enabled) check(`enabled: ${c.platform} ${c.permission}`, a.enabledActions(c.settings, c.platform, c.permission), c.expect);
  for (const c of C.can_undo) check(`can undo ${c.now}`, a.canUndo(c.entry, c.now), c.expect);
  check('actions table', Object.fromEntries(Object.entries(a.ACTIONS).map(([k, v]) => [k, { platforms: v.platforms, undo: v.undo }])), C.actions);
  let log = []; for (let i = 0; i < 510; i++) log = a.append(log, a.logEntry(`x${i}`, 'focus.start', 'done', i, 'f'));
  check('log is capped, keys have no content', [log.length, log[0].id, Object.keys(log[0]).sort()], [500, 'x10', ['action', 'at', 'id', 'ref', 'status']]);
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
