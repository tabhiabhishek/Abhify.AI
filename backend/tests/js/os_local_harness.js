/* 8.0: the Web app's local engines for plans and AI suggestions (frontend/actions-ui.js `_local`), habit reminder times
   (hub-ui.js `_local`) and the overview / monthly review / reminders (os-ui.js `_local`), with a fake localStorage, clock,
   consent and on-device model. No network. Usage: node os_local_harness.js [frontend dir]. Prints {"passed", "failed"}. */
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
const MSGS = [], MEMS = [];
const PROMPTS = []; let REPLY = '{"action":"none"}'; let READY = true;
globalThis.onDevice = async () => ({ ready: () => READY, chat: async (msgs) => { PROMPTS.push(msgs[1].content); return REPLY; },
  local: { memories: async () => MEMS, allMessages: async () => MSGS, addMemory: async () => 1, deleteMemory: async () => {} } });
globalThis.localMemEvent = () => {};
let NET = 0; globalThis.api = async () => { NET++; throw new Error('no backend in the Web app'); };
const TAX = JSON.parse(fs.readFileSync(path.join(FRONT, 'skills-taxonomy.json'), 'utf8'));
const TRACKS = JSON.parse(fs.readFileSync(path.join(FRONT, 'study-tracks.json'), 'utf8'));
globalThis.fetch = async (f) => { const n = String(f); if (n.endsWith('skills-taxonomy.json')) return { json: async () => TAX }; if (n.endsWith('study-tracks.json')) return { json: async () => TRACKS }; NET++; throw new Error('no network'); };
globalThis.state = { device: {} };

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-80l-'));
  let A, H, O, P, hc;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const n of ['os-ui.js', 'os-core.js', 'career-ui.js', 'skills-core.js', 'research-ui.js', 'research-core.js', 'actions-ui.js', 'actions-core.js',
      'hub-ui.js', 'hub-core.js', 'ics-core.js', 'focus-core.js', 'productivity-ui.js', 'study-core.js', 'learning-core.js']) fs.copyFileSync(path.join(FRONT, n), path.join(tmp, n));
    A = (await import(pathToFileURL(path.join(tmp, 'actions-ui.js')).href))._local;
    H = (await import(pathToFileURL(path.join(tmp, 'hub-ui.js')).href))._local;
    O = (await import(pathToFileURL(path.join(tmp, 'os-ui.js')).href))._local;
    P = (await import(pathToFileURL(path.join(tmp, 'productivity-ui.js')).href))._local;
    hc = await import(pathToFileURL(path.join(tmp, 'hub-core.js')).href);
  } catch (e) { fs.rmSync(tmp, { recursive: true, force: true }); throw e; }
  const OFF = -new Date().getTimezoneOffset(), T = hc.today(NOW, OFF);

  // ---------------- plans: off without permission; each allowed step is an ordinary proposal
  check('no plan without permission', await A.plan('plan my week'), null);
  GRANTS.add('actions.propose.local');
  await A.setEnabled({ 'goal.create': true, 'calendar.add': true });
  const pl = await A.plan(`plan study for SQL by ${hc.isoOf(T + 6)}`);
  check('plan steps', pl.steps.map((s) => [s.action, s.allowed, Boolean(s.id)]), [['goal.create', true, true], ['habit.create', false, false],
    ['calendar.add', true, true], ['calendar.add', true, true], ['calendar.add', true, true]]);
  check('nothing done yet', H.goals().length, 0);
  for (const s of pl.steps) if (s.id) await A.apply(s.id, true);
  check('goal from plan', H.goals().map((g) => g.title), ['Learn SQL']);
  check('events from plan', P.cal().events.filter((e) => e.title === 'Study: SQL').length, 3);
  const log = A.logView().log;
  check('each step logged and undoable', [log.length, log.every((e) => e.can_undo)], [4, true]);
  await A.undo(log[0].id);
  check('one step undone', P.cal().events.filter((e) => e.title === 'Study: SQL').length, 2);

  // ---------------- AI suggestions: extra permission, loaded model only, strict validation, phrases first
  const req = 'remind me about the dentist appointment tomorrow at half past nine';
  check('no suggestion without the extra permission', [await A.suggest(req), PROMPTS.length], [null, 0]);
  GRANTS.add('actions.suggest.local');
  REPLY = JSON.stringify({ action: 'calendar.add', title: 'Dentist appointment', date: 'tomorrow', time: '09:30', minutes: 30 });
  const sp = await A.suggest(req);
  check('suggested', [sp.source, sp.preview, PROMPTS.length], ['ai', `Add the event "Dentist appointment" on ${hc.isoOf(T + 1)} at 09:30 for 30 min`, 1]);
  check('prompt lists only switched-on types', [PROMPTS[0].includes('calendar.add'), PROMPTS[0].includes('memory.save'), PROMPTS[0].includes('habit.create')], [true, false, false]);
  await A.apply(sp.id, true);
  check('suggested event added', P.cal().events.some((e) => e.title === 'Dentist appointment'), true);
  REPLY = JSON.stringify({ action: 'calendar.add', title: 'Board meeting', date: 'tomorrow' });
  check('ungrounded title refused', await A.suggest(req), null);
  REPLY = JSON.stringify({ action: 'memory.save', text: 'x' });
  check('never a memory', await A.suggest('save that my pin is 1234 please'), null);
  const n = PROMPTS.length;
  for (const t of ['what is on tomorrow?', 'tell me a joke', 'add goal Ship it', 'plan my week']) await A.suggest(t);
  check('questions, chit-chat, phrases and plans never reach the model', PROMPTS.length, n);
  READY = false;
  check('no suggestion when the on-device model is not loaded (never downloads)', [await A.suggest(req), PROMPTS.length], [null, n]);
  READY = true;
  check('settings show the extra permission', (await A.settings()).suggest, true);

  // ---------------- habit reminder times
  const h = H.saveHabit({ title: 'Walk', remind: '6:30' });
  check('reminder saved', h.remind, '06:30');
  check('bad reminder refused', await throws(() => H.saveHabit({ title: 'x', remind: '8am' })), true);
  check('habit without reminder unchanged', 'remind' in H.saveHabit({ title: 'Read' }), false);
  const local = new Date(NOW); const nowMin = local.getHours() * 60 + local.getMinutes();
  H.saveHabit({ remind: `${String(Math.floor(Math.max(0, nowMin - 1) / 60)).padStart(2, '0')}:${String(Math.max(0, nowMin - 1) % 60).padStart(2, '0')}` }, h.id);
  const r1 = await O.checkReminders();
  check('reminder due once', r1.due.map((x) => x.title), ['Walk']);
  check('not again today', (await O.checkReminders()).due, []);
  H.check(h.id);
  check('checked habits are not reminded', (await O.checkReminders()).due, []);
  check('reminder cleared', H.saveHabit({ remind: null }, h.id).remind, null);

  // ---------------- monthly review and overview (read-only)
  const before = JSON.stringify([...mem.entries()].filter(([k]) => k !== 'abhify.reminders.v1'));
  const m = await O.monthly();
  check('monthly review', [m.goals.active, m.actions.done >= 4, m.highlights.length > 0], [1, true, true]);
  const ov = await O.overview();
  check('overview sections', Object.keys(ov), ['today', 'monthly', 'weekly', 'skills', 'research', 'actions']);   // 8.3
  check('overview actions', ov.actions, { permission: true, suggest: true, enabled: 2 });
  check('overview writes nothing', JSON.stringify([...mem.entries()].filter(([k]) => k !== 'abhify.reminders.v1')), before);
  check('no network', NET, 0);

  // ---------------- 8.5 connections: this browser's chats (grouped per chat), memories only with consent, Study, notebooks
  MSGS.push({ cid: 7, role: 'user', content: 'How do I tune the horizontal autoscaler for kubernetes pods?' },
    { cid: 7, role: 'assistant', content: 'Use the horizontal pod autoscaler.' }, { cid: 8, role: 'user', content: 'Recipe for bread' });
  MEMS.push({ id: 1, content: 'kubernetes autoscaler horizontal tuning is my job' });
  localStorage.setItem('abhify.study.v1', JSON.stringify({ lessons: { k8s: { title: 'Kubernetes autoscaling', markdown: 'The horizontal autoscaler scales pods.' } } }));
  const beforeConn = JSON.stringify([...mem.entries()]);
  const cn = await O.connections();
  check('connections: chat linked to lesson, memory left out without consent', [cn.links.map((l) => [l.a, l.b]), cn.counts.memory, cn.items['conversation:7'].ref],
    [[['conversation:7', 'lesson:k8s']], undefined, '7']);
  check('connections: reason names shared words', cn.links[0].reason.startsWith('Both mention ') && cn.links[0].words.includes('autoscaler'), true);
  GRANTS.add('assistant.memories.local');
  check('connections: memory joins with consent', (await O.connections()).counts.memory, 1);
  check('connections write nothing', JSON.stringify([...mem.entries()]), beforeConn);
  check('connections: no network', NET, 0);

  // ---------------- 9.2 Phase 3 graph: goals join, 8.9 hidden links move in (either order), corrections, deleted items cleaned
  GRANTS.delete('assistant.memories.local');                                  // (with the memory, autoscaler is in 3 of 5 items: too common to link)
  localStorage.setItem('abhify.connections.hidden.v1', JSON.stringify(['lesson:k8s|conversation:7']));
  const g0 = await O.graph();
  check('graph: 8.9 hidden link stays hidden', g0.links.filter((l) => l.a === 'conversation:7' && l.b === 'lesson:k8s').length, 0);
  check('graph: hidden list moved in once, in one order', store.json('abhify.graph.corrections.v1', null).hidden, ['conversation:7|lesson:k8s']);
  check('graph: goals are a source', g0.sources.goal >= 1, true);
  const goalId = (await O.graphItems()).find((it) => it.kind === 'goal').id;
  await O.correct({ op: 'unhide', a: 'lesson:k8s', b: 'conversation:7' });
  await O.correct({ op: 'add', a: 'conversation:7', b: goalId, note: 'for work' });
  const g1 = await O.graph();
  check('graph: your link first, then the suggestion', g1.links.map((l) => l.kind), ['yours', 'suggested']);
  check('graph: your note is the reason', g1.links[0].reason, 'Linked by you: for work');
  check('graph: a link to a missing item is refused', await throws(() => O.correct({ op: 'add', a: 'conversation:7', b: 'conversation:404' })), true);
  check('graph: focus and kind filters', [(await O.graph({ focus: goalId })).links.length, (await O.graph({ kinds: ['lesson'] })).links.map((l) => l.kind)], [1, ['suggested']]);
  MSGS.splice(0, MSGS.length, ...MSGS.filter((m) => m.cid !== 7));               // the chat is deleted
  const g2 = await O.graph();
  check('graph: deleting the chat removes your link to it', [g2.pruned, store.json('abhify.graph.corrections.v1', null).added], [1, []]);
  check('graph: no network', NET, 0);

  // ---------------- 8.0 model recommendation visibility (dismiss, remind later, quiet for a day after being seen)
  const M = await import(pathToFileURL(path.join(tmp, 'os-ui.js')).href);
  const base = { dismissed: [], later: {}, seen: {} };
  check('rec: new model shows', M.recVisible('x', base, 1000), true);
  check('rec: dismissed never shows', M.recVisible('x', { ...base, dismissed: ['x'] }, 1000, true), false);
  check('rec: remind later hides until then', [M.recVisible('x', { ...base, later: { x: 5000 } }, 1000, true), M.recVisible('x', { ...base, later: { x: 5000 } }, 6000)], [false, true]);
  check('rec: seen today stays quiet, same session still shows', [M.recVisible('x', { ...base, seen: { x: 1000 } }, 2000), M.recVisible('x', { ...base, seen: { x: 1000 } }, 2000, true),
    M.recVisible('x', { ...base, seen: { x: 1000 } }, 1000 + 86400001)], [false, true, true]);
  check('rec: no name, nothing', M.recVisible(null, base, 1), false);

  // ---------------- 9.8 the Study review reminder on the Web: off by default, once a day, in the app only
  const sd = (on) => JSON.stringify({ settings: { review_reminder: on }, cards: { a: { due: '2026-12-20' }, b: { due: '2027-01-01' }, c: { due: '2026-12-01', done: true } },
    reviews: { q: { due: '2026-12-22' }, r: { due: null } } });
  check('review reminder: off by default', M.reviewReminder('2026-12-22', [], JSON.stringify({ cards: { a: { due: '2026-12-20' } } })), []);
  check('review reminder: off', M.reviewReminder('2026-12-22', [], sd(false)), []);
  check('review reminder: on, 2 due', M.reviewReminder('2026-12-22', [], sd(true)).map((r) => [r.key, r.count, r.title, r.kind]), [['review|2026-12-22', 2, '2 reviews due', 'review']]);
  check('review reminder: once a day', M.reviewReminder('2026-12-22', ['review|2026-12-22'], sd(true)), []);
  check('review reminder: damaged data, nothing', M.reviewReminder('2026-12-22', [], '{bad'), []);

  fs.rmSync(tmp, { recursive: true, force: true });
  console.log(JSON.stringify({ passed, failed }));
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', got: String(e && e.stack || e) }] })); });
