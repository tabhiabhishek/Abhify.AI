/* Study Custom tab and module tests (Web, no backend): frontend/study-local.js with an in-memory storage and no AI.
   The same scenarios as backend/tests/test_course_edit_99.py. Usage: node course_edit_local_harness.js [frontend dir]. */
'use strict';
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');
const FRONT = process.argv[2] || path.resolve(__dirname, '..', '..', '..', 'frontend');
let passed = 0; const failed = [];
function ok(name, cond, extra) { if (cond) passed++; else failed.push({ name, extra: extra === undefined ? '' : JSON.stringify(extra).slice(0, 400) }); }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

(async () => {
  const tmp = fs.mkdtempSync(path.join(require('os').tmpdir(), 'abhify-ce-'));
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
  const err = async (fn) => { try { await fn(); return null; } catch (e) { return e; } };
  const key = () => [...mem.keys()].find((k) => !k.includes('corrupt'));
  const raw = () => JSON.parse(mem.get(key()));
  const put = (d) => mem.set(key(), JSON.stringify(d));

  const OUTLINE = { title: 'Kafka for beginners', modules: [
    { title: 'Basics', lessons: [{ title: 'What is Kafka' }, { title: 'Topics and partitions' }, { title: 'Producers' }] },
    { title: 'Production', lessons: ['Replication', 'Monitoring'] }] };
  const c = await h('POST', '/learn/courses/own', OUTLINE);
  ok('own course: no AI, ids', c.track === null && eq(c.modules.map((m) => m.id), ['m1', 'm2']) && c.modules[0].skills.includes('Kafka'), c);
  ok('own course listed', (await h('GET', '/learn/state')).courses.some((x) => x.id === c.id));
  let e = await err(() => h('POST', '/learn/courses/own', { title: 'Kafka', modules: [{ title: 'Basics', lessons: [] }] }));
  ok('module without lessons refused', e && e.message === 'Module "Basics" needs at least one lesson.', e && e.message);

  for (const lid of ['m1-1', 'm1-2', 'm2-1']) await h('POST', '/learn/lesson/done', { course_id: c.id, lesson_id: lid, done: true });
  let d = raw();
  for (const lid of ['m1-1', 'm1-2', 'm1-3']) d.lessons[`${c.id}/${lid}`] = { markdown: 'x', title: lid };
  d.cards['f-1'] = { front: 'q', back: 'a', course: c.id, lesson: `${c.id}/m1-2`, module: 'm1' };
  d.cards['f-2'] = { front: 'q', back: 'a', course: c.id, lesson: `${c.id}/m1-1`, module: 'm1' };
  d.courses[c.id].scores = { m1: { answered: 3, correct: 2 }, m2: { answered: 2, correct: 2 } };
  put(d);
  await h('POST', `/learn/courses/${c.id}/test`, { module_id: 'm2', answers: [...Array(8).fill(true), false, false] });
  const edited = { title: 'Kafka from zero', modules: [
    { id: 'm1', title: 'Basics', lessons: [{ id: 'm1-1', title: 'What is Kafka' }, { id: 'm1-3', title: 'Producers in Python' }, { title: 'Consumers' }] },
    { title: 'Streams', lessons: ['KStreams'] }] };
  const c2 = await h('PUT', `/learn/courses/${c.id}/outline`, edited);
  ok('edit: ids kept and never reused', eq(c2.modules[0].lessons.map((l) => l.id), ['m1-1', 'm1-3', 'm1-4']) && c2.modules[1].id === 'm3', c2.modules);
  ok('edit: progress kept for kept lessons only', eq(c2.done, ['m1-1']), c2.done);
  ok('edit: removed module scores and test go', eq(Object.keys(c2.scores), ['m1']) && eq(c2.tests, {}), [c2.scores, c2.tests]);
  d = raw();
  ok('edit: saved lessons for removed and renamed go', eq(Object.keys(d.lessons), [`${c.id}/m1-1`]), Object.keys(d.lessons));
  ok('edit: removed lesson flashcards go', eq(Object.keys(d.cards), ['f-2']), Object.keys(d.cards));
  ok('edit: history', d.courses[c.id].history.at(-1).kind === 'edit');
  e = await err(() => h('PUT', `/learn/courses/${c.id}/outline`, { title: 'Kafka', modules: [] }));
  ok('a refused edit changes nothing', e && raw().courses[c.id].title === 'Kafka from zero');

  const t = await h('POST', '/learn/courses', { track: 'agents' });
  e = await err(() => h('PUT', `/learn/courses/${t.id}/outline`, OUTLINE));
  ok('ready-made refused', e && e.message.includes('Ready-made courses can'), e && e.message);
  let r = await h('POST', `/learn/courses/${t.id}/test`, { module_id: 'agt-mcp', answers: [...Array(6).fill(true), ...Array(4).fill(false)] });
  ok('test 60% not passed', r.percent === 60 && !r.passed && r.record.taken === 1, r);
  await h('POST', `/learn/courses/${t.id}/test`, { module_id: 'agt-mcp', answers: [...Array(9).fill(true), false] });
  r = await h('POST', `/learn/courses/${t.id}/test`, { module_id: 'agt-mcp', answers: Array(10).fill(false) });
  ok('best kept', r.record.best === 90 && r.record.passed && r.record.taken === 3 && r.record.last === 0, r.record);
  const dash = await h('GET', `/learn/courses/${t.id}/dashboard`);
  const row = dash.mastery.find((m) => m.module === 'agt-mcp');
  ok('dashboard: test and editable', row.test.best === 90 && dash.editable === false && dash.mastery.length === 13, [row, dash.editable]);
  ok('dashboard: custom editable', (await h('GET', `/learn/courses/${c.id}/dashboard`)).editable === true);
  e = await err(() => h('POST', `/learn/courses/${t.id}/test`, { module_id: 'nope', answers: [true] }));
  ok('unknown module refused', e && e.message === 'Unknown module.');
  e = await err(() => h('POST', `/learn/courses/${t.id}/test`, { module_id: 'agt-mcp', answers: [] }));
  ok('empty test refused', !!e);
  e = await err(() => h('POST', '/learn/courses/nope', {}));
  ok('unknown POST path refused', e && e.status === 404);
  console.log(JSON.stringify({ passed, failed }));
  process.exitCode = failed.length ? 1 : 0;
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', extra: String(e && e.stack || e) }] })); process.exitCode = 1; });
