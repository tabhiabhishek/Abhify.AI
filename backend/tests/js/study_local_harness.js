/* 7.2 Study (Web, no backend): frontend/study-local.js scenarios with an in-memory storage and a fake AI.
   Usage: node study_local_harness.js [frontend dir]. Prints {"passed", "failed"}; exit 1 on failure. */
'use strict';
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');
const FRONT = process.argv[2] || path.resolve(__dirname, '..', '..', '..', 'frontend');
let passed = 0; const failed = [];
function ok(name, cond, extra) { if (cond) passed++; else failed.push({ name, extra: extra === undefined ? '' : JSON.stringify(extra).slice(0, 300) }); }

const LESSON = ['In simple words', 'Going deeper', 'Advanced: production and architecture', 'Common mistakes', 'Practice exercise']
  .map((h) => `## ${h}\n${'Text about the topic. '.repeat(8)}`).join('\n');
let n = 0;
let ai = async function aiImpl(prompt, opts = {}) {
  if (!opts.json) return prompt.includes('Write an accurate lesson') ? LESSON : 'A kind tutor answer.';
  if (prompt.includes('syllabus')) return JSON.stringify({ summary: 'Prepares you.', objectives: ['x'], optional: ['aiml-math', 'nope'], focus: { 'aiml-llm': 'core', zz: 'no' } });
  if (prompt.includes('flashcards')) return JSON.stringify({ cards: [1, 2, 3, 4, 5, 6].map((i) => ({ front: `Question ${i}?`, back: `Answer ${i}.` })) });
  if (prompt.includes('capstone')) return JSON.stringify({ title: 'RAG app', brief: 'Build.', milestones: ['a', 'b', 'c', 'd'] });
  if (prompt.includes('STAR')) return JSON.stringify({ scores: { situation: 4, task: 3, action: 4, result: 2 }, missing: ['numbers'], improved: 'I led it.' });
  if (prompt.includes('multiple-choice')) {
    n++;
    return 'Sure! ' + JSON.stringify({ questions: [0, 1, 2, 3, 4, 5].map((i) => ({ q: `Batch ${n} question number ${i} about the topic?`, options: ['a1', 'b2', 'c3', 'd4'], answer: 2, explanation: 'Because.' }))
      .concat([{ q: 'bad', options: ['x'], answer: 9, explanation: '' }]) });
  }
  return '{}';
};

(async () => {
  const tmp = fs.mkdtempSync(path.join(require('os').tmpdir(), 'abhify-sl-'));
  let mod;
  try {
    fs.copyFileSync(path.join(FRONT, 'study-core.js'), path.join(tmp, 'study-core.mjs'));
    fs.copyFileSync(path.join(FRONT, 'learning-core.js'), path.join(tmp, 'learning-core.mjs'));
    fs.writeFileSync(path.join(tmp, 'study-local.mjs'), fs.readFileSync(path.join(FRONT, 'study-local.js'), 'utf8').replace("'./study-core.js'", "'./study-core.mjs'").replace("'./learning-core.js'", "'./learning-core.mjs'"));
    mod = await import(pathToFileURL(path.join(tmp, 'study-local.mjs')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  const mem = new Map();
  const storage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)) };
  const loadJson = async (f) => JSON.parse(fs.readFileSync(path.join(FRONT, f), 'utf8'));
  const L = mod.createLocal({ storage, ai: (p2, o) => ai(p2, o), loadJson });
  const h = (m, p, b) => L.handle(m, p, b);
  const err = async (fn) => { try { await fn(); return null; } catch (e) { return e; } };
  // 10.2: the local day, as the app uses (toISOString is UTC: still yesterday from midnight to 05:30 India time)
  const pad2 = (n) => String(n).padStart(2, '0'), d0 = new Date();
  const todayIso = `${d0.getFullYear()}-${pad2(d0.getMonth() + 1)}-${pad2(d0.getDate())}`;

  const c = await h('POST', '/learn/courses', { track: 'aiml' });
  ok('course', c.id === 'c-aiml');
  ok('one per track', (await h('POST', '/learn/courses', { track: 'aiml' })).id === 'c-aiml');
  ok('unknown track', (await err(() => h('POST', '/learn/courses', { track: 'zz' })))?.status === 400);
  await h('PUT', '/learn/courses/c-aiml/prefs', { target: 'LLM / GenAI Engineer', level: 'advanced', minutes: 60 });
  const ov = await h('POST', '/learn/courses/c-aiml/overview', {});
  ok('overview keeps only real modules', JSON.stringify(ov.optional) === '["aiml-math"]' && Object.keys(ov.focus).join() === 'aiml-llm', ov);
  let dash = await h('GET', '/learn/courses/c-aiml/dashboard');
  ok('nothing invented', dash.progress === 0 && dash.assessment.percent === null && dash.seconds === 0, dash.assessment);
  ok('optional last', dash.next_lesson.id.startsWith('aiml-ml'), dash.next_lesson);
  const lid = dash.next_lesson.id;
  const les = await h('POST', '/learn/lesson', { course_id: 'c-aiml', lesson_id: lid });
  ok('lesson', !les.cached && les.markdown.includes('## In simple words'));
  ok('lesson cached', (await h('POST', '/learn/lesson', { course_id: 'c-aiml', lesson_id: lid })).cached === true);
  await h('POST', '/learn/lesson/done', { course_id: 'c-aiml', lesson_id: lid });
  await h('POST', '/learn/courses/c-aiml/exercise', { course_id: 'c-aiml', lesson_id: lid });
  await h('POST', '/learn/courses/c-aiml/time', { seconds: 300 });
  await h('POST', '/learn/courses/c-aiml/time', { seconds: 9999 });                    // capped at 600 per report
  const b1 = await h('POST', '/learn/mcq', { course_id: 'c-aiml', round: 0, level: 'auto' });
  ok('mcq batch validated', b1.questions.length === 5 && b1.questions.every((q) => q.options[q.answer] === 'c3'), b1.questions.length);
  ok('mcq skips optional', b1.module_id !== 'aiml-math');
  const b2 = await h('POST', '/learn/mcq', { course_id: 'c-aiml', round: 1, avoid: b1.questions.map((q) => q.q) });
  ok('next module', b2.module_id !== b1.module_id);
  const q = b1.questions[0];
  for (const right of [false, false, false, true]) await h('POST', '/learn/mcq/answer', { skill: q.skill, question: q, correct: right, course_id: 'c-aiml', module_id: q.module_id });
  dash = await h('GET', '/learn/courses/c-aiml/dashboard');
  ok('dashboard', dash.lessons_done === 1 && dash.exercises_done === 1 && dash.seconds === 900 && dash.assessment.percent === 25, dash);
  ok('weak topic', dash.weak[0]?.id === q.module_id && dash.revision.wrong_this_week === 3 && dash.streak === 1, dash.weak);
  ok('weak practice', (await h('POST', '/learn/mcq', { course_id: 'c-aiml', round: 0, weak: true })).module_id === q.module_id);
  await h('POST', '/learn/courses/c-aiml/cards', { course_id: 'c-aiml', lesson_id: lid });
  const due = (await h('GET', '/learn/cards?course_id=c-aiml')).cards;
  ok('cards due', due.length === 6);
  const g = await h('POST', `/learn/cards/${due[0].id}`, { remembered: true });
  ok('card scheduled', g.times_right === 1 && g.due > todayIso, g);
  ok('one less due', (await h('GET', '/learn/cards?course_id=c-aiml')).cards.length === 5);
  ok('weekly revision', (await h('GET', '/learn/cards?course_id=c-aiml&weekly=true')).cards.length === 6);
  // ---- 9.8 dev.2: four buttons, one Due today queue, statistics, the reminder (off by default)
  const rt = await h('GET', '/learn/review/today');
  ok('due today queue', rt.cards.length === 5 && rt.count === rt.cards.length + rt.due.length && rt.cap === 50 && rt.waiting === 0 && rt.reminder === false, rt);
  const ga = await h('POST', `/learn/cards/${due[1].id}`, { grade: 'again' });
  ok('again comes back today', ga.due === todayIso && ga.lapses === 1 && ga.times_right === 0, ga);
  const ge = await h('POST', `/learn/cards/${due[2].id}`, { grade: 'easy' });
  ok('easy: three days', ge.interval === 3 && ge.ease === 2.65, ge);
  ok('unknown grade refused', (await err(() => h('POST', `/learn/cards/${due[3].id}`, { grade: 'perfect' })))?.status === 422);
  const rt2 = await h('GET', '/learn/review/today');
  const lg = JSON.parse(mem.get('abhify.study.v1')).review_log, cardLog = lg.filter((e) => e.kind === 'card');
  ok('statistics', rt2.stats.today === lg.length && rt2.stats.retention_30 === Math.trunc(100 * lg.filter((e) => e.grade !== 'again').length / lg.length + 0.5) && rt2.stats.streak === 1 && rt2.forecast[0] === rt2.count, rt2.stats);
  ok('reminder on', (await h('PUT', '/learn/review/reminder', { on: true })).reminder === true && (await h('GET', '/learn/review/today')).reminder === true);
  ok('review log kept', cardLog.map((e) => e.grade).join() === 'good,again,easy' && lg.some((e) => e.kind === 'question'), lg);
  await h('PUT', '/learn/review/reminder', { on: false });
  // ---- 9.8 dev.3: practice interview on a course or one module (written questions for GenAI, lessons otherwise)
  const gen = await h('POST', '/learn/courses', { track: 'genai' });
  const cm = await h('POST', '/learn/mock', { course_id: gen.id, count: 6 });
  ok('course interview', cm.source === 'course' && cm.course_id === gen.id && cm.questions.map((x) => x.kind).join() === 'technical,technical,technical,behavioural,technical,technical'
    && cm.questions.filter((x) => x.kind === 'technical').every((x) => x.outline.length >= 3 && x.qid.startsWith('g-')), cm.questions.map((x) => x.qid));
  const mm = await h('POST', '/learn/mock', { course_id: gen.id, module_id: 'genai-rag', count: 4 });
  const mm2 = await h('POST', '/learn/mock', { course_id: gen.id, module_id: 'genai-rag', count: 4 });
  ok('module interview, new questions first', mm.module === 'RAG pipelines' && !mm2.questions.some((x) => x.qid && mm.questions.some((y) => y.qid === x.qid)));
  ok('module of another course refused', (await err(() => h('POST', '/learn/mock', { course_id: gen.id, module_id: 'aiml-math' })))?.status === 400);
  const aimlMock = await h('POST', '/learn/mock', { course_id: 'c-aiml', count: 3 });
  ok('no written set: lessons', aimlMock.questions.filter((x) => x.kind === 'technical').every((x) => x.qid.startsWith('lesson:') && x.outline.length === 0));
  const aiBefore98 = ai;
  ai = async (p2, o) => (p2.includes('fair interviewer') ? JSON.stringify({ scores: { relevance: 4, depth: 3, structure: 4 }, evidence: [], tips: ['More detail.'] }) : aiBefore98(p2, o));
  const ans = await h('POST', `/learn/mock/${mm.id}/answer`, { i: 0, answer: 'Embeddings map text to vectors.', seconds: 30 });
  ai = aiBefore98;
  ok('answer shows the outline', ans.feedback?.total === 11 && ans.outline.length >= 3 && ans.outline[0] === mm.questions[0].outline[0], ans);
  const hist = (await h('GET', `/learn/mock?course_id=${gen.id}`)).sessions;
  ok('history per course', hist.length === 3 && hist.every((x) => x.course_id === gen.id) && hist[0].module === 'RAG pipelines', hist.map((x) => x.module));
  // ---- 9.8 dev.5: the Learning progress page (read-only, from this browser's records)
  await h('POST', `/learn/mock/${mm.id}/finish`, {});
  const snap = mem.get('abhify.study.v1');
  const pg = await h('GET', '/learn/progress');
  const genRow = pg.courses.find((x) => x.id === gen.id);
  ok('progress: courses', genRow && genRow.total >= 50 && genRow.percent === Math.trunc(100 * genRow.done / genRow.total + 0.5), pg.courses);
  ok('progress: reviews and calendar', pg.reviews.per_day.length === 14 && pg.reviews.per_day[13].n === pg.reviews.stats.today && pg.calendar.length === 84
    && pg.calendar[83].day === todayIso && pg.active_days >= 1 && pg.calendar_text.startsWith('Active on '), pg.reviews.per_day[13]);
  ok('progress: interview scores per course', pg.interviews.some((x) => x.course === gen.id && x.scores.length === 1), pg.interviews);
  ok('progress: read-only', mem.get('abhify.study.v1') === snap);
  await h('DELETE', `/learn/courses/${gen.id}`);
  ok('cards need lesson', (await err(() => h('POST', '/learn/courses/c-aiml/cards', { lesson_id: 'aiml-ops-1' })))?.status === 400);
  await h('POST', '/learn/courses/c-aiml/capstone', {});
  await h('POST', '/learn/courses/c-aiml/capstone/step', { index: 1 });
  ok('tutor', (await h('POST', '/learn/courses/c-aiml/tutor', { lesson_id: lid, question: 'Why?' })).answer.length > 0);
  await h('PUT', '/learn/courses/c-aiml/prefs', { target: 'My own goal', level: 'Somewhere between', minutes: 30 });
  dash = await h('GET', '/learn/courses/c-aiml/dashboard');
  ok('prefs change keeps progress', dash.lessons_done === 1 && dash.assessment.answered === 4 && dash.capstone.done === 1 && dash.prefs.level_key === 'custom' && dash.overview === null, dash.prefs);

  const jd = 'Machine Learning Engineer\nRequirements:\n- 3+ years of Python and SQL\n- Strong knowledge of machine learning\nNice to have:\n- Docker, Kubernetes';
  const plan = await h('POST', '/learn/plan', { jd, resume_text: 'Python and SQL', minutes: 60 });
  ok('plan', plan.days.length === 14 && plan.gaps[0].skill === 'Machine Learning', plan.gaps);
  ok('plan item', (await h('POST', '/learn/plan/item', { day: 1, index: 0 })).done[0] === '1:0');
  const st = await h('POST', '/learn/stories', { title: 'Migration', competencies: ['leadership', 'fake'], situation: 'Old slow system here.', task: 'Move it.', action: 'I led it.', result: 'Faster.' });
  ok('story', JSON.stringify(st.competencies) === '["leadership"]');
  const fb = await h('POST', `/learn/stories/${st.id}/coach`, {});
  ok('coach', fb.scores.result === 2);
  await h('POST', '/learn/stories', { id: st.id, title: 'Migration 2' });
  ok('edit keeps coach', (await h('GET', '/learn/stories')).stories[0].coach?.scores?.action === 4);
  const state = await h('GET', '/learn/state');
  ok('state', state.courses.length === 1 && state.stories === 1 && state.today[0].done === true && state.readiness.level === 'Not ready', state.readiness);
  ok('unknown route', (await err(() => h('GET', '/learn/nope')))?.status === 404);
  // ---- audit: integrity, versions, safeguards
  const plan2 = await h('POST', '/learn/plan', { jd, resume_text: 'Python and SQL', minutes: 60 });
  ok('plan versions kept', (await h('GET', '/learn/state')).plan_history.length === 1 && plan2.created >= plan.created);
  const st2 = await h('POST', '/learn/stories', { title: 'Numbers', situation: 'The report took 3 hours to run every week.', task: 'Make it faster.', action: 'I added indexes.', result: 'Faster.' });
  const realAi = ai;
  ai = async (p2, o) => (p2.includes('STAR') ? JSON.stringify({ scores: { situation: 4, task: 4, action: 4, result: 3 }, improved: 'I cut it by 95% for 12 teams.' }) : realAi(p2, o));
  const fb2 = await h('POST', `/learn/stories/${st2.id}/coach`, {});
  ok('STAR guard drops invented numbers', fb2.improved === '' && fb2.tips.some((t) => t.includes('added numbers')), fb2);
  ai = realAi;
  const qq = { key: 'lap1', q: 'Lapse question?' };
  await h('POST', '/learn/mcq/answer', { skill: 'SQL', question: qq, correct: false });
  await h('POST', '/learn/mcq/answer', { skill: 'SQL', question: qq, correct: false });
  const rv = JSON.parse(mem.get('abhify.study.v1')).reviews.lap1;
  ok('repeated miss comes back the same day', rv.lapses === 2 && rv.due === JSON.parse(mem.get('abhify.study.v1')).activity.slice(-1)[0], rv);
  const exp = await h('GET', '/learn/export');
  ok('export', exp.format === 'abhify-study-export-1' && exp.data.courses['c-aiml']);
  ok('import refuses other files', (await err(() => h('POST', '/learn/import', { format: 'x' })))?.status === 400);
  await h('DELETE', '/learn/courses/c-aiml');
  ok('delete course removes its cards', Object.keys(JSON.parse(mem.get('abhify.study.v1')).cards).length === 0);
  // ---- dev.2: mock interview, tailoring, brain, quality
  const realAi2 = ai;
  ai = async (p2, o) => {
    if (p2.includes('realistic interview question')) return JSON.stringify({ questions: [{ skill: 'Machine Learning', question: 'How do you avoid overfitting?' }] });
    if (p2.includes('fair interviewer')) return JSON.stringify({ scores: { relevance: 4, depth: 3, structure: 4 }, evidence: ['use cross validation', 'I invented GPT'], tips: ['Add numbers.'] });
    if (p2.includes('Rewrite these resume bullet points')) return JSON.stringify({ bullets: [{ i: 0, text: 'Designed Python REST APIs for 10k users' }, { i: 1, text: 'Cut runtime 45% with Kubernetes' }] });
    if (p2.includes('17 multiplied by 23')) return '391';
    if (p2.includes('HTTP caching')) return '## In simple words\nx\n## Going deeper\ny\n## Common mistakes\nz';
    if (p2.includes('Python lists')) return JSON.stringify({ questions: [{ q: 'Q?', options: ['a', 'b', 'c', 'd'], answer: 0, explanation: 'e' }] });
    return realAi2(p2, o);
  };
  const ms1 = await h('POST', '/learn/mock', { count: 4 });
  ok('mock plan alternates', ms1.questions.map((x) => x.kind).join() === 'technical,behavioural,technical,behavioural', ms1.questions);
  const fbm = await h('POST', `/learn/mock/${ms1.id}/answer`, { i: 0, answer: 'I use cross validation and regularisation.', seconds: 60 });
  ok('mock feedback evidence only quotes the answer', JSON.stringify(fbm.feedback.evidence) === '["use cross validation"]', fbm);
  const fin = await h('POST', `/learn/mock/${ms1.id}/finish`, {});
  ok('mock summary', fin.summary.answered === 1 && fin.summary.percent === 73, fin.summary);
  ok('mock list', (await h('GET', '/learn/mock')).sessions[0].answered === 1);
  const tl = await h('POST', '/learn/resume/tailor', { jd: 'Backend Engineer\nRequirements:\n- Python, SQL, Kubernetes and AWS experience', resume_text: '- Built REST APIs in Python serving 10k users\n- Cut report runtime by 30% using SQL indexes' });
  ok('tailoring keeps facts, rejects additions', tl.bullets.some((x) => x.rewritten === 'Designed Python REST APIs for 10k users') && tl.bullets.some((x) => x.rejected && x.rejected.includes('45')), tl.bullets);
  const qc = await h('POST', '/learn/quality', {});
  ok('quality verdict', qc.verdict === 'good' && (await h('GET', '/learn/quality')).result.verdict === 'good', qc);
  ai = realAi2;
  const r = await h('POST', '/learn/import', exp);
  ok('import restores and keeps the previous data', r.courses === 1 && [...mem.keys()].some((k) => k.startsWith('abhify.study.v1.before-import-')));
  // 10.4.0-dev.2 (B1): deleting a course removes its missed questions (Due today) and interviews; an older version's leftovers are hidden
  await h('POST', '/learn/courses', { track: 'swe' }); await h('POST', '/learn/courses', { track: 'aiml' });
  const sd = JSON.parse(mem.get('abhify.study.v1'));
  const b1rv = (course) => ({ course, due: '2000-01-01', question: { q: 'Synthetic?' }, skill: 'SQL' });
  Object.assign(sd.reviews, { b1keep: b1rv('c-swe'), b1gone: b1rv('c-aiml'), b1old: b1rv('c-deleted-long-ago') });
  (sd.mocks ??= []).push({ id: 'b1mock', course_id: 'c-aiml', created: Date.now(), turns: [] });
  mem.set('abhify.study.v1', JSON.stringify(sd));
  const dueKeys = async () => (await h('GET', '/learn/review')).due.map((r) => r.key).filter((k) => k.startsWith('b1')).sort().join();
  ok('B1 old leftovers hidden', await dueKeys() === 'b1gone,b1keep', await dueKeys());
  await h('DELETE', '/learn/courses/c-aiml');
  const after = JSON.parse(mem.get('abhify.study.v1'));
  ok('B1 delete removes due questions', await dueKeys() === 'b1keep' && !after.reviews.b1gone && Boolean(after.reviews.b1keep), await dueKeys());
  ok('B1 delete removes interviews', !(after.mocks || []).some((m) => m.id === 'b1mock'));
  const rtd = await h('GET', '/learn/review/today');
  ok('B1 Due today has no deleted course', !rtd.due.some((r) => r.course === 'c-aiml' || r.key === 'b1old'), rtd.due.map((r) => r.key));
  // corrupt storage is kept, never overwritten
  mem.set('abhify.study.v1', '{"courses": {"c-x":');
  ok('corrupt storage starts empty', (await h('GET', '/learn/state')).courses.length === 0);
  ok('corrupt storage kept aside', [...mem.keys()].some((k) => k.startsWith('abhify.study.v1.corrupt-')));
  mem.set('abhify.study.v1', JSON.stringify({ schema: 99, courses: {} }));
  ok('newer schema refused, untouched', (await err(() => h('GET', '/learn/state')))?.message.includes('newer') && JSON.parse(mem.get('abhify.study.v1')).schema === 99);
  mem.delete('abhify.study.v1');
  const full = mod.createLocal({ storage: { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError'); } }, ai, loadJson });
  ok('quota full gives a clear message', /storage is full/.test((await err(() => full.handle('POST', '/learn/courses', { track: 'swe' })))?.message || ''));
  const raw = ['**In simple words**', '---', 'x '.repeat(250), '**Going deeper**', 'y', '1. Common mistakes', 'z', 'Interview questions', '===', 'q'].join('\n');
  ok('lesson check', mod.lessonOk(mod.normalizeLesson(raw)) && !mod.lessonOk(`Sure! ${'x '.repeat(300)}`));
  console.log(JSON.stringify({ passed, failed }));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.log(JSON.stringify({ passed, failed: [{ name: 'crash', extra: String(e && e.stack) }] })); process.exit(1); });
