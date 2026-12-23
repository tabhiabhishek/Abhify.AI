/* 7.6-7.8: the Web app's local stores (frontend/career-ui.js, research-ui.js, actions-ui.js `_local`) with a fake
   localStorage, clock, consent and on-device store. No network. Usage: node intel_local_harness.js [frontend dir].
   Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const FRONT = process.argv[2] || path.resolve(__dirname, '..', '..', '..', 'frontend');
let passed = 0; const failed = [];
function check(name, got, want) { const g = JSON.stringify(got), w = JSON.stringify(want); if (g === w) passed++; else failed.push({ name, got: String(g).slice(0, 500), want: String(w).slice(0, 500) }); }
async function throws(fn) { try { await fn(); return false; } catch { return true; } }

const mem = new Map();
globalThis.localStorage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
globalThis.store = { json: (k, f) => { try { return JSON.parse(localStorage.getItem(k)) ?? f; } catch { return f; } }, setJson: (k, v) => localStorage.setItem(k, JSON.stringify(v)) };
globalThis.PLATFORM = 'web';
let NOW = Date.UTC(2026, 11, 2, 6, 0, 0); Date.now = () => NOW;
const GRANTS = new Set();
globalThis.consentMod = async () => ({ allows: (cell) => GRANTS.has(cell) });
const MEMS = new Map(); let MID = 0;
globalThis.onDevice = async () => ({ local: {
  memories: async () => [...MEMS.values()], allMessages: async () => [{ id: 9, role: 'user', content: 'The quarterly revenue grew a lot', created_at: NOW - 86400000 }],
  addMemory: async (content) => { MID += 1; MEMS.set(MID, { id: MID, content, category: 'general' }); return MID; }, deleteMemory: async (id) => { MEMS.delete(id); } } });
globalThis.localMemEvent = () => {};
let NET = 0; globalThis.api = async () => { NET++; throw new Error('no backend in the Web app'); };
const TAX = JSON.parse(fs.readFileSync(path.join(FRONT, 'skills-taxonomy.json'), 'utf8'));
const TRACKS = JSON.parse(fs.readFileSync(path.join(FRONT, 'study-tracks.json'), 'utf8'));
globalThis.fetch = async (f) => { const n = String(f); if (n.endsWith('skills-taxonomy.json')) return { json: async () => TAX }; if (n.endsWith('study-tracks.json')) return { json: async () => TRACKS }; NET++; throw new Error('no network'); };


(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-78l-'));
  let K, R, A, hc;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const n of ['career-ui.js', 'skills-core.js', 'research-ui.js', 'research-core.js', 'actions-ui.js', 'actions-core.js', 'hub-ui.js', 'hub-core.js',
      'ics-core.js', 'focus-core.js', 'productivity-ui.js', 'study-core.js', 'os-core.js', 'learning-core.js']) fs.copyFileSync(path.join(FRONT, n), path.join(tmp, n));
    K = (await import(pathToFileURL(path.join(tmp, 'career-ui.js')).href))._local;
    R = (await import(pathToFileURL(path.join(tmp, 'research-ui.js')).href))._local;
    A = (await import(pathToFileURL(path.join(tmp, 'actions-ui.js')).href))._local;
    hc = await import(pathToFileURL(path.join(tmp, 'hub-core.js')).href);
  } catch (e) { fs.rmSync(tmp, { recursive: true, force: true }); throw e; }   // kept until the end: actions-ui loads hub-ui on first use
  const OFF = -new Date().getTimezoneOffset(), T = hc.today(NOW, OFF);

  // 7.6: My skills from this browser's Study data (read-only), weekly report, jobs
  localStorage.setItem('abhify.study.v1', JSON.stringify({ courses: {}, mcq: { Python: { answered: 10, correct: 9 } }, cards: {}, reviews: { k: { skill: 'Python', done: false } },
    activity: [hc.isoOf(T)] }));
  const before = localStorage.getItem('abhify.study.v1');
  const s = await K.skills();
  const py = s.skills.find((r) => r.skill === 'Python');
  check('skill from study answers', [py.answered, py.correct, py.to_review], [10, 9, 1]);
  check('study data untouched', localStorage.getItem('abhify.study.v1'), before);
  const w = await K.weekly();
  check('weekly report', [w.this.active_days, w.week_start <= hc.isoOf(T)], [1, true]);
  const j = K.saveJob({ title: ' Data  Engineer ', text: 'Requirements:\n- Python and SQL\nNice to have:\n- Go' });
  check('job saved', [j.title, j.stage], ['Data Engineer', 'saved']);
  check('bad stage refused', await throws(() => K.saveJob({ title: 'x', stage: 'hired' })), true);
  check('unknown job refused', await throws(() => K.saveJob({ title: 'x' }, 'j-nope')), true);
  check('declared', K.setDeclared(['sql', ' SQL ', 'Go']).declared, ['sql', 'Go']);
  const m = await K.match(j.id);
  check('match', [m.required.map((r) => r.status), m.preferred.map((r) => r.status)], [[py.score >= 70 ? 'have' : 'weak', 'have'], ['have']]);
  check('match gaps (9.8)', m.gaps.map((g) => [g.skill, g.link?.track ?? null]), py.score >= 70 ? [] : [['Python', m.gaps[0]?.link?.track ?? null]]);
  // 9.8 dev.4: what do I still need for this job? (a résumé counts for this check only)
  const JD = 'Senior GenAI Engineer. Required: Python, RAG, Large Language Models and Docker. Nice to have: Kubernetes and LangChain.';
  const ck = await K.check({ text: JD });
  const rag = ck.gaps.find((g) => g.skill === 'RAG');
  check('check: RAG goes to the GenAI course', [rag?.link?.track, rag?.link?.module, rag?.course_id], ['genai', 'genai-rag', null]);
  check('check: required first', ck.gaps.map((g) => g.required).join() === [...ck.gaps.map((g) => g.required)].sort((a, b) => b - a).join(), true);
  const ck2 = await K.check({ text: JD, resume_text: 'Ten years of Docker.' });
  check('check: résumé skills count, not stored', [ck2.resume_skills.includes('Docker'), ck2.gaps.some((g) => g.skill === 'Docker'), (await K.check({ text: JD })).gaps.some((g) => g.skill === 'Docker'),
    JSON.stringify([...mem.values()]).includes('Ten years')], [true, false, true, false]);
  check('check: too short refused', await throws(() => K.check({ text: 'short' })), true);
  check('pipeline', K.saveJob({ stage: 'applied', next_date: hc.isoOf(T - 1) }, j.id) && K.jobs().pipeline.overdue, [j.id]);
  check('job deleted', [K.deleteJob(j.id), K.deleteJob(j.id)], [true, false]);

  // 7.7: notebooks, permissions on search, pins, stale brief
  const nb = R.saveNb({ title: '  Q3 ', question: 'What changed?' });
  check('notebook', nb.title, 'Q3');
  check('search off without permission', (await R.search('revenue')).allowed, false);
  GRANTS.add('search.semantic.local');
  const found = await R.search('quarterly revenue');
  check('search finds this browser\'s chat', found.results.map((x) => x.kind), ['conversation']);
  const p = R.pin(nb.id, found.results[0]);
  check('pinned with freshness', [p.pins[0].n, p.pins[0].freshness], [1, 'yesterday']);
  check('same source once', R.pin(nb.id, found.results[0]).pins.length, 1);
  check('bad source refused', await throws(() => R.pin(nb.id, { kind: 'website', ref: 'x' })), true);
  check('notebooks listed', R.list().notebooks[0].sources, 1);
  check('unpin', R.unpin(nb.id, 0).pins.length, 0);
  check('draft needs sources', await throws(() => R.draft(nb.id)), true);
  check('notebook deleted', R.remove(nb.id), true);

  // 7.8: off by default; permission + switch; preview; approval; log without content; undo
  check('settings off', Object.values((await A.settings()).enabled).every((v) => v === false), true);
  check('task.create not on the Web', 'task.create' in (await A.settings()).enabled, false);
  check('no proposal without permission', await A.propose('add goal Ship it'), null);
  GRANTS.add('actions.propose.local');
  check('no proposal with the switch off', await A.propose('add goal Ship it'), null);
  for (const a of ['goal.create', 'habit.create', 'habit.check', 'focus.start', 'calendar.add', 'memory.save']) await A.setEnabled({ [a]: true });
  check('unknown action refused', await throws(() => A.setEnabled({ 'task.create': true })), true);
  const pr = await A.propose('add goal Secret plan by 2026-12-31');
  check('preview', pr.preview, 'Create the goal "Secret plan" with target date 2026-12-31');
  check('needs approval', await throws(() => A.apply(pr.id, false)), true);


  const done = [];
  done.push(await A.apply(pr.id, true));
  for (const t of ['add habit Secret habit', 'check off habit secret habit', 'start focus 25 min on secret', 'add event Secret dentist tomorrow at 9am', 'save memory: secret code 4711']) {
    const q = await A.propose(t); done.push(await A.apply(q.id, true));
  }
  check('all done', done.map((d) => d.entry.status), ['done', 'done', 'done', 'done', 'done', 'done']);
  check('already checked is blocked', !!(await A.propose('check off habit secret habit')).blocked, true);
  check('memory saved', [...MEMS.values()].map((x) => x.content), ['secret code 4711']);
  const raw = localStorage.getItem('abhify.actions.v1');
  check('no content in the log', /ecret|4711/.test(raw), false);
  const log = A.logView().log;
  check('log rows', [log.length, log.every((e) => e.can_undo)], [6, true]);
  for (const e of log) await A.undo(e.id);
  check('everything undone', [JSON.parse(localStorage.getItem('abhify.goals.v1')).goals.length, JSON.parse(localStorage.getItem('abhify.habits.v1')).habits.length, MEMS.size,
    (JSON.parse(localStorage.getItem('abhify.calendar.v1') || '{"events":[]}').events || []).length], [0, 0, 0, 0]);
  check('undo only once', await throws(() => A.undo(log[0].id)), true);
  GRANTS.delete('actions.propose.local');
  const late = await (async () => { GRANTS.add('actions.propose.local'); const q = await A.propose('add goal Late'); GRANTS.delete('actions.propose.local'); return q; })();
  check('revoked before Do it', await throws(() => A.apply(late.id, true)), true);
  check('no backend or network used', NET, 0);
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
