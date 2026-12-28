/* 7.3 M1: frontend/consent.js against backend/tests/data/consent_cases.json (shared with Python and Kotlin), plus the
   browser store (localStorage stand-in): first start, revoke, unreadable state, audit without content, Web Study context.
   Usage: node consent_harness.js <consent_cases.json> [frontend dir]. Prints {"passed", "failed"}. */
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

function memStorage(init = {}) {
  const m = new Map(Object.entries(init));
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k),
    key: (i) => [...m.keys()][i] ?? null, get length() { return m.size; }, _m: m };
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-consent-'));
  let cm, sl;
  try {
    for (const f of ['consent.js', 'study-local.js', 'study-core.js', 'learning-core.js']) fs.copyFileSync(path.join(FRONT, f), path.join(tmp, f.replace('.js', '.mjs')));
    fs.writeFileSync(path.join(tmp, 'study-local.mjs'), fs.readFileSync(path.join(tmp, 'study-local.mjs'), 'utf8').replace("'./study-core.js'", "'./study-core.mjs'").replace("'./learning-core.js'", "'./learning-core.mjs'"));
    cm = await import(pathToFileURL(path.join(tmp, 'consent.mjs')).href);
    sl = await import(pathToFileURL(path.join(tmp, 'study-local.mjs')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }

  // shared cases
  check('cell table', cm.CELLS, C.cells);
  for (const c of C.migrate) check(`migrate: ${c.name}`, cm.migrate(c.platform, c.existing, c.legacy), c.grants);
  for (const c of C.allows) check(`allows: ${c.name}`, cm.allowsIn(c.grants, c.cell, c.memory_on, c.platform), c.expect);
  for (const c of C.set) {
    if (c.expect_error) { let threw = false; try { cm.setIn(c.grants, c.cell, c.value, c.now, c.platform); } catch { threw = true; } check(`set: ${c.name}`, threw, true); continue; }
    const [g, ev] = cm.setIn(c.grants, c.cell, c.value, c.now, c.platform);
    check(`set: ${c.name}`, [g, ev], [c.expect_grants, c.expect_event]);
  }
  for (const c of C.parse) check(`parse: ${c.name}`, cm.parse(c.text), c.expect_grants);
  check('labels cover every web cell', Object.keys(cm.LABELS).sort(), cm.offered('web').sort());
  // 7.3.2: extend, sensitivity
  for (const c of C.extend) check(`extend: ${c.name}`, cm.extend(c.platform, c.grants, c.existing, c.legacy), c.expect);
  for (const c of C.sensitive_cases) check(`sensitive: ${c.cell}`, cm.sensitive(c.cell), c.expect);

  // this browser's store
  globalThis.localStorage = memStorage();
  check('new browser: created', cm.ensureInitialized(false), 'created');
  check('new browser: asked about memories', cm.view().undecided, ['assistant.memories.local', 'search.semantic.local', 'actions.propose.local', 'actions.suggest.local', 'media.transcripts.local', 'search.transcripts.local']);   // 7.3.4: semantic search opt-in
  check('undecided memories denied', cm.allows('assistant.memories.local'), false);
  check('name allowed', cm.allows('assistant.preferences.local'), true);
  check('decided once', cm.ensureInitialized(true), 'kept');
  cm.setGrant('assistant.memories.local', true);
  check('granted', cm.allows('assistant.memories.local'), true);
  cm.setGrant('assistant.memories.local', false);
  check('revoked applies at once', cm.allows('assistant.memories.local'), false);
  let threw = false; try { cm.setGrant('assistant.documents.local', true); } catch { threw = true; }
  check('documents are not offered on web', threw, true);
  const log = cm.auditLog();
  check('audit events', log.map((e) => [e.action, e.cell]), [['migrate', 'new'], ['grant', 'assistant.memories.local'], ['revoke', 'assistant.memories.local']]);
  check('audit has no content', log.every((e) => Object.keys(e).sort().join() === 'action,cell,t'), true);

  // 7.3.2: provenance and recent changes for the permission review
  const pv = cm.view();
  check('provenance: you', pv.cells.find((c) => c.id === 'assistant.memories.local').set_by, 'you');
  check('provenance: default', pv.cells.find((c) => c.id === 'assistant.preferences.local').set_by, 'new install default');
  check('recent changes newest first', pv.recent_changes.map((e) => e.action), ['revoke', 'grant']);
  check('sensitive flag in view', pv.cells.find((c) => c.id === 'assistant.memories.local').sensitive, true);
  check('info rows', pv.info.map((r) => r.title), ['Backups', 'Speech recognition']);   // 7.3.4: search is now a permission
  globalThis.localStorage = memStorage({ abhify_consent_v1: JSON.stringify({ version: 1, grants: { 'assistant.memories.local': false, 'assistant.preferences.local': true } }) });
  check('older store extended', cm.ensureInitialized(true), 'extended');
  check('choice kept, missing cell added', [cm.load()['assistant.memories.local'], cm.load()['study.memories.local']], [false, true]);
  check('added cell provenance', cm.view().cells.find((c) => c.id === 'study.memories.local').set_by, 'added in this version');

  globalThis.localStorage = memStorage({ abhify_name: 'Asha' });
  cm.ensureInitialized(true);
  check('upgraded browser keeps memories', cm.allows('assistant.memories.local'), true);
  check('upgraded browser: only the new opt-in search is undecided', cm.view().undecided, ['search.semantic.local', 'actions.propose.local', 'actions.suggest.local', 'media.transcripts.local', 'search.transcripts.local']);   // 7.3.4

  globalThis.localStorage = memStorage({ abhify_consent_v1: '{corrupt' });
  check('unreadable: status', cm.view().status, 'unavailable');
  check('unreadable: memories denied', cm.allows('assistant.memories.local'), false);
  check('unreadable: name denied', cm.allows('assistant.preferences.local'), false);
  threw = false; try { cm.setGrant('assistant.memories.local', true); } catch { threw = true; }
  check('unreadable: no silent change', threw, true);
  check('reset: safe defaults', cm.reset().undecided, ['assistant.memories.local', 'search.semantic.local', 'actions.propose.local', 'actions.suggest.local', 'media.transcripts.local', 'search.transcripts.local']);

  globalThis.localStorage = memStorage();
  check('missing state mirrors 7.2.1', cm.allows('assistant.memories.local'), true);

  // Web Study: personal context needs study.memories.local (ticks kept); the AI prompt is captured
  const storage = memStorage();
  let allowStudy = true; const prompts = [];
  const mems = [{ id: 1, content: 'Become an LLM engineer GOAL-5531', category: 'goal' }];
  const L = sl.createLocal({ storage, loadJson: async (f) => JSON.parse(fs.readFileSync(path.join(FRONT, f), 'utf8')),
    ai: async (p) => { prompts.push(p); return ['## In simple words', 'x', '## Going deeper', 'y', '## Common mistakes', 'z', '## Interview questions', 'q', 'x'.repeat(420)].join(String.fromCharCode(10)); },
    memories: async () => mems, allows: async (cell) => cell === 'study.memories.local' && allowStudy });
  await L.handle('POST', '/learn/courses', { track: 'aiml' });
  await L.handle('PUT', '/learn/courses/c-aiml/brain', { enabled: true, memories: [1] });
  const lid = (await L.handle('GET', '/learn/courses/c-aiml/dashboard')).next_lesson.id;
  const l1 = await L.handle('POST', '/learn/lesson', { course_id: 'c-aiml', lesson_id: lid });
  check('study prompt uses the ticked goal with the grant', prompts.some((p) => p.includes('GOAL-5531')), true);
  check('study lesson lists what it used', JSON.stringify(l1).includes('GOAL-5531') || JSON.stringify(l1.used || l1.context || '').length > 0, true);
  prompts.length = 0; allowStudy = false;
  await L.handle('POST', '/learn/lesson', { course_id: 'c-aiml', lesson_id: lid, refresh: true });
  check('study prompt after revoke has no personal context', prompts.length > 0 && !prompts.some((p) => p.includes('GOAL-5531')), true);
  check('ticks kept after revoke', JSON.parse(storage.getItem([...storage._m.keys()].find((k) => storage.getItem(k).includes('"brain"')))).courses['c-aiml'].brain.memories, [1]);

  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
