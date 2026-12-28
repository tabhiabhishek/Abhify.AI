/* 10.1.0-dev.3 (owner): the 13 "AI Agents in Practice" courses on the Web (no backend): frontend/study-local.js with an
   in-memory storage and no AI. The same scenarios as backend/tests/test_study_courses_dev3.py.
   Usage: node study_courses_dev3_harness.js [frontend dir]. */
'use strict';
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');
const FRONT = process.argv[2] || path.resolve(__dirname, '..', '..', '..', 'frontend');
let passed = 0; const failed = [];
function ok(name, cond, extra) { if (cond) passed++; else failed.push({ name, extra: extra === undefined ? '' : JSON.stringify(extra).slice(0, 400) }); }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

(async () => {
  const tmp = fs.mkdtempSync(path.join(require('os').tmpdir(), 'abhify-sc3-'));
  let mod;
  try {
    fs.copyFileSync(path.join(FRONT, 'study-core.js'), path.join(tmp, 'study-core.mjs'));
    fs.copyFileSync(path.join(FRONT, 'learning-core.js'), path.join(tmp, 'learning-core.mjs'));
    fs.writeFileSync(path.join(tmp, 'study-local.mjs'), fs.readFileSync(path.join(FRONT, 'study-local.js'), 'utf8')
      .replace("'./study-core.js'", "'./study-core.mjs'").replace("'./learning-core.js'", "'./learning-core.mjs'"));
    mod = await import(pathToFileURL(path.join(tmp, 'study-local.mjs')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  const mem = new Map();
  const storage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)) };
  const loadJson = async (f) => JSON.parse(fs.readFileSync(path.join(FRONT, f), 'utf8'));
  const L = mod.createLocal({ storage, ai: async () => { throw new Error('no AI in these tests'); }, loadJson });
  const h = (m, p, b) => L.handle(m, p, b);
  const key = () => [...mem.keys()].find((k) => !k.includes('corrupt'));
  const raw = () => JSON.parse(mem.get(key()));
  const put = (d) => mem.set(key(), JSON.stringify(d));
  const T = (await loadJson('study-tracks.json')).tracks;

  // the catalogue: 13 separate courses, the bundle hidden, titles exactly as shown in the screenshot
  const agt = T.filter((x) => x.group === 'AI Agents in Practice');
  ok('13 courses', agt.length === 13, agt.map((x) => x.id));
  ok('bundle hidden', T.find((x) => x.id === 'agents').hidden === true);
  ok('outline marked', T.find((x) => x.id === 'agents').outline_by === 'abhify' && agt.every((x) => x.outline_by === 'abhify'));
  ok('cut-off title kept as shown', T.find((x) => x.id === 'agt-fullstack').title === 'Full-Stack AI Agents: Java, Spr\u2026'
    && T.find((x) => x.id === 'agt-fullstack').catalogue.cut_off === true);
  ok('lesson counts as listed', agt.every((x) => x.catalogue.lessons === x.modules[0].lessons.length));

  // an empty start: a new course has no progress
  const fresh = await h('POST', '/learn/courses', { track: 'agt-mcp' });
  ok('fresh course', fresh.id === 'c-agt-mcp' && eq(fresh.done, []) && !fresh.tests && !fresh.history, fresh);

  // progress made in the old bundle course carries into the new course once, and the bundle course is untouched
  await h('POST', '/learn/courses', { track: 'agents' });
  const rag = agt.find((x) => x.id === 'agt-rag').modules[0], pdf = agt.find((x) => x.id === 'agt-pdf').modules[0];
  const [l1, l2] = rag.lessons.map((l) => l.id), other = pdf.lessons[0].id;
  for (const lid of [l1, l2, other]) await h('POST', '/learn/lesson/done', { course_id: 'c-agents', lesson_id: lid, done: true });
  let d = raw();
  d.lessons[`c-agents/${l1}`] = { course: 'c-agents', lesson: l1, title: 't', markdown: '# saved', at: 1, model: 'm', prefs: '' };
  d.courses['c-agents'].tests = { [rag.id]: { last: 80, best: 90, taken: 2, passed: true, at: '2026-12-01' } };
  d.courses['c-agents'].scores = { [rag.id]: { answered: 4, correct: 3 }, [pdf.id]: { answered: 1, correct: 1 } };
  d.cards['f-1'] = { front: 'q', back: 'a', course: 'c-agents', lesson: `c-agents/${l1}`, module: rag.id };
  put(d);
  const before = JSON.stringify(raw().courses['c-agents']);
  const c = await h('POST', '/learn/courses', { track: 'agt-rag' });
  ok('done carried (this module only)', eq([...c.done].sort(), [l1, l2].sort()), c.done);
  ok('test carried', c.tests && c.tests[rag.id].best === 90 && Object.keys(c.tests).length === 1, c.tests);
  ok('scores carried (this module only)', eq(c.scores, { [rag.id]: { answered: 4, correct: 3 } }), c.scores);
  d = raw();
  ok('saved lesson carried', d.lessons[`c-agt-rag/${l1}`]?.markdown === '# saved' && d.lessons[`c-agt-rag/${l1}`].course === 'c-agt-rag');
  ok('history says where it came from', c.history?.[0]?.kind === 'carried');
  ok('bundle course untouched', JSON.stringify(d.courses['c-agents']) === before && !!d.lessons[`c-agents/${l1}`]);
  ok('flashcards not duplicated', Object.values(d.cards).filter((x) => x.lesson.endsWith(`/${l1}`)).length === 1);
  const again = await h('POST', '/learn/courses', { track: 'agt-rag' });
  ok('adding again: same course, nothing copied twice', again.id === c.id && eq(again.done, c.done)
    && Object.keys(raw().courses).filter((k) => k === 'c-agt-rag').length === 1);
  // retrieved and listed after a reload (a new instance reads the same storage)
  const L2 = mod.createLocal({ storage, ai: async () => { throw new Error('no AI'); }, loadJson });
  const st = await L2.handle('GET', '/learn/state');
  const row = st.courses.find((x) => x.id === 'c-agt-rag');
  ok('listed after reload', row && row.done === 2 && row.total === rag.lessons.length && row.title === 'RAG Agents for E-commerce', row);
  ok('bundle still listed for its user', st.courses.some((x) => x.id === 'c-agents'));
  console.log(JSON.stringify({ passed, failed }));
  process.exitCode = failed.length ? 1 : 0;
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', extra: String(e && e.stack || e) }] })); process.exitCode = 1; });
