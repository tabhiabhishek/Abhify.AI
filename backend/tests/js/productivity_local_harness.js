/* 7.4: the Web app's local Calendar/Focus store (frontend/productivity-ui.js `_local`) with a fake localStorage and clock.
   Usage: node productivity_local_harness.js [frontend dir]. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const FRONT = process.argv[2] || path.resolve(__dirname, '..', '..', '..', 'frontend');
let passed = 0; const failed = [];
function check(name, got, want) { const g = JSON.stringify(got), w = JSON.stringify(want); if (g === w) passed++; else failed.push({ name, got: g.slice(0, 400), want: w.slice(0, 400) }); }

const mem = new Map();
globalThis.localStorage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
globalThis.store = { json: (k, f) => { try { return JSON.parse(localStorage.getItem(k)) ?? f; } catch { return f; } }, setJson: (k, v) => localStorage.setItem(k, JSON.stringify(v)) };
globalThis.PLATFORM = 'web';
let NOW = Date.UTC(2026, 11, 1, 8, 0, 0); const realNow = Date.now; Date.now = () => NOW;

const ICS = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'BEGIN:VEVENT', 'UID:a@x', 'SUMMARY:Standup', 'DTSTART:20261201T090000Z', 'DTEND:20261201T091500Z',
  'RRULE:FREQ=DAILY;COUNT=3', 'END:VEVENT', 'BEGIN:VEVENT', 'UID:b@x', 'SUMMARY:Dentist', 'DTSTART;VALUE=DATE:20261205', 'END:VEVENT', 'END:VCALENDAR', ''].join('\r\n');

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-74l-'));
  let L;
  try {
    for (const n of ['ics-core', 'focus-core']) fs.copyFileSync(path.join(FRONT, `${n}.js`), path.join(tmp, `${n}.mjs`));
    const ui = fs.readFileSync(path.join(FRONT, 'productivity-ui.js'), 'utf8').replace("'./ics-core.js'", "'./ics-core.mjs'").replace("'./focus-core.js'", "'./focus-core.mjs'");
    fs.writeFileSync(path.join(tmp, 'p.mjs'), ui);
    L = (await import(pathToFileURL(path.join(tmp, 'p.mjs')).href))._local;
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }

  // calendar: preview saves nothing; selective import; duplicates skipped and flagged; edit; delete
  const pv = L.preview(ICS);
  check('preview events', pv.events.map((e) => [e.title, e.duplicate]), [['Standup', false], ['Dentist', false]]);
  check('preview occurrences', pv.events[0].occurrences.length, 3);
  check('preview saves nothing', localStorage.getItem('abhify.calendar.v1'), null);
  check('import selected', L.importEvents(ICS, ['uid:a@x'], 'work.ics'), { added: 1, skipped_duplicates: 0, errors: [] });
  check('preview flags duplicate', L.preview(ICS).events.map((e) => e.duplicate), [true, false]);
  check('import skips duplicate', L.importEvents(ICS, ['uid:a@x', 'uid:b@x'], 'work.ics'), { added: 1, skipped_duplicates: 1, errors: [] });
  const ev = L.events();
  check('events sorted with occurrences', [ev.length, ev[0].title, ev[0].occurrences.length], [2, 'Standup', 3]);
  const d = ev.find((e) => e.title === 'Dentist');
  check('edit', L.edit(d.id, { title: 'Dentist (moved)', location: 'Clinic', description: '' }).location, 'Clinic');
  check('delete', [L.remove(d.id), L.remove(d.id), L.events().length], [true, false, 1]);
  localStorage.setItem('abhify.calendar.v1', '{broken');
  check('damaged storage reads as empty, no crash', L.events().length, 0);

  // focus: survives a "restart" (state is timestamps) and completes at its real end; one session at a time; settings checked
  const task = { type: 'study_course', ref: 'c-1', title: 'Kubernetes' };
  L.start('focus', 25, 'write', task);
  let threw = false; try { L.start('focus', 5, '', null); } catch { threw = true; } check('one session at a time', threw, true);
  NOW += 10 * 60000; L.act('pause'); NOW += 5 * 60000; L.act('resume'); NOW += 60 * 60000;
  const st = L.state();
  check('completed at real end while closed', [st.current, st.history[0].state, st.history[0].ended_at, st.history[0].task.title],
    [null, 'completed', Date.UTC(2026, 11, 1, 8, 30, 0), 'Kubernetes']);
  check('next kind after one focus', st.next_kind, 'short_break');
  check('stats today', [st.stats.today_minutes, st.stats.today_sessions], [25, 1]);
  L.start('short_break', null, '', null); check('break uses the setting', L.state().current.planned_ms, 5 * 60000);
  check('cancel', [L.act('cancel').current, L.state().history[0].state], [null, 'cancelled']);
  threw = false; try { L.settings({ focus: 0 }); } catch { threw = true; } check('settings validated', threw, true);
  check('settings saved', L.settings({ focus: 50 }).settings.focus, 50);

  // task links: this browser's Study courses, read-only
  localStorage.setItem('abhify.study.v1', JSON.stringify({ courses: { 'c-1': { id: 'c-1', title: 'Kubernetes' } } }));
  check('task links', L.tasks(), [{ type: 'study_course', ref: 'c-1', title: 'Kubernetes' }]);
  check('study data untouched', JSON.parse(localStorage.getItem('abhify.study.v1')).courses['c-1'], { id: 'c-1', title: 'Kubernetes' });
  Date.now = realNow;
  console.log(JSON.stringify({ passed, failed }));
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [...failed, { name: 'crash', got: String(e && e.stack || e) }] })); });
