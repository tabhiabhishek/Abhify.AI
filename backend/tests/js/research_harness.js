/* 7.7: frontend/research-core.js against backend/tests/data/research_cases.json (the Python reference's output).
   Usage: node research_harness.js <data dir> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'research_cases.json'), 'utf8'));
let passed = 0; const failed = [];
const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
function check(name, got, want) { if (canon(got) === canon(want)) passed++; else failed.push({ name, got: canon(got).slice(0, 800), want: canon(want).slice(0, 800) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-77-'));
  let r;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const f of ['research-core.js', 'hub-core.js', 'ics-core.js']) fs.copyFileSync(path.join(FRONT, f), path.join(tmp, f));
    r = await import(pathToFileURL(path.join(tmp, 'research-core.js')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  for (const c of C.freshness) check(`freshness ${c.day}`, r.freshness(c.day, C.today), c.expect);
  for (const c of C.check) check(`check: ${c.name}`, r.check(c.text, c.n), c.expect);
  for (const c of C.pins) { let got; try { got = r.validatePin(c.pin); } catch (e) { got = 'error'; } check(`pin: ${c.name}`, got, c.expect); }
  const first = r.addPin([], C.add_pin.pin);
  check('add pin', first, C.add_pin.expect_first);
  check('add pin again', r.addPin(first.pins, { ...C.add_pin.pin, title: 'other' }), C.add_pin.expect_again);
  for (const c of C.prompt) check(`prompt: ${c.question}`, r.prompt(c.question, c.pins, c.notes), c.expect);
  for (const c of C.sentences) check(`sentences: ${c.text}`, r.sentences(c.text), c.expect);
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
