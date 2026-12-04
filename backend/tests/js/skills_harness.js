/* 7.6: frontend/skills-core.js against backend/tests/data/skills_cases.json (the Python reference's output).
   Usage: node skills_harness.js <data dir> [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'skills_cases.json'), 'utf8'));
const TAX = JSON.parse(fs.readFileSync(path.join(FRONT, 'skills-taxonomy.json'), 'utf8')).skills;
let passed = 0; const failed = [];
const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
function check(name, got, want) { if (canon(got) === canon(want)) passed++; else failed.push({ name, got: canon(got).slice(0, 800), want: canon(want).slice(0, 800) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-76-'));
  let k;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const f of ['skills-core.js', 'hub-core.js', 'ics-core.js', 'study-core.js']) fs.copyFileSync(path.join(FRONT, f), path.join(tmp, f));
    k = await import(pathToFileURL(path.join(tmp, 'skills-core.js')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  for (const c of C.scores) check(`score: ${c.name}`, k.scoreOf(...c.args), c.expect);
  for (const c of C.skills) check(`skills: ${c.name}`, k.skills(c.input, TAX), c.expect);
  for (const c of C.career_skills) check(`career topic: ${c.topic}`, k.careerSkills(c.topic, TAX), c.expect);
  check('weekly', k.weekly(C.weekly.events, C.weekly.today), C.weekly.expect);
  check('weekly empty', k.weekly([], C.weekly_empty.today), C.weekly_empty.expect);
  for (const c of C.match) check(`match: ${c.name}`, k.jobMatch(c.text, TAX, c.rows, c.declared), c.expect);
  for (const [i, c] of C.path.entries()) check(`path ${i}`, k.learningPath(c.rows, c.matches), c.expect);   // 8.4
  check('pipeline', k.pipeline(C.pipeline.jobs, C.pipeline.today), C.pipeline.expect);
  for (const c of C.validate) {
    let got;
    try { const v = k.validateJob(c.job); got = Object.fromEntries(['title', 'company', 'stage', 'applied_on', 'next_date', 'notes', 'next_step'].map((x) => [x, v[x]])); } catch (e) { got = 'error'; }
    check(`validate: ${c.name}`, got, c.expect);
  }
  for (const c of C.levels) check(`level ${c.score}`, k.level(c.score), c.expect);
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
