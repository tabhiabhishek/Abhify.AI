/* 7.3.3: frontend/memory-core.js against backend/tests/data/memory_review_cases.json (same cases as memory_review.py).
   Usage: node memory_harness.js <memory_review_cases.json> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [casesPath, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(casesPath, 'utf8'));
let passed = 0; const failed = [];
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function check(name, got, want) { if (eq(got, want)) passed++; else failed.push({ name, got: JSON.stringify(got).slice(0, 300), want: JSON.stringify(want).slice(0, 300) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-mem-'));
  let mc;
  try { fs.copyFileSync(path.join(FRONT, 'memory-core.js'), path.join(tmp, 'm.mjs')); mc = await import(pathToFileURL(path.join(tmp, 'm.mjs')).href); }
  finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  for (const c of C.review) check(`review: ${c.name}`, mc.review(c.memories, c.last_closed, C.now), c.expect);
  for (const c of C.retention) check(`retention: ${c.name}`, mc.retention(c.current, c.days, C.now), c.expect);
  for (const c of C.remember) check(`remember: ${c.text}`, mc.isRememberRequest(c.text), c.expect);
  check('expired', [mc.expired({ expires_at: 1 }, 5), mc.expired({ expires_at: null }, 5), mc.expired({}, 5)], [true, false, false]);
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
