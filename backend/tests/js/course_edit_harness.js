/* Custom tab and module tests: frontend/study-core.js (cleanOutline / moduleTest / testRecord) against
   backend/tests/data/course_edit_cases.json (backend/course_edit.py's output).
   Usage: node course_edit_harness.js <course_edit_cases.json> <skills_taxonomy.json> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');

const [casesPath, taxPath, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(casesPath, 'utf8'));
const TAX = JSON.parse(fs.readFileSync(taxPath, 'utf8')).skills;
let passed = 0; const failed = [];
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function check(name, got, want) { if (eq(got, want)) passed++; else failed.push({ name, got: JSON.stringify(got).slice(0, 600), want: JSON.stringify(want).slice(0, 600) }); }

(async () => {
  const tmp = fs.mkdtempSync(path.join(require('os').tmpdir(), 'abhify-course-edit-'));
  let sc;
  try {
    fs.copyFileSync(path.join(FRONT, 'study-core.js'), path.join(tmp, 'study-core.mjs'));
    sc = await import(pathToFileURL(path.join(tmp, 'study-core.mjs')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  const L = C.limits;
  check('limits', [sc.MAX_MODULES, sc.MAX_LESSONS, sc.MAX_TITLE, sc.TEST_SIZE, sc.PASS_PERCENT],
    [L.max_modules, L.max_lessons, L.max_title, L.test_size, L.pass_percent]);
  for (const c of C.clean) check(`clean: ${c.name}`, sc.cleanOutline(c.title, c.modules, c.old, TAX), c.expect);
  for (const c of C.test) check(`test ${JSON.stringify(c.answers)}`, sc.moduleTest(c.answers), c.expect);
  for (const c of C.record) check(`record ${JSON.stringify(c.prev)}`, sc.testRecord(c.prev, sc.moduleTest(c.answers), c.today), c.expect);
  console.log(JSON.stringify({ passed, failed }));
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', got: String(e && e.stack || e) }] })); });
