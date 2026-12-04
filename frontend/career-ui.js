/* 7.6 Learning & Career Intelligence: the "Skills & jobs" page.
   - My skills: one score per skill, derived from Study and career practice already on record (nothing new is stored).
   - This week: the weekly learning report (this week next to last week) and what to focus on next.
   - Jobs: saved job descriptions with an application stage and a skill-gap match (have / weak / missing).
   Windows: the local backend (/career/skills, /career/weekly, /career/jobs…; jobs in data/jobs.json on this computer).
   Web app: the same rules (skills-core.js) in this browser's storage only (Study data abhify.study.v1, jobs abhify.jobs.v1).
   Nothing is synced or sent anywhere. Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, store,
   stateHtml, PLATFORM). Loaded on first use. */
import * as kc from './skills-core.js';
import * as hc from './hub-core.js';
import * as sc from './study-core.js';

const JOBS_KEY = 'abhify.jobs.v1', STUDY_KEY = 'abhify.study.v1';
const offsetMin = () => -new Date().getTimezoneOffset();
const todayDay = () => hc.today(Date.now(), offsetMin());
const rid = (p) => p + (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)).replace(/-/g, '').slice(0, 10);
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));
const STAGE_TEXT = { saved: 'Saved', applied: 'Applied', interview: 'Interviewing', offer: 'Offer', rejected: 'Not successful', withdrawn: 'Withdrawn' };
let taxCache = null, tracksCache = null;
const loadJson = async (f) => (await fetch(f)).json();
const taxonomy = async () => (taxCache ??= (await loadJson('skills-taxonomy.json')).skills);
const tracks = async () => (tracksCache ??= await loadJson('study-tracks.json'));

/* ---------- the Web app's local store (same shapes the backend returns) ---------- */
const local = {
  study() { try { const d = JSON.parse(localStorage.getItem(STUDY_KEY) || '{}'); return { courses: {}, mcq: {}, cards: {}, reviews: {}, activity: [], ...d }; } catch { return { courses: {}, mcq: {}, cards: {}, reviews: {}, activity: [] }; } },
  async modulesOf(c) {                               // track courses keep their outline in the app files, custom ones in the course
    if (c.track) { const t = (await tracks()).tracks.find((x) => x.id === c.track); return t ? t.modules : []; }
    return c.modules || [];
  },
  async inputs() {
    const d = this.study();
    const done = new Set(Object.values(d.courses).flatMap((c) => c.done || []));
    const lessons = sc.lessonsPerSkill(await tracks(), done);
    for (const c of Object.values(d.courses)) {
      if (c.track) continue;
      for (const m of c.modules || []) for (const s of m.skills || []) {
        const r = lessons[s] ??= { done: 0, total: 0 };
        r.total += (m.lessons || []).length; r.done += (m.lessons || []).filter((l) => (c.done || []).includes(l.id)).length;
      }
    }
    const cards = {};
    for (const v of Object.values(d.cards || {})) {
      const c = d.courses[v.course || '']; if (!c) continue;
      const m = (await this.modulesOf(c)).find((x) => x.id === v.module);
      const skill = ((m && m.skills) || [])[0] || c.title;
      const r = cards[skill] ??= { total: 0, learned: 0 };
      r.total += 1; r.learned += (v.done || Number(v.times_right || 0) >= 2) ? 1 : 0;
    }
    const reviews = {};
    for (const r of Object.values(d.reviews || {})) if (!r.done && r.skill) reviews[r.skill] = (reviews[r.skill] || 0) + 1;
    return { mcq: d.mcq || {}, career: {}, lessons, cards, reviews };      // career MCQs need the desktop app
  },
  async skills() { return kc.skills(await this.inputs(), await taxonomy()); },
  events() {
    const d = this.study(), off = offsetMin(), out = [];
    for (const c of Object.values(d.courses)) {
      for (const h of c.history || []) if (h.kind === 'done' && h.at) out.push({ day: hc.today(h.at, off), kind: 'lesson', n: 1 });
      for (const [iso, secs] of Object.entries(c.days || {})) out.push({ day: hc.dayOf(iso), kind: 'seconds', n: Number(secs) || 0 });
    }
    for (const iso of d.activity || []) out.push({ day: hc.dayOf(iso), kind: 'active', n: 0 });
    return out;
  },
  async weekly() {
    const s = await this.skills();
    return { ...kc.weekly(this.events(), todayDay()), focus: s.focus, strongest: s.strongest, overall: s.overall, skills: s.skills.length };
  },
  data() { const d = store.json(JOBS_KEY, null); return d && Array.isArray(d.jobs) ? { declared: [], ...d } : { schema: 1, jobs: [], declared: [] }; },
  jobs() { const d = this.data(); return { jobs: d.jobs, declared: d.declared, pipeline: kc.pipeline(d.jobs, todayDay()), stages: kc.STAGES }; },
  saveJob(body, id = null) {
    const d = this.data(), now = Date.now(), old = id ? d.jobs.find((j) => j.id === id) : null;
    if (id && !old) throw new Error('Job not found');
    if (!old && d.jobs.length >= 300) throw new Error('You can save up to 300 jobs.');
    const { id: _i, created_at: _c, ...rest } = body;
    const j = kc.validateJob({ ...(old || { id: rid('j-'), created_at: now }), ...rest, updated_at: now });
    d.jobs = old ? d.jobs.map((x) => (x.id === j.id ? j : x)) : [...d.jobs, j];
    store.setJson(JOBS_KEY, d); return j;
  },
  deleteJob(id) { const d = this.data(), n = d.jobs.length; d.jobs = d.jobs.filter((j) => j.id !== id); store.setJson(JOBS_KEY, d); return n !== d.jobs.length; },
  setDeclared(list) {
    const out = [];
    for (const s of list || []) { const t = String(s).split(/\s+/).filter(Boolean).join(' ').slice(0, 80); if (t && !out.some((x) => x.toLowerCase() === t.toLowerCase())) out.push(t); }
    const d = this.data(); d.declared = out.slice(0, 100); store.setJson(JOBS_KEY, d); return { declared: d.declared };
  },
  async path() {                                            // 8.4: My skills + every saved job with a description
    const d = this.data(), s = await this.skills();
    const matches = [];
    for (const j of d.jobs) if (String(j.text || '').trim()) matches.push(await this.match(j.id));
    return kc.learningPath(s.skills, matches);
  },
  async match(id) {
    const d = this.data(), j = d.jobs.find((x) => x.id === id); if (!j) throw new Error('Job not found');
    return kc.jobMatch(j.text || '', await taxonomy(), (await this.skills()).skills, d.declared);
  },
};

const o = () => `offset=${offsetMin()}`;
const K = {
  skills: () => (web() ? local.skills() : api('/career/skills')),
  weekly: () => (web() ? local.weekly() : api(`/career/weekly?${o()}`)),
  jobs: () => (web() ? local.jobs() : api(`/career/jobs?${o()}`)),
  saveJob: (body, id) => (web() ? local.saveJob(body, id) : api(id ? `/career/jobs/${encodeURIComponent(id)}` : '/career/jobs', { method: id ? 'PATCH' : 'POST', body })),
  deleteJob: (id) => (web() ? local.deleteJob(id) : api(`/career/jobs/${encodeURIComponent(id)}`, { method: 'DELETE' })),
  setDeclared: (skills) => (web() ? local.setDeclared(skills) : api('/career/declared', { method: 'PUT', body: { skills } })),
  match: (id) => (web() ? local.match(id) : api(`/career/jobs/${encodeURIComponent(id)}/match`)),
  path: () => (web() ? local.path() : api('/career/path')),                                                    // 8.4
};

/* ---------- views ---------- */
let TAB = 'skills', J = null;
const bar = (v, label) => `<div class="hub-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${v}" aria-label="${esc(label)}"><span style="width:${v}%"></span></div>`;
const delta = (n) => (n > 0 ? `+${n}` : String(n));

/* 8.4: the learning path (what to learn next, with the reason) above My skills */
function pathView(p) {
  if (!p || !p.steps.length) return '';
  return `<section class="card path-card" aria-label="Your learning path"><div class="card-head"><h3 class="set-h">Your learning path</h3>
      <span class="muted small">${p.jobs_considered ? `from My skills and ${p.jobs_considered} saved job${p.jobs_considered === 1 ? '' : 's'}` : 'from My skills'}</span></div>
    <ol class="path-list">${p.steps.map((st) => `<li><b>${esc(st.skill)}</b> <span class="tag">${st.action === 'learn' ? 'Start learning' : 'Practise'}</span><br><span class="muted small">${esc(st.reason)}</span></li>`).join('')}</ol>
    <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-path-study>Open Study</button></div></section>`;
}

function skillsView(s, p) {
  if (!s.skills.length) return pathView(p) + stateHtml('empty', 'No skills yet', 'Answer some Study or career practice questions, finish lessons or review flashcards. Your skills appear here, scored from that practice.', true);
  return pathView(p) + `<p class="small">Overall <b>${s.overall}</b> · ${s.counts.strong} strong · ${s.counts.developing} developing · ${s.counts.needs_work} need work</p>
    ${s.focus.length ? `<p class="small">Focus next: <b>${s.focus.map(esc).join(', ')}</b></p>` : ''}
    <div class="list">${s.skills.map((r) => `<div class="card"><div class="card-head"><b>${esc(r.skill)}</b><span class="tag">${esc(r.level)}</span></div>
      <p class="small">${r.score} / 100 · evidence ${esc(r.confidence)}${r.answered ? ` · ${r.correct} of ${r.answered} answers right` : ''}${r.lessons_total ? ` · lessons ${r.lessons_done} of ${r.lessons_total}` : ''}${r.cards ? ` · flashcards ${r.cards_learned} of ${r.cards} learned` : ''}${r.to_review ? ` · ${r.to_review} to review` : ''}</p>
      ${bar(r.score, `${r.skill} score`)}</div>`).join('')}</div>
    <p class="muted small">Scores: answers 60% (counted fully after 10), lessons 30%, flashcards 10%. Parts without practice are left out.</p>`;
}

function weekView(w) {
  const row = (label, k, unit = '') => `<tr><th scope="row">${label}</th><td>${w.this[k]}${unit}</td><td>${w.last[k]}${unit}</td><td>${delta(w.change[k])}</td></tr>`;
  return `<p class="small">Week of ${esc(w.week_start)} (to ${esc(w.today)})</p>
    <table class="tbl"><thead><tr><th scope="col"></th><th scope="col">This week</th><th scope="col">Last week</th><th scope="col">Change</th></tr></thead><tbody>
      ${row('Active days', 'active_days')}${row('Lessons finished', 'lessons')}${row('Study time', 'minutes', ' min')}${row('Practice answers', 'answered')}
      <tr><th scope="row">Accuracy</th><td>${w.this.accuracy ?? '—'}${w.this.accuracy != null ? '%' : ''}</td><td>${w.last.accuracy ?? '—'}${w.last.accuracy != null ? '%' : ''}</td><td></td></tr></tbody></table>
    ${w.focus.length ? `<p class="small">Focus next: <b>${w.focus.map(esc).join(', ')}</b></p>` : ''}${w.strongest.length ? `<p class="small">Strongest: ${w.strongest.map(esc).join(', ')}</p>` : ''}
    <p class="muted small">From your recorded study only${web() ? ' in this browser' : ''}. ${web() ? '' : 'Career practice answers count with their dates; '}Study quiz answers count as active days.</p>`;
}

function jobForm(j = {}) {
  return `<div class="card" data-job-form="${esc(j.id || '')}"><h3>${j.id ? 'Edit job' : 'Save a job'}</h3>
    <label class="field">Job title<input class="input" data-f="title" maxlength="120" value="${esc(j.title || '')}" required></label>
    <label class="field">Company (optional)<input class="input" data-f="company" maxlength="120" value="${esc(j.company || '')}"></label>
    <label class="field">Stage<select class="select" data-f="stage">${kc.STAGES.map((s) => `<option value="${s}" ${(j.stage || 'saved') === s ? 'selected' : ''}>${STAGE_TEXT[s]}</option>`).join('')}</select></label>
    <label class="field">Applied on (optional)<input class="input" type="date" data-f="applied_on" value="${esc(j.applied_on || '')}"></label>
    <label class="field">Next step (optional)<input class="input" data-f="next_step" maxlength="200" value="${esc(j.next_step || '')}"></label>
    <label class="field">Next step date (optional)<input class="input" type="date" data-f="next_date" value="${esc(j.next_date || '')}"></label>
    <label class="field">Job description (paste it; used for the skill match)<textarea class="input" rows="6" data-f="text" maxlength="20000">${esc(j.text || '')}</textarea></label>
    <label class="field">Notes (optional)<textarea class="input" rows="2" data-f="notes" maxlength="2000">${esc(j.notes || '')}</textarea></label>
    <div class="row-tight"><button class="btn btn-primary btn-sm" data-job-save>Save</button><button class="btn btn-ghost btn-sm" data-cancel>Cancel</button></div></div>`;
}

function jobCard(j, p) {
  const late = p.overdue.includes(j.id);
  return `<div class="card" data-job="${esc(j.id)}"><div class="card-head"><b>${esc(j.title)}${j.company ? ` <span class="muted small">· ${esc(j.company)}</span>` : ''}</b><span class="tag">${esc(STAGE_TEXT[j.stage] || j.stage)}</span></div>
    <p class="small">${j.applied_on ? `Applied ${esc(j.applied_on)}` : j.stage === 'saved' ? 'Not applied yet' : 'No applied date'}${j.next_step || j.next_date ? ` · next: ${esc(j.next_step || 'step')}${j.next_date ? ` ${late ? 'was due' : 'on'} ${esc(j.next_date)}` : ''}` : ''}</p>
    <label class="field">Stage<select class="select" data-job-stage aria-label="${esc(j.title)} stage">${kc.STAGES.map((s) => `<option value="${s}" ${j.stage === s ? 'selected' : ''}>${STAGE_TEXT[s]}</option>`).join('')}</select></label>
    <div data-match></div>
    <div class="row-tight"><button class="btn btn-ghost btn-sm" data-job-match ${j.text ? '' : 'disabled title="Paste the job description first"'}>Skill match</button><button class="btn btn-ghost btn-sm" data-job-edit>Edit</button><button class="btn btn-ghost btn-sm" data-job-del>Delete</button></div></div>`;
}

function matchView(m) {
  if (!m.required.length && !m.preferred.length) return '<p class="muted small">No skills from the skills list were found in this description.</p>';
  const chip = (r) => `<span class="chip" title="${r.score != null ? `My skills: ${r.score}` : 'no practice recorded'}">${r.status === 'have' ? '✓' : r.status === 'weak' ? '◐' : '○'} ${esc(r.skill)} <span class="sr-only">${r.status === 'have' ? 'you have it' : r.status === 'weak' ? 'still developing' : 'missing'}</span></span>`;
  return `<p class="small">${m.match != null ? `You have <b>${m.match}%</b> of the required skills.` : 'No required skills found.'}</p>
    ${m.required.length ? `<p class="muted small">Required</p><div class="chips">${m.required.map(chip).join('')}</div>` : ''}
    ${m.preferred.length ? `<p class="muted small">Nice to have</p><div class="chips">${m.preferred.map(chip).join('')}</div>` : ''}
    ${m.study_next.length ? `<p class="small">Study next: ${m.study_next.map(esc).join(', ')}</p>` : ''}
    <p class="muted small">✓ you listed it or My skills shows it strong · ◐ practised but still developing · ○ no practice recorded</p>`;
}

function jobsView(r) {
  const p = r.pipeline;
  return `<div class="card-head"><p class="small">${p.active} active · ${kc.STAGES.filter((s) => p.counts[s]).map((s) => `${STAGE_TEXT[s]} ${p.counts[s]}`).join(' · ') || 'no jobs yet'}${p.overdue.length ? ` · <b>${p.overdue.length} next step${p.overdue.length === 1 ? '' : 's'} overdue</b>` : ''}</p>
      <button class="btn btn-ghost btn-sm" id="jobAdd">Save a job</button></div>
    <div id="jobFormBox"></div>
    <label class="field">Skills you have (comma separated, used in every match)<input class="input" id="jobDeclared" maxlength="2000" value="${esc(r.declared.join(', '))}"></label>
    <button class="btn btn-ghost btn-sm" id="jobDeclaredSave">Save skills</button>
    ${r.jobs.length ? `<div class="list">${r.jobs.map((j) => jobCard(j, p)).join('')}</div>` : stateHtml('empty', 'No saved jobs', 'Save a job description to track your application and see which of its skills you have.', true)}`;
}

async function render() {
  const box = $('#skillsBody');
  $$('#skillsTabs [data-tab]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === TAB)));
  box.innerHTML = skeleton(2);
  try {
    if (TAB === 'skills') { const [s, p] = await Promise.all([K.skills(), K.path().catch(() => null)]); box.innerHTML = skillsView(s, p); }
    else if (TAB === 'week') box.innerHTML = weekView(await K.weekly());
    else { J = await K.jobs(); box.innerHTML = jobsView(J); }
  } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load this view", errText(e)); }
}

function readForm(card) {
  const v = (k) => card.querySelector(`[data-f="${k}"]`).value;
  return { title: v('title'), company: v('company'), stage: v('stage'), applied_on: v('applied_on') || null, next_step: v('next_step'), next_date: v('next_date') || null, text: v('text'), notes: v('notes') };
}

function click(ev) {
  const b = ev.target.closest('button'); if (!b) return;
  const run = (p) => Promise.resolve().then(p).then(render).catch((e) => toast(errText(e)));
  if (b.dataset.tab) { TAB = b.dataset.tab; render(); return; }
  if (b.dataset.pathStudy !== undefined) { closeSheet('skillsSheet'); window.switchTab?.('study'); return; }   // 8.4
  if (b.dataset.cancel !== undefined) { b.closest('.card').remove(); return; }
  if (b.id === 'jobAdd') { $('#jobFormBox').innerHTML = jobForm(); $('#jobFormBox [data-f="title"]').focus(); return; }
  if (b.id === 'jobDeclaredSave') { run(() => K.setDeclared($('#jobDeclared').value.split(','))); return; }
  if (b.dataset.jobSave !== undefined) {
    const card = b.closest('[data-job-form]'), body = readForm(card);
    if (!body.title.trim()) { toast('Give the job a title.'); return; }
    run(() => K.saveJob(body, card.dataset.jobForm || null)); return;
  }
  const jc = b.closest('[data-job]'), j = jc && J && J.jobs.find((x) => x.id === jc.dataset.job); if (!j) return;
  if (b.dataset.jobEdit !== undefined) { jc.outerHTML = jobForm(j); return; }
  if (b.dataset.jobDel !== undefined) { if (confirm(`Delete this saved job?\n\n${j.title}`)) run(() => K.deleteJob(j.id)); return; }
  if (b.dataset.jobMatch !== undefined) {
    const out = jc.querySelector('[data-match]'); out.innerHTML = '<p class="muted small">Matching…</p>';
    Promise.resolve(K.match(j.id)).then((m) => { out.innerHTML = matchView(m); }).catch((e) => { out.innerHTML = ''; toast(errText(e)); });
  }
}
function change(ev) {
  const t = ev.target; if (!t.matches('[data-job-stage]')) return;
  const jc = t.closest('[data-job]');
  Promise.resolve(K.saveJob({ stage: t.value }, jc.dataset.job)).then(render).catch((e) => toast(errText(e)));
}

let wired = false;
export async function openSkills(tab = null) {
  closePages(); openSheet('skillsSheet');
  if (!wired) {
    wired = true;
    $('#skillsSheet').addEventListener('click', click);
    $('#skillsBody').addEventListener('change', change);
    $('#skillsClose').addEventListener('click', () => closeSheet('skillsSheet'));
  }
  $('#skillsWhere').textContent = web() ? 'Everything here stays in this browser on this device; nothing is synced.' : 'Everything here stays on this computer; nothing is synced or sent.';
  if (tab) TAB = tab;
  render();
}

/* Test hooks (the Node harness): the Web app's local store only. */
export const _local = local;
