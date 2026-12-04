/* 7.9 / 8.0: frontend/os-core.js against backend/tests/data/os_cases.json (the Python reference's output).
   Usage: node os_harness.js <data dir> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'os_cases.json'), 'utf8'));
let passed = 0; const failed = [];
const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
function check(name, got, want) { if (canon(got) === canon(want)) passed++; else failed.push({ name, got: canon(got).slice(0, 900), want: canon(want).slice(0, 900) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-80-'));
  let o;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const f of ['os-core.js', 'actions-core.js', 'hub-core.js', 'ics-core.js', 'focus-core.js', 'skills-core.js', 'study-core.js']) {
      if (fs.existsSync(path.join(FRONT, f))) fs.copyFileSync(path.join(FRONT, f), path.join(tmp, f));
    }
    o = await import(pathToFileURL(path.join(tmp, 'os-core.js')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  const T = C.today;
  for (const c of C.stop) check(`stop: ${c.text}`, o.isStop(c.text), c.want);
  for (const c of C.request) check(`request: ${c.text}`, o.looksLikeRequest(c.text), c.want);
  for (const c of C.prompt) check(`prompt: ${c.text}`, o.suggestPrompt(c.text, T, c.allowed), c.want);
  for (const c of C.model) check(`model: ${c.name}`, o.fromModel(c.reply, c.text, T, c.platform, c.enabled), c.want);
  for (const c of C.plans) check(`plan: ${c.text} ${c.platform} ${c.enabled}`, o.plan(c.text, T, c.platform, c.enabled), c.want);
  for (const [i, c] of C.monthly.entries()) check(`monthly ${i}`, o.monthly(c.input, T), c.want);
  for (const [i, c] of C.weekly.entries()) check(`weekly ${i}`, o.weekly(c.input, T), c.want);   // 8.3
  for (const [i, c] of C.priorities.entries()) {                                                 // 8.3
    if (c.error) { let threw = false; try { o.cleanPriorities(c.items); } catch { threw = true; } check(`priorities bad ${i}`, threw, true); }
    else check(`priorities ${i}`, o.cleanPriorities(c.items), c.want);
  }
  for (const [i, c] of C.relate.entries()) check(`relate ${i}`, o.relate(c.items, c.limit), c.want);   // 8.5
  for (const c of C.schedule) {                                                                  // 8.6
    if (c.error) { let threw = false; try { o.cleanSchedule(c.value); } catch { threw = true; } check(`schedule bad: ${JSON.stringify(c.value)}`, threw, true); }
    else check(`schedule: ${JSON.stringify(c.value)}`, o.cleanSchedule(c.value), c.want);
  }
  for (const [i, c] of C.routines_due.entries()) check(`routines due ${i}`, o.dueRoutines(c.routines, T, c.now_min), c.want);
  for (const [i, c] of C.routine_slot.entries()) check(`routine slot ${i}`, o.routineSlot(c.schedule, T, c.now_min), c.want);
  for (const c of C.remind_clean) {
    if (c.error) { let threw = false; try { o.cleanRemind(c.value); } catch { threw = true; } check(`remind bad: ${c.value}`, threw, true); }
    else check(`remind: ${c.value}`, o.cleanRemind(c.value), c.want);
  }
  for (const [i, c] of C.remind_due.entries()) check(`due ${i}`, o.dueReminders(c.habits, T, c.now_min, c.fired), c.want);
  for (const c of C.prune) check('prune', o.pruneFired(c.fired, T), c.want);
  check('note', o.ACTION_CLAIM_NOTE, C.note);
  for (const c of C.claims) check(`claims: ${c.text}`, o.claimsAction(c.text), c.want);
  for (const c of C.honest) check(`honest: ${c.answer.slice(0, 30)}`, o.honestAnswer(c.answer, c.tools), c.want);
  console.log(JSON.stringify({ passed, failed }));
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); });
