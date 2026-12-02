/* 7.5: the Web app's local goals/habits store, Today summary and briefing (frontend/hub-ui.js `_local`) with a fake
   localStorage, clock, consent and on-device memories. Usage: node hub_local_harness.js [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const FRONT = process.argv[2] || path.resolve(__dirname, '..', '..', '..', 'frontend');
let passed = 0; const failed = [];
function check(name, got, want) { const g = JSON.stringify(got), w = JSON.stringify(want); if (g === w) passed++; else failed.push({ name, got: g.slice(0, 500), want: w.slice(0, 500) }); }
async function throws(fn) { try { await fn(); return false; } catch { return true; } }

const mem = new Map();
globalThis.localStorage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
globalThis.store = { json: (k, f) => { try { return JSON.parse(localStorage.getItem(k)) ?? f; } catch { return f; } }, setJson: (k, v) => localStorage.setItem(k, JSON.stringify(v)) };
globalThis.PLATFORM = 'web';
let NOW = Date.UTC(2026, 11, 2, 6, 0, 0); Date.now = () => NOW;          // 2026-12-02 06:00 UTC
let GRANT = false;
globalThis.consentMod = async () => ({ allows: (cell) => cell === 'assistant.memories.local' && GRANT });
globalThis.onDevice = async () => ({ local: { memories: async () => [{ id: 1, content: 'Become a staff engineer', category: 'goal' }, { id: 2, content: 'Likes tea', category: 'preference' }] } });
let NET = 0; globalThis.fetch = async () => { NET++; throw new Error('no network in this test'); };
globalThis.api = async () => { NET++; throw new Error('no backend in the Web app'); };

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-75l-'));
  let L, hc;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const n of ['hub-ui.js', 'hub-core.js', 'ics-core.js', 'focus-core.js', 'productivity-ui.js', 'study-core.js', 'os-core.js', 'actions-core.js', 'skills-core.js']) fs.copyFileSync(path.join(FRONT, n), path.join(tmp, n));
    L = (await import(pathToFileURL(path.join(tmp, 'hub-ui.js')).href))._local;
    hc = await import(pathToFileURL(path.join(tmp, 'hub-core.js')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  const OFF = -new Date().getTimezoneOffset();
  const T = hc.today(NOW, OFF), TI = hc.isoOf(T);

  // goals: milestones, progress, links, status, validation, delete
  const g = L.saveGoal({ title: '  Learn Spanish ', target_date: '2027-03-01', milestones: [{ title: 'A1', done: true }, { title: 'A2' }, { title: ' ' }],
    links: [{ kind: 'study_course', ref: 'c-1', label: 'Spanish' }] });
  check('goal saved', [g.title, g.milestones.length, g.progress_pct, g.status], ['Learn Spanish', 2, 50, 'active']);
  check('goal milestones done', L.saveGoal({ milestones: g.milestones.map((m) => ({ ...m, done: true })) }, g.id).progress_pct, 100);
  check('target date cleared', L.saveGoal({ target_date: '' }, g.id).target_date, null);
  check('bad date refused', await throws(() => L.saveGoal({ title: 'x', target_date: '2026-02-30' })), true);
  check('empty title refused', await throws(() => L.saveGoal({ title: '  ' })), true);
  check('unknown goal refused', await throws(() => L.saveGoal({ title: 'x' }, 'g-nope')), true);
  const g2 = L.saveGoal({ title: 'Read 12 books', progress: 140 });
  check('manual progress capped', g2.progress_pct, 100);
  check('status done', L.saveGoal({ status: 'done' }, g2.id).status, 'done');

  // habits: check-in window, streak, archive, validation
  const h = L.saveHabit({ title: 'Read', schedule: { type: 'daily' } });
  check('habit created today', [h.created, h.stats.due_today, h.stats.current], [TI, true, 0]);
  check('check today', L.check(h.id).stats.done_today, true);
  check('check 7 days ago', L.check(h.id, hc.isoOf(T - 7)).checkins.length, 2);
  check('8 days ago refused', await throws(() => L.check(h.id, hc.isoOf(T - 8))), true);
  check('future refused', await throws(() => L.check(h.id, hc.isoOf(T + 1))), true);
  check('uncheck today', L.check(h.id).stats.done_today, false);
  check('weekly schedule validated', await throws(() => L.saveHabit({ title: 'x', schedule: { type: 'weekly', times: 9 } })), true);
  const w = L.saveHabit({ title: 'Gym', schedule: { type: 'weekdays', days: [4, 0, 4] } });
  check('weekdays cleaned', w.schedule, { type: 'weekdays', days: [0, 4] });
  check('archive', L.saveHabit({ archived: true }, w.id).archived, true);

  // Today summary and briefing: from this browser's records; memories only with the permission
  localStorage.setItem('abhify.calendar.v1', JSON.stringify({ schema: 1, events: [{ id: 'e1', title: 'Standup', all_day: false, start: `${TI}T09:00:00`, end: `${TI}T09:15:00`, offset: null, rrule: null }] }));
  const s = await L.today();
  check('today agenda', s.agenda.map((a) => [a.title, a.start, a.end]), [['Standup', '09:00', '09:15']]);
  check('today goals (active only)', [s.goals.map((x) => x.title), s.goals_active], [['Learn Spanish'], 1]);
  check('today habits (archived left out)', s.habits.map((x) => x.title), ['Read']);
  const before = JSON.stringify([...mem.entries()]);
  let b = await L.briefing();
  check('briefing sections', b.sections.map((x) => x.id), ['agenda', 'goals', 'habits']);
  check('memories need the permission', b.sections.some((x) => x.id === 'memories'), false);
  GRANT = true;
  b = await L.briefing();
  check('memories with the permission', b.sections.find((x) => x.id === 'memories').items.map((i) => i.text), ['Become a staff engineer']);
  check('building writes nothing', JSON.stringify([...mem.entries()]), before);
  check('goal from memory', (await L.fromMemory({ id: 1, content: 'Become a  staff engineer' })).links[0].ref, 'memory:1');
  check('no network or backend', NET, 0);

  // damaged storage reads as empty
  localStorage.setItem('abhify.habits.v1', '{broken');
  check('damaged habits read as empty', L.habits().length, 0);
  check('delete goal', [L.deleteGoal(g.id), L.deleteGoal(g.id)], [true, false]);

  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', got: String(e && e.stack || e) }] })); process.exit(1); });
