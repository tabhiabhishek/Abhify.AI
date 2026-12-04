/* skills-core.js: 7.6 Learning & Career Intelligence rules (pure). Same rules as backend/skills_core.py and Android
   learn/SkillsCore.kt; shared cases in backend/tests/data/skills_cases.json. Integers only, identical on every platform. */
import { isoOf, weekday, pct, dayOf } from './hub-core.js';
import { findSkills, extractSkills, MAX_GAPS } from './study-core.js';

export const W_MCQ = 60, W_LESSONS = 30, W_CARDS = 10, FULL_AFTER = 10;
export const STAGES = ['saved', 'applied', 'interview', 'offer', 'rejected', 'withdrawn'];
export const ACTIVE = ['saved', 'applied', 'interview'];
export const MAX_JOB_TEXT = 20000;
export const HAVE_AT = 70, WEAK_AT = 40;
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const squash = (s) => String(s ?? '').split(/\s+/).filter(Boolean).join(' ');
const int = (x) => Math.max(0, Math.trunc(Number(x) || 0));

export function level(score) { return score < WEAK_AT ? 'Needs work' : score < HAVE_AT ? 'Developing' : 'Strong'; }
export function confidence(evidence) { return evidence < 5 ? 'low' : evidence < 20 ? 'medium' : 'high'; }

export function scoreOf(answered, correct, lessonsDone, lessonsTotal, cards, learned) {
  const parts = [];
  if (answered > 0) parts.push([W_MCQ, Math.floor((correct * Math.min(answered, FULL_AFTER) * 1000) / (answered * FULL_AFTER))]);
  if (lessonsTotal > 0) parts.push([W_LESSONS, Math.floor((Math.min(lessonsDone, lessonsTotal) * 1000) / lessonsTotal)]);
  if (cards > 0) parts.push([W_CARDS, Math.floor((Math.min(learned, cards) * 1000) / cards)]);
  if (!parts.length) return 0;
  const w = parts.reduce((a, p) => a + p[0], 0);
  const total = parts.reduce((a, p) => a + p[0] * p[1], 0);
  return Math.floor((total * 200 + w * 1000) / (2 * w * 1000));
}

export function careerSkills(topic, taxonomy) {
  const found = findSkills(topic || '', taxonomy);
  const t = squash(topic).slice(0, 80);
  return found.length ? found : (t ? [t] : []);
}

export function skills(inputs, taxonomy) {
  const acc = new Map();
  const add = (s, k, n) => {
    if (!acc.has(s)) acc.set(s, { answered: 0, correct: 0, lessons_done: 0, lessons_total: 0, cards: 0, cards_learned: 0, to_review: 0 });
    acc.get(s)[k] += int(n);
  };
  const i = inputs || {};
  for (const [s, m] of Object.entries(i.mcq || {})) { add(s, 'answered', m.answered); add(s, 'correct', m.correct); }
  for (const [t, m] of Object.entries(i.career || {})) for (const s of careerSkills(t, taxonomy)) { add(s, 'answered', m.answered); add(s, 'correct', m.correct); }
  for (const [s, l] of Object.entries(i.lessons || {})) { add(s, 'lessons_done', l.done); add(s, 'lessons_total', l.total); }
  for (const [s, c] of Object.entries(i.cards || {})) { add(s, 'cards', c.total); add(s, 'cards_learned', c.learned); }
  for (const [s, n] of Object.entries(i.reviews || {})) add(s, 'to_review', n);
  const rows = [];
  for (const [s, a] of acc) {
    a.correct = Math.min(a.correct, a.answered);
    const evidence = a.answered + a.lessons_done + a.cards;
    if (!evidence) continue;
    const score = scoreOf(a.answered, a.correct, a.lessons_done, a.lessons_total, a.cards, a.cards_learned);
    rows.push({ skill: s, score, level: level(score), confidence: confidence(evidence), ...a });
  }
  rows.sort((x, y) => (y.score - x.score) || cmp(x.skill, y.skill));
  const sure0 = rows.filter((r) => r.confidence !== 'low');
  const sure = sure0.length ? sure0 : rows;
  const focus = [...sure].sort((x, y) => (x.score - y.score) || cmp(x.skill, y.skill)).filter((r) => r.score < HAVE_AT).slice(0, 3).map((r) => r.skill);
  const strongest = rows.filter((r) => r.score >= HAVE_AT).slice(0, 3).map((r) => r.skill);
  const overall = rows.length ? Math.floor((rows.reduce((a, r) => a + r.score, 0) * 2 + rows.length) / (2 * rows.length)) : 0;
  return { skills: rows, overall, focus, strongest,
    counts: { strong: rows.filter((r) => r.level === 'Strong').length, developing: rows.filter((r) => r.level === 'Developing').length,
      needs_work: rows.filter((r) => r.level === 'Needs work').length } };
}

export function period(events, first, last) {   // 8.0: also used by the monthly review (os-core.js)
  const days = new Set(); let lessons = 0, seconds = 0, answered = 0, correct = 0;
  for (const e of events) {
    const d = Math.trunc(Number(e.day));
    if (d < first || d > last) continue;
    const n = int(e.n);
    if (e.kind === 'active' || n > 0) days.add(d);
    if (e.kind === 'lesson') lessons += n;
    else if (e.kind === 'seconds') seconds += n;
    else if (e.kind === 'answer') { answered += n; correct += Math.min(n, int(e.ok)); }
  }
  return { active_days: days.size, lessons, minutes: Math.floor(seconds / 60), answered, correct, accuracy: answered ? pct(correct, answered) : null };
}

export function weekly(events, today) {
  const monday = today - weekday(today);
  const th = period(events || [], monday, today), la = period(events || [], monday - 7, monday - 1);
  const change = {};
  for (const k of ['active_days', 'lessons', 'minutes', 'answered']) change[k] = th[k] - la[k];
  return { week_start: isoOf(monday), today: isoOf(today), this: th, last: la, change };
}

export function validateJob(job) {
  const title = squash(job.title);
  if (!title) throw new Error('Give the job a title.');
  const stage = job.stage || 'saved';
  if (!STAGES.includes(stage)) throw new Error('Unknown application stage.');
  for (const k of ['applied_on', 'next_date']) if (job[k]) dayOf(String(job[k]));
  const text = String(job.text ?? '');
  if (text.length > MAX_JOB_TEXT) throw new Error('The job description is too long (20,000 characters at most).');
  return { ...job, title: title.slice(0, 120), company: squash(job.company).slice(0, 120), stage, text: text.trim(),
    notes: String(job.notes ?? '').trim().slice(0, 2000), next_step: squash(job.next_step).slice(0, 200),
    applied_on: job.applied_on || null, next_date: job.next_date || null };
}

export function jobMatch(text, taxonomy, masteryRows, declared) {
  const ex = extractSkills(text || '', taxonomy);
  const mine = new Map((masteryRows || []).map((r) => [r.skill, r.score]));
  const dec = new Set((declared || []).map((s) => String(s).trim().toLowerCase()).filter(Boolean));
  const row = (s) => {
    const score = mine.has(s) ? mine.get(s) : null;
    const status = dec.has(s.toLowerCase()) || (score !== null && score >= HAVE_AT) ? 'have' : score !== null ? 'weak' : 'missing';
    return { skill: s, status, score };
  };
  const req = ex.required.map(row), pref = ex.preferred.map(row);
  const have = req.filter((r) => r.status === 'have').length;
  const study = [...req.filter((r) => r.status !== 'have'), ...pref.filter((r) => r.status !== 'have')].map((r) => r.skill);
  return { required: req, preferred: pref, match: req.length ? pct(have, req.length) : null, study_next: study.slice(0, MAX_GAPS) };
}

export function pipeline(jobs, today) {
  const counts = Object.fromEntries(STAGES.map((s) => [s, 0]));
  const overdue = [], upcoming = [];
  for (const j of jobs || []) {
    const st = j.stage || 'saved';
    counts[st] = (counts[st] || 0) + 1;
    if (ACTIVE.includes(st) && j.next_date) {
      const d = dayOf(j.next_date);
      if (d < today) overdue.push(j.id);
      else if (d <= today + 7) upcoming.push([d, j.id]);
    }
  }
  upcoming.sort((a, b) => (a[0] - b[0]) || cmp(a[1], b[1]));
  return { counts, active: ACTIVE.reduce((a, s) => a + counts[s], 0), overdue, upcoming: upcoming.map((x) => x[1]) };
}

/* ---------- 8.4 learning path (same rule and cases as backend/skills_core.learning_path and Android SkillsCore.learningPath) ---------- */
export const MAX_PATH = 6;
const low = (a, b) => { const x = String(a).toLowerCase(), y = String(b).toLowerCase(); return x < y ? -1 : x > y ? 1 : 0; };
export function learningPath(rows, matches, limit = MAX_PATH) {
  const score = new Map(rows.map((r) => [r.skill, r.score ?? null]));
  const need = new Map();
  for (const m of matches || []) {
    const seen = new Set();
    for (const [weight, part] of [[2, m.required || []], [1, m.preferred || []]]) {
      for (const r of part) {
        const s = r.skill;
        if (!s || r.status === 'have' || seen.has(s)) continue;
        seen.add(s);
        const n = need.get(s) || { weight: 0, jobs: 0, missing: false };
        n.weight += weight; n.jobs += 1; n.missing = n.missing || r.status === 'missing' || (score.get(s) ?? null) === null;
        need.set(s, n);
      }
    }
  }
  const steps = [];
  const ordered = [...need.entries()].sort((a, b) => (b[1].weight - a[1].weight) || (Number(!a[1].missing) - Number(!b[1].missing))
    || ((score.get(a[0]) || 0) - (score.get(b[0]) || 0)) || low(a[0], b[0]));
  for (const [s, n] of ordered) {
    const sc = n.missing ? null : score.get(s) ?? null;
    const jobsTxt = `Asked for by ${n.jobs} saved job` + (n.jobs === 1 ? '' : 's');
    steps.push({ skill: s, action: sc === null ? 'learn' : 'practise', score: sc,
      reason: jobsTxt + (sc === null ? ' · not practised yet' : ` · your score ${sc} (${level(sc)})`) });
  }
  const weak = [...rows].sort((a, b) => ((a.score ?? 999) - (b.score ?? 999)) || low(a.skill, b.skill));
  for (const r of weak) {
    const v = r.score ?? null;
    if (v === null || v >= HAVE_AT || need.has(r.skill)) continue;
    steps.push({ skill: r.skill, action: 'practise', score: v, reason: `Your score ${v} (${level(v)})` });
  }
  return { steps: steps.slice(0, limit), jobs_considered: (matches || []).length };
}
