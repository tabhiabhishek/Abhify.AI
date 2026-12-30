/* =====================================================================
   study-ui.js: the Study tab (7.2): Today, Courses (personal learning journey per course), Interview plan,
   STAR stories and Discover. A classic script loaded after app.js; it uses app.js helpers ($, esc, md, api, toast…).

   Where things run:
   - Windows desktop (connected to this computer's Abhify.AI): the /learn/* routes; data in <data>/data/study.json;
     the AI is the chat's chosen model (local by default).
   - Web app, on-device mode or a paired phone: study-local.js answers the same routes in this browser; the AI is the
     on-device model (downloaded only after the user confirms). Nothing is sent anywhere.
   Every number shown comes from recorded progress; nothing is estimated or invented.
   ===================================================================== */
(() => {
  'use strict';
  const S = { view: 'today', cid: null, tab: 'roadmap', dash: null, detail: null, lesson: null, tracks: null, prefsOpts: null,
    practice: null, timer: null, pending: 0, cards: null, revision: null };
  let localMod = null, local = null, lcMod = null;
  const learningCore = async () => (lcMod ??= await import('./learning-core.js'));   // 9.8 shared review rules

  const remote = () => PLATFORM !== 'web' && state.engine !== 'device' && state.apiBase !== null && !state.remote;
  const model = () => (remote() && state.chatModel ? { model: state.chatModel } : {});

  async function studyAI(prompt, { json = false, maxTokens = 900 } = {}) {
    const d = state.device;
    if (!d.support) await checkDevice();
    if (!d.support?.ok) throw new Error(d.support?.reason || "This device can't run the AI itself.");
    if (!d.ready && !(await setupDevice())) throw new Error(d.error || 'The on-device AI isn\'t set up yet. Set it up (a one-time download) and try again.');
    const od = await onDevice();
    return od.chat([{ role: 'system', content: 'You are a patient, accurate tutor helping someone prepare for job interviews.' },
      { role: 'user', content: prompt }], { json, maxTokens });
  }

  /** /learn/* on this computer, or the same routes answered in this browser. */
  async function sApi(path, { method = 'GET', body } = {}) {
    if (method !== 'GET') S.changedAt = Date.now();                // 10.2 (P3): a change makes the next return refresh
    if (remote()) return api(path, { method, body, timeout: method === 'GET' ? 30000 : 600000 });   // local models can be slow
    localMod ??= await import('./study-local.js');
    local ??= localMod.createLocal({ storage: window.localStorage, ai: studyAI,
      memories: async () => { try { return await (await onDevice()).local.memories(); } catch { return []; } },   // only read when a course opts in
      allows: async (cell) => { try { return (await consentMod()).allows(cell); } catch { return false; } },     // 7.3 M1 (deny on error)
      loadJson: async (f) => { const r = await fetch(`./${f}`); if (!r.ok) throw new Error(`Couldn't load ${f}`); return r.json(); } });
    try { return await local.handle(method, path, body || {}); } catch (e) { throw new Error(e.message || String(e)); }
  }

  /* ---------- small helpers ---------- */
  const pct = (n) => `${Math.max(0, Math.min(100, Math.round(n || 0)))}%`;
  const bar = (value, label) => `<div class="s-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(value || 0)}" aria-label="${esc(label)}"><span style="width:${pct(value)}"></span></div>`;
  const dur = (sec) => { const m = Math.round((sec || 0) / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; };
  const tile = (label, value, sub = '') => `<div class="s-tile"><span class="s-tile-v">${esc(value)}</span><span class="s-tile-l">${esc(label)}</span>${sub ? `<span class="s-tile-s">${esc(sub)}</span>` : ''}</div>`;
  const busyHtml = (text) => `<div class="s-busy" role="status"><span class="typing"><span></span><span></span><span></span></span> ${esc(text)}</div>`;
  const errHtml = (title, e, retry) => `${(e && e.message === 'offline') ? failState(e, title.replace(/^Couldn't (load|read|open) /i, ''), true) : stateHtml('error', title, e.message || String(e), true)}${retry ? `<button type="button" class="btn btn-sm" data-s="${retry}">Try again</button>` : ''}`;
  const ring = (v, label) => `<div class="s-ring" style="--v:${Math.max(0, Math.min(100, v || 0))}" role="img" aria-label="${esc(label)}: ${Math.round(v || 0)}%"><b>${Math.round(v || 0)}%</b></div>`;
  const iso = () => { const d = new Date(), p = (n) => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
  async function tracks() { return (S.tracks ??= await sApi('/learn/tracks')); }
  /* 10.1.0-dev.3 (owner): a course taken from a catalogue screenshot keeps the catalogue's title exactly as shown (a cut-off
     title is never completed); its lesson outline was written by Abhify, and says so wherever the course appears. */
  const OUTLINE_NOTE = "Outline written by Abhify AI — not the original course's material.";
  const sourceHtml = (tr) => (tr?.outline_by === 'abhify' ? `<span class="muted small s-outline-note">${esc(OUTLINE_NOTE)}</span>` : '')
    + (tr?.catalogue ? `<span class="muted small s-cat-note">Title as listed in the course catalogue${tr.catalogue.cut_off ? ' (cut off there)' : ''} · ${tr.catalogue.lessons} lessons listed</span>` : '');

  /* ---------- 10.2 (P3): returning to Study ----------
     A view keeps what it shows. put() writes a view's markup only when it changed, and remembers what it wrote; a quiet
     refresh (on returning to Study) never shows a loading placeholder or an error over valid content, and leaves alone a
     view that something else has changed since (a revision, a practice, a test, an editor, a mock interview) or whose
     form the user has typed into. */
  function put(el, html, quiet = false) {
    if (!el) return false;
    const view = el.closest('.study-view'), viewRest = view && view !== el && view._dom === view.innerHTML;
    if (quiet && el._dom !== undefined && el.innerHTML !== el._dom) return false;
    if (el._html === html && el._dom === el.innerHTML) return false;
    el.innerHTML = html; el._html = html; el._dom = el.innerHTML;
    if (viewRest) view._dom = view.innerHTML;                         // a part of a view at rest leaves the view at rest
    return true;
  }
  const userEdited = (el) => [...el.querySelectorAll('input, textarea, select')].some((x) => (x.type === 'checkbox' || x.type === 'radio'
    ? x.checked !== x.defaultChecked : x.tagName === 'SELECT' ? [...x.options].some((o) => o.selected !== o.defaultSelected) : x.value !== x.defaultValue));
  const QUIET = { today: (q) => renderToday(q), courses: (q) => renderCourses(q), custom: (q) => renderCustom(q), mcqs: (q) => renderMcqs(q),
    progress: (q) => renderProgress(q), plan: (q) => renderPlan(false, q), stories: (q) => renderStories(null, q), mock: (q) => renderMock(null, q) };
  const STUDY_TTL = 60000, STUDY_MIN_GAP = 3000;
  const QR = {};                                                      // per view: { running, at }
  function returnTo(view) {
    const el = $(`#sv-${view}`);
    if (!QUIET[view] || !el || el._dom === undefined) { go(view, true); return; }   // never drawn: draw it (the course and lesson views keep theirs)
    show(view, true);
    if (el.innerHTML !== el._dom || userEdited(el)) return;           // the user is inside it: keep it exactly
    const q = QR[view] ||= { running: false, at: 0 };
    const changed = Math.max(S.changedAt || 0, typeof dataChangedAt === 'number' ? dataChangedAt : 0);
    if (q.running || Date.now() - q.at < STUDY_MIN_GAP || (q.at > changed && Date.now() - q.at < STUDY_TTL)) return;
    q.running = true;
    const t0 = performance.now();
    Promise.resolve(QUIET[view](true)).catch(() => {}).finally(() => { q.running = false; q.at = Date.now(); window.perfMark?.('study', performance.now() - t0); });
  }

  /* ---------- navigation ---------- */
  function show(view, keepScroll = false) {
    if (view !== 'mock') stopMockTimer();
    if (view !== 'lesson' && !(view === 'course' && S.tab === 'practice')) stopTimer();
    if (view !== S.view) { stopPractice(); S.test = null; }           // a practice or test belongs to the view it was started in
    S.view = view;
    document.querySelectorAll('#tab-study .study-view').forEach((v) => v.classList.toggle('hidden', v.id !== `sv-${view}`));
    const nav = { course: 'courses', lesson: 'courses', report: 'courses' }[view] || view;
    document.querySelectorAll('#tab-study [data-sv]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.sv === nav)));
    const where = $('#studyWhere');
    if (where) where.textContent = remote() ? 'Saved on this computer · the AI is a local model on this computer; nothing is sent online.'
      : 'Saved in this browser on this device · the AI runs on this device; nothing is sent anywhere.';
    const c = $('#content'); if (c && !keepScroll) c.scrollTop = 0;
  }
  function go(view, keepScroll = false) {
    show(view, keepScroll);
    if (QUIET[view]) { const q = QR[view] ||= { running: false, at: 0 }; q.at = Date.now(); }   // drawn now: a return within 3 s doesn't fetch again
    if (view === 'today') renderToday();
    if (view === 'courses') renderCourses();
    if (view === 'custom') renderCustom();
    if (view === 'mcqs') renderMcqs();
    if (view === 'progress') renderProgress();
    if (view === 'plan') renderPlan();
    if (view === 'stories') renderStories();
    if (view === 'mock') renderMock();
    if (view === 'resume') renderResume();
    if (view === 'discover') { setTimeout(() => $('#discoverQ')?.focus({ preventScroll: true }), 50); if (remote()) renderSkills(); }
  }
  window.studyShow = () => returnTo(S.view || 'today');

  /** 9.8 dev.4: a job-check gap opens Study. learn: the module in its course (the course is added first when you haven't
   *  started it); practise: a practice interview on that module; plan: the interview-plan form with the job description. */
  window.studyFromJob = async ({ action, track, module, courseId, jd }) => {
    if (action === 'plan') { show('plan'); await renderPlan(true); if ($('#s-jd')) $('#s-jd').value = jd || ''; $('#s-jd')?.focus(); return; }
    let cid = courseId;
    if (!cid) { const c = await sApi('/learn/courses', { method: 'POST', body: { track } }); cid = c.id; toast('Course added to My courses.'); }
    if (action === 'practise') {
      MOCK.s = await sApi('/learn/mock', { method: 'POST', body: { course_id: cid, module_id: module, count: 4 } });
      MOCK.i = 0; show('mock'); mockQuestion(); return;
    }
    S.focusModule = module;
    await openCourse(cid, 'roadmap');
  };

  /* ---------- Today: readiness, streak, revision, today's plan ---------- */
  async function renderToday(quiet = false) {
    const el = $('#sv-today');
    if (!quiet) el.innerHTML = skeleton(3);
    let st, rv;
    try { [st, rv] = await Promise.all([sApi('/learn/state'), sApi('/learn/review/today')]); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't open Study", e, 'today'); return; }
    if (quiet && (S.view !== 'today' || el.innerHTML !== el._dom)) return;   // the user moved on while it loaded
    const cardsDue = rv.cards.length, qDue = rv.due.length;
    const r = st.readiness;
    const started = st.courses.length || st.plan || st.stories;
    put(el, `
      <div class="card s-hero">
        ${ring(r.overall, 'Interview readiness')}
        <div class="s-hero-text">
          <h3>${st.plan ? 'Interview readiness' : 'Your readiness'}: ${esc(r.level)}</h3>
          <p class="muted small">${st.plan ? `For: ${esc(st.plan.jd_title || 'your job description')}` : 'From your course practice. Make an interview plan to score it against a job.'}
            ${r.skills.length ? '' : ' Answer some practice questions to see your scores.'}</p>
          <div class="row-tight"><span class="s-pill">🔥 ${st.streak} day${st.streak === 1 ? '' : 's'} streak</span>
            <span class="s-pill">${cardsDue} flashcard${cardsDue === 1 ? '' : 's'} due</span><span class="s-pill">${qDue} missed question${qDue === 1 ? '' : 's'} to review</span>
            ${rv.waiting ? `<span class="s-pill" title="At most ${rv.cap} reviews a day, so a break doesn't flood you">${rv.waiting} more wait for the next days</span>` : ''}</div>
        </div>
      </div>
      <div class="row-tight s-actions">
        <button type="button" class="btn btn-primary btn-sm" data-s="rev-daily" ${cardsDue + qDue ? '' : 'disabled'}>Due today${cardsDue + qDue ? ` (${cardsDue + qDue})` : ''}</button>
        <button type="button" class="btn btn-sm" data-s="rev-weekly">Weekly revision</button>
      </div>
      ${st.today.length ? `<div class="card"><div class="card-head"><span class="card-title">Today's plan</span><button type="button" class="chip" data-s="plan">Open plan</button></div>
        <ul class="s-items">${st.today.map((it) => planItemHtml(it, it.key)).join('')}</ul></div>` : ''}
      ${r.weak.length ? `<div class="card"><span class="card-title">Weak areas</span><p class="small">${r.weak.map((w) => `<button type="button" class="chip" data-s="study-skill" data-skill="${esc(w)}">${esc(w)}</button>`).join(' ')}</p></div>` : ''}
      ${st.courses.length ? `<div class="card"><span class="card-title">Continue learning</span>${st.courses.map((c) => `
        <button type="button" class="s-row" data-s="open-course" data-cid="${esc(c.id)}"><span>${esc(c.title)}</span><span class="muted small">${c.done}/${c.total} lessons</span>${bar(c.total ? 100 * c.done / c.total : 0, `${c.title} progress`)}</button>`).join('')}</div>` : ''}
      ${reviewStatsHtml(rv)}
      <div class="card" id="s-quality"></div>
      <div class="card s-data"><span class="card-title">Your study data</span>
        <p class="muted small">${remote() ? 'Saved on this computer and included in Abhify backups.' : 'Saved only in this browser. Export a copy now and then: clearing browser data removes it.'} Nothing is synced between devices.</p>
        <div class="row-tight"><button type="button" class="btn btn-sm" data-s="export">Export</button><button type="button" class="btn btn-sm" data-s="import">Import…</button>
        <input type="file" id="s-import-file" accept="application/json,.json" hidden></div><p class="muted small" id="s-copies" aria-live="polite"></p></div>
      ${started ? '' : `<div class="card s-empty"><h3>Start preparing</h3><p class="muted">Pick a course to learn step by step, or paste a job description to get a day-by-day interview plan.</p>
        <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-s="courses">Choose a course</button><button type="button" class="btn btn-sm" data-s="plan">Make an interview plan</button></div></div>`}`, quiet);
    fillCopies();
    await renderQuality(quiet);
  }

  /* 10.5.0 (S3, owner decision P2): the safety copies kept by imports; older ones are removed only when the user asks. */
  async function fillCopies() {
    const el = $('#s-copies'); if (!el) return;
    let c; try { c = await sApi('/learn/copies'); } catch { el.textContent = ''; return; }
    if (!c.count) { el.textContent = ''; return; }
    const size = c.bytes >= 1048576 ? `${(c.bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(c.bytes / 1024))} KB`;
    el.innerHTML = `${c.count} earlier ${c.count === 1 ? 'copy' : 'copies'} kept by imports (${size}).`
      + (c.older ? ` <button type="button" class="link-btn" data-s="copies-remove" data-n="${c.older}">Remove older copies</button> <span>(keeps the newest ${c.keep})</span>` : '');
  }

  /* ---------- 9.8 review statistics, the next 7 days and the reminder (off by default) ---------- */
  function reviewStatsHtml(rv) {
    const s = rv.stats, next = rv.forecast.slice(0, 7), top = Math.max(1, ...next);
    const days = ['Today', 'Tomorrow', ...[2, 3, 4, 5, 6].map((k) => { const d = new Date(); d.setDate(d.getDate() + k); return d.toLocaleDateString(undefined, { weekday: 'short' }); })];
    const summary = next.map((n, k) => `${days[k]} ${n}`).join(', ');
    return `<div class="card s-review"><span class="card-title">Reviews</span>
      <div class="s-tiles">${tile('Reviewed today', s.today)}${tile('Last 7 days', s.last_7)}${tile('Remembered', s.retention_30 == null ? '–' : `${s.retention_30}%`, 'last 30 days')}${tile('Review streak', `${s.streak} day${s.streak === 1 ? '' : 's'}`)}</div>
      <p class="muted small">Coming up in the next 7 days</p>
      <div class="s-forecast" role="img" aria-label="Reviews due in the next 7 days: ${esc(summary)}">${next.map((n, k) => `
        <div class="s-fc"><span class="s-fc-bar" style="height:${Math.round(4 + 56 * n / top)}px"></span><b>${n}</b><span>${esc(days[k])}</span></div>`).join('')}</div>
      <label class="s-switch"><input type="checkbox" data-s="rev-reminder" ${rv.reminder ? 'checked' : ''}>
        <span>Remind me once a day when reviews are due <span class="muted small">(${remote() ? 'a notice while Abhify is open on this computer' : 'a notice inside this app while it is open'})</span></span></label></div>`;
  }

  /* ---------- model quality check (dev.2): 3 fixed probes, cached per model, never blocks ---------- */
  const modelLabel = () => (remote() ? (state.chatModel || state.models?.def || '') : (state.device?.support?.modelId || 'on-device'));
  async function renderQuality(quiet = false) {
    const el = $('#s-quality'); if (!el) return;
    let r = null;
    try { r = (await sApi(`/learn/quality${remote() ? '' : `?model=${encodeURIComponent(modelLabel())}`}`)).result; } catch { /* shown as unchecked */ }
    const tone = { good: 's-ok', weak: 's-warn', poor: 's-bad' }[r?.verdict] || '';
    put(el, `<span class="card-title">AI model for Study</span>
      ${r ? `<p class="small ${tone}"><b>${esc(r.model)}: ${esc({ good: 'good', weak: 'weak', poor: 'poor' }[r.verdict])}</b> · ${esc(r.advice)}</p>
        <p class="muted small">Checked ${esc(new Date(r.at).toLocaleString())}: JSON questions ${r.probes.json_mcq ? '✓' : '✗'} · lesson sections ${r.probes.lesson_sections ? '✓' : '✗'} · a simple fact ${r.probes.fact ? '✓' : '✗'}</p>`
        : '<p class="muted small">Not checked yet. A quick check (3 short prompts) shows whether this model handles lessons and questions well.</p>'}
      <button type="button" class="btn btn-sm" data-s="quality">${r ? 'Check again' : 'Check model quality'}</button>`, quiet);
  }

  /* ---------- revision: flashcards + missed questions (spaced repetition) ---------- */
  async function openRevision(kind, cid = null) {
    const el = cid ? $('#s-course-body') : $('#sv-today');
    el.innerHTML = skeleton(2);
    let cards, due = [];
    try {
      await learningCore();
      if (kind === 'daily' && !cid) ({ cards, due } = await sApi('/learn/review/today'));        // 9.8: one capped Due today queue
      else cards = (await sApi(`/learn/cards?${new URLSearchParams({ ...(cid ? { course_id: cid } : {}), ...(kind === 'weekly' ? { weekly: 'true' } : {}) })}`)).cards;
    } catch (e) { el.innerHTML = errHtml("Couldn't load revision", e); return; }
    S.revision = { kind, cid, cards, due, i: 0, right: 0, el };
    renderRevisionStep();
  }
  function renderRevisionStep() {
    const R = S.revision, el = R.el;
    const items = [...R.cards.map((c) => ({ t: 'card', c })), ...R.due.map((q) => ({ t: 'q', q }))];
    const back = R.cid ? '' : '<button type="button" class="chip" data-s="today">← Today</button>';
    if (!items.length) {
      el.innerHTML = `${back}${stateHtml('empty', R.kind === 'weekly' ? 'Nothing to revise from this week' : 'Nothing due today',
        R.kind === 'weekly' ? 'Open lessons and make flashcards; they show up here for a week.' : 'Missed questions and flashcards come back here on the right day.')}`;
      return;
    }
    if (R.i >= items.length) {
      el.innerHTML = `${back}<div class="card s-empty"><h3>Revision done 🎉</h3><p>${R.right} of ${items.length} remembered. Cards you marked Again come back later today; missed questions come back on their next day.</p></div>`;
      return;
    }
    const it = items[R.i];
    const head = `${back}<p class="muted small">${R.kind === 'weekly' ? 'Weekly revision' : 'Due today'} · ${R.i + 1} of ${items.length}</p>`;
    if (it.t === 'card') {
      el.innerHTML = `${head}<div class="s-flash" tabindex="0" role="button" aria-label="Flashcard: show the answer" data-s="flip">
          <div class="s-flash-front"><span class="muted small">${esc(it.c.title || '')}</span><p>${esc(it.c.front)}</p><span class="muted small">Tap to show the answer</span></div>
          <div class="s-flash-back hidden"><p>${esc(it.c.back)}</p></div></div>
        <div class="s-grades hidden" id="s-grade" role="group" aria-label="How well did you remember it?">${gradeButtons(it.c)}</div>`;
    } else {
      const q = it.q.question || {};
      el.innerHTML = `${head}<div class="card"><p class="muted small">You missed this · ${esc(it.q.skill || '')}</p>
        <p class="q-text">${esc(q.q || '')}</p><div class="options">${(q.options || []).map((o, i) => `<button type="button" class="option" data-s="rev-pick" data-i="${i}"><span class="letter">${'ABCD'[i]}</span>${esc(o)}</button>`).join('')}</div>
        <div id="s-rev-why"></div></div>`;
    }
  }

  /** 9.8 the four buttons, each with when the card comes back (the shared rule, so the hint is exact). */
  const GRADE_LABEL = { again: 'Again', hard: 'Hard', good: 'Good', easy: 'Easy' };
  function whenText(due) {
    const t = iso();
    if (due <= t) return 'today';
    const n = Math.round((Date.parse(due) - Date.parse(t)) / 86400000);
    return n === 1 ? 'tomorrow' : n < 60 ? `${n} days` : `${Math.round(n / 30)} months`;
  }
  function gradeButtons(card) {
    const lc = lcMod, st = lc.srsState(card);
    return lc.GRADES.map((g) => `<button type="button" class="btn btn-sm s-grade-${g}${g === 'good' ? ' btn-primary' : ''}" data-s="grade" data-grade="${g}">
      <b>${GRADE_LABEL[g]}</b><span class="small">${esc(whenText(lc.srsNext(st, g, iso()).due))}</span></button>`).join('');
  }

  /* ---------- 9.8 dev.5: Learning progress, one page across courses (charts drawn as SVG; each has a text summary) ---------- */
  function svgBars(series, key, label, text, fmt = (v) => v) {
    const W = 280, H = 90, n = series.length, top = Math.max(1, ...series.map((x) => x.n)), bw = W / n;
    return `<figure class="s-chart"><svg viewBox="0 0 ${W} ${H + 16}" role="img" aria-label="${esc(text)}">
      ${series.map((x, i) => { const h = Math.round((H - 4) * x.n / top); return `<rect x="${(i * bw + bw * 0.15).toFixed(1)}" y="${H - h}" width="${(bw * 0.7).toFixed(1)}" height="${h}" rx="2"><title>${esc(fmt(x[key]))}: ${x.n}</title></rect>`; }).join('')}
      <text x="0" y="${H + 13}">${esc(fmt(series[0][key]))}</text><text x="${W}" y="${H + 13}" text-anchor="end">${esc(fmt(series[n - 1][key]))}</text></svg>
      <figcaption class="muted small">${esc(label)}</figcaption></figure>`;
  }
  function svgLine(scores, text) {
    const W = 280, H = 80, n = scores.length;
    const pt = (v, i) => `${n === 1 ? W / 2 : (i * (W - 12) / (n - 1) + 6).toFixed(1)},${(H - 4 - (H - 8) * v / 100).toFixed(1)}`;
    return `<svg class="s-line" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(text)}">
      <line x1="0" y1="${H / 2}" x2="${W}" y2="${H / 2}" class="s-line-mid"/>
      <polyline points="${scores.map(pt).join(' ')}"/>${scores.map((v, i) => { const [x, y] = pt(v, i).split(','); return `<circle cx="${x}" cy="${y}" r="3"><title>${v}%</title></circle>`; }).join('')}</svg>`;
  }
  function heatHtml(cal, text) {
    return `<div class="s-heat" role="img" aria-label="${esc(text)}">${cal.map((d) => `<span class="s-heat-${d.level}" title="${esc(d.day)}: ${d.n}"></span>`).join('')}</div>
      <p class="muted small s-heat-key" aria-hidden="true">Less <span class="s-heat-0"></span><span class="s-heat-1"></span><span class="s-heat-2"></span><span class="s-heat-3"></span><span class="s-heat-4"></span> More</p>`;
  }
  const TREND = { up: 'going up', down: 'going down', flat: 'steady' };
  async function renderProgress(quiet = false) {
    const el = $('#sv-progress');
    if (!quiet) el.innerHTML = skeleton(4, 'stats');
    let p;
    try { p = await sApi('/learn/progress'); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't load your progress", e, 'progress'); return; }
    if (p.skills == null && !remote()) { try { const s = await (await import('./career-ui.js'))._local.skills(); p.skills = { overall: s.overall, counts: s.counts, focus: s.focus, rated: s.skills.length }; } catch { /* no skills yet */ } }
    const r = p.reviews, st = r.stats, short = (iso2) => iso2.slice(5);
    const empty = !p.courses.length && !st.last_30 && !p.lessons.total && !p.interviews.length;
    if (quiet && (S.view !== 'progress' || el.innerHTML !== el._dom)) return;
    put(el, `${empty ? stateHtml('empty', 'Nothing to show yet', 'Start a course, review flashcards or try a practice interview. Your progress appears here, from your own records only.') : ''}
      <div class="card"><span class="card-title">Last 12 weeks</span>${heatHtml(p.calendar, p.calendar_text)}<p class="small">${esc(p.calendar_text)}</p></div>
      <div class="card"><span class="card-title">Courses</span>${p.courses.length ? p.courses.map((c) => `
        <button type="button" class="s-row" data-s="open-course" data-cid="${esc(c.id)}"><span>${esc(c.title)}</span><span class="muted small">${c.done}/${c.total} lessons · ${c.percent}%</span>${bar(c.percent, `${c.title} progress`)}</button>`).join('')
        : '<p class="muted small">No courses yet.</p>'}
        ${svgBars(p.lessons.per_week, 'start', 'Lessons finished per week (last 8 weeks)', p.lessons.per_week_text, short)}</div>
      <div class="card"><span class="card-title">Reviews</span>
        <div class="s-tiles">${tile('Due today', r.due, r.waiting ? `${r.waiting} more wait` : '')}${tile('Remembered', st.retention_30 == null ? '–' : `${st.retention_30}%`, 'last 30 days')}${tile('Last 30 days', st.last_30)}${tile('Review streak', `${st.streak} day${st.streak === 1 ? '' : 's'}`)}</div>
        ${svgBars(r.per_day, 'day', 'Reviews per day (last 14 days)', r.per_day_text, short)}
        ${svgBars(r.forecast.map((n, i) => ({ n, day: i === 0 ? 'today' : `+${i}` })), 'day', 'Reviews coming up (next 30 days)', `Reviews coming up in the next 30 days: ${r.forecast.reduce((a, b) => a + b, 0)} in all, ${r.forecast[0]} today.`)}</div>
      <div class="card"><span class="card-title">Practice interviews</span>${p.interviews.length ? p.interviews.map((iv) => `
        <div class="s-iv"><b>${esc(iv.title)}</b> <span class="muted small">${iv.scores.length} scored · last ${iv.scores[iv.scores.length - 1]}%${iv.trend ? ` · ${TREND[iv.trend]}` : ''}</span>
          ${svgLine(iv.scores, `${iv.title} interview scores, oldest first: ${iv.scores.map((v) => `${v}%`).join(', ')}${iv.trend ? `, ${TREND[iv.trend]}` : ''}.`)}</div>`).join('')
        : '<p class="muted small">No scored practice interviews yet. Open a course and choose Interview.</p>'}</div>
      ${p.skills ? `<div class="card"><span class="card-title">Skills</span><p class="small">Overall <b>${p.skills.overall ?? '–'}</b>${p.skills.counts ? ` · ${p.skills.counts.strong} strong · ${p.skills.counts.developing} developing · ${p.skills.counts.needs_work} need work` : ''}</p>
        ${p.skills.focus?.length ? `<p class="small">Focus next: ${p.skills.focus.map(esc).join(', ')}</p>` : ''}<button type="button" class="btn btn-sm" data-s="job-check">What do I still need for a job?</button></div>` : ''}
      <p class="muted small">Everything here is counted from your own records ${remote() ? 'on this computer' : 'in this browser'}; nothing is estimated or sent.</p>`, quiet);
  }

  /* ---------- Courses: my courses, ready-made tracks, a custom topic ---------- */
  async function renderCourses(quiet = false) {
    const el = $('#sv-courses');
    if (!quiet) el.innerHTML = skeleton(3);
    let st, t;
    try { [st, t] = await Promise.all([sApi('/learn/state'), tracks()]); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't load courses", e, 'courses'); return; }
    if (quiet && (S.view !== 'courses' || el.innerHTML !== el._dom || userEdited(el))) return;
    const mine = new Set(st.courses.map((c) => c.track).filter(Boolean));
    /* 10.1.0-dev.3 (owner): a hidden track (a retired bundle) is never offered; grouped tracks are listed under their heading. */
    const card = (x) => `
        <button type="button" class="card card--interactive s-course" data-s="add-track" data-track="${esc(x.id)}">
          <b>${esc(x.icon ? `${x.icon} ${x.title}` : x.title)}</b><span class="muted small">${esc(x.summary || '')}</span>
          <span class="muted small">${x.modules.length > 1 ? `${x.modules.length} modules · ` : ''}${x.modules.reduce((n, m) => n + m.lessons.length, 0)} lessons</span>${sourceHtml(x)}</button>`;
    const byId = Object.fromEntries(t.tracks.map((x) => [x.id, x]));
    const offer = t.tracks.filter((x) => !x.hidden && !mine.has(x.id));
    const groups = [...new Set(offer.map((x) => x.group).filter(Boolean))];
    put(el, `
      ${st.courses.length ? `<h3 class="set-h">My courses</h3><div class="s-grid">${st.courses.map((c) => `
        <button type="button" class="card card--interactive s-course" data-s="open-course" data-cid="${esc(c.id)}">
          <b>${esc(c.title)}</b><span class="muted small">${c.done} of ${c.total} lessons</span>${bar(c.total ? 100 * c.done / c.total : 0, `${c.title} progress`)}${c.track ? sourceHtml(byId[c.track]) : ''}</button>`).join('')}</div>` : ''}
      <h3 class="set-h">${st.courses.length ? 'Add a course' : 'Choose a course'}</h3>
      <div class="s-grid">${offer.filter((x) => !x.group).map(card).join('')}</div>
      ${groups.map((g) => `<h3 class="set-h s-group">${esc(g)}</h3><div class="s-grid">${offer.filter((x) => x.group === g).map(card).join('')}</div>`).join('')}
      <form class="card s-custom" id="s-custom-form"><label class="field"><span>Or any topic</span>
        <input class="input" id="s-custom-topic" maxlength="120" placeholder="e.g. Kafka, System design for fintech, Rust" required></label>
        <p class="muted small">The AI writes a course outline for this topic; check it covers what you need.</p>
        <button class="btn btn-primary btn-sm" type="submit">Create course</button></form>
      <p class="muted small">To write your own modules and lessons, or edit a course you made, open the <button type="button" class="link-btn" data-sv="custom">Custom</button> tab.</p>`, quiet);
  }

  /* ---------- one course: preferences, overview, dashboard, roadmap, practice, flashcards, capstone, progress ---------- */
  async function openCourse(cid, tab = null) {
    S.cid = cid; if (tab) S.tab = tab;
    show('course');
    const el = $('#sv-course');
    el.innerHTML = skeleton(5, 'list');
    try { [S.dash, S.detail] = await Promise.all([sApi(`/learn/courses/${encodeURIComponent(cid)}/dashboard`), sApi(`/learn/courses/${encodeURIComponent(cid)}`), tracks()]); } catch (e) { el.innerHTML = errHtml("Couldn't open the course", e); return; }
    if (!S.dash.prefs.chosen) { renderPrefs(); return; }
    renderCourse();
  }

  async function renderPrefs() {
    const el = $('#sv-course'), d = S.dash, p = d.prefs;
    S.prefsOpts ??= await sApi('/learn/prefs/options');
    const o = S.prefsOpts, customTarget = p.chosen && !o.targets.includes(p.target), customLevel = p.level_key === 'custom';
    el.innerHTML = `<button type="button" class="chip" data-s="courses">← Courses</button>
      <div class="card"><h3>${esc(d.title)}: your learning journey</h3>
      <p class="muted small">Tell Abhify what you're aiming for. Lessons, practice level and the plan follow your choice. You can change it any time; your progress is kept.</p>
      <fieldset class="s-pref"><legend>Your goal</legend><div class="s-pref-grid">
        ${o.targets.map((t) => `<label class="s-pref-card"><input type="radio" name="s-target" value="${esc(t)}" ${p.chosen && p.target === t ? 'checked' : ''}><span>${esc(t)}</span></label>`).join('')}
        <label class="s-pref-card"><input type="radio" name="s-target" value="__custom" ${customTarget ? 'checked' : ''}><span>Custom goal</span></label></div>
        <input class="input" id="s-target-custom" maxlength="80" placeholder="e.g. Robotics perception engineer" value="${customTarget ? esc(p.target) : ''}"></fieldset>
      <fieldset class="s-pref"><legend>Your level</legend><div class="s-pref-grid">
        ${Object.entries(o.levels).map(([k, v]) => `<label class="s-pref-card"><input type="radio" name="s-level" value="${esc(k)}" ${p.chosen && p.level_key === k ? 'checked' : ''}><span>${esc(v)}</span></label>`).join('')}
        <label class="s-pref-card"><input type="radio" name="s-level" value="__custom" ${customLevel ? 'checked' : ''}><span>Custom level</span></label></div>
        <input class="input" id="s-level-custom" maxlength="80" placeholder="e.g. Strong in Python, new to cloud" value="${customLevel ? esc(p.level) : ''}"></fieldset>
      <label class="field"><span>Time per day</span><select class="select" id="s-minutes">${[30, 45, 60, 90, 120].map((m) => `<option value="${m}" ${p.minutes === m ? 'selected' : ''}>${m} minutes</option>`).join('')}</select></label>
      <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-s="save-prefs">${p.chosen ? 'Update my plan' : 'Build my learning plan'}</button>
        ${p.chosen ? '<button type="button" class="btn btn-sm" data-s="cancel-prefs">Cancel</button>' : ''}</div></div>`;
  }

  async function savePrefs() {
    const pick = (n) => document.querySelector(`input[name="${n}"]:checked`)?.value;
    let target = pick('s-target'), level = pick('s-level');
    if (target === '__custom') target = $('#s-target-custom').value.trim();
    if (level === '__custom') level = $('#s-level-custom').value.trim();
    if (!target || !level) { toast('Choose a goal and a level (or type your own).'); return; }
    const cid = S.cid;
    try { await sApi(`/learn/courses/${encodeURIComponent(cid)}/prefs`, { method: 'PUT', body: { target, level, minutes: +$('#s-minutes').value } }); } catch (e) { toast(e.message, 6000); return; }
    $('#sv-course').innerHTML = busyHtml('Building your learning plan from this course\'s syllabus…');
    try { await sApi(`/learn/courses/${encodeURIComponent(cid)}/overview`, { method: 'POST', body: model() }); } catch (e) { toast(`Your choices are saved. The overview couldn't be written now (${e.message}); try "Build overview" later.`, 8000); }
    openCourse(cid, 'roadmap');
  }

  function renderCourse() {
    const d = S.dash, el = $('#sv-course'), p = d.prefs, ov = d.overview;
    const tabs = [['roadmap', 'Roadmap'], ['practice', 'MCQs'], ['interview', 'Interview'], ['cards', 'Flashcards'], ['capstone', 'Capstone'], ['progress', 'Progress']];
    el.innerHTML = `<button type="button" class="chip" data-s="courses">← Courses</button>
      <div class="card s-course-head">
        <div><h3>${esc(d.title)}</h3><p class="muted small">Goal: ${esc(p.target)} · ${esc(p.level)} · ${p.minutes} min a day
          <button type="button" class="link-btn" data-s="edit-prefs">Change</button></p>${S.detail.track ? sourceHtml(S.tracks?.tracks.find((x) => x.id === S.detail.track)) : ''}</div>
        ${ring(d.progress, 'Course progress')}
      </div>
      <div class="s-tiles">${tile('Lessons', `${d.lessons_done}/${d.lessons_total}`)}${tile('Modules', `${d.modules_done}/${d.modules_total}`)}
        ${tile('Score', d.assessment.percent == null ? '–' : `${d.assessment.percent}%`, d.assessment.answered ? `${d.assessment.answered} answers` : 'no answers yet')}
        ${tile('Time studied', dur(d.seconds), `${dur(d.seconds_week)} this week`)}${tile('Exercises', String(d.exercises_done))}
        ${tile('Streak', `${d.streak} day${d.streak === 1 ? '' : 's'}`)}${tile('To revise', String(d.revision.cards_due + d.revision.questions_due), `${d.revision.wrong_this_week} wrong this week`)}
        ${d.capstone ? tile('Capstone', `${d.capstone.done}/${d.capstone.total}`) : ''}</div>
      <div class="row-tight s-actions">
        ${d.next_lesson ? `<button type="button" class="btn btn-primary btn-sm" data-s="open-lesson" data-lid="${esc(d.next_lesson.id)}">Next: ${esc(d.next_lesson.title)}</button>` : '<span class="s-pill">All lessons done 🎉</span>'}
        ${d.weak.length ? `<button type="button" class="btn btn-sm" data-s="practice-weak">Revise weak topic: ${esc(d.weak[0].title)}</button>` : ''}
        <button type="button" class="btn btn-sm" data-s="report">Progress report</button>
        ${d.editable ? '<button type="button" class="btn btn-sm" data-s="edit-course">Edit course</button>' : ''}
        <button type="button" class="btn btn-sm" data-s="brain" aria-pressed="${Boolean(S.detail.brain?.enabled)}">Personal context: ${S.detail.brain?.enabled ? 'on' : 'off'}</button>
      </div>
      <div id="s-brain"></div>
      ${d.plan_change ? `<div class="card s-change" role="status"><b>Updated for your new goal</b> (was: ${esc(d.plan_change.previous.target)})
        <p class="small">${d.plan_change.kept} finished lesson${d.plan_change.kept === 1 ? '' : 's'}, your scores and history are kept and won't be assigned again.
        ${d.plan_change.now_core.length ? `Now part of your path: ${d.plan_change.now_core.map(esc).join(', ')}.` : ''}
        ${d.plan_change.now_optional.length ? ` Now optional review: ${d.plan_change.now_optional.map(esc).join(', ')}.` : ''}</p></div>` : ''}
      ${ov ? `<details class="card s-ov" ${d.lessons_done ? '' : 'open'}><summary><b>Course overview</b></summary><p>${esc(ov.summary)}</p>
        ${ov.objectives.length ? `<b class="small">You will be able to</b><ul class="list small">${ov.objectives.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
        ${ov.prerequisites.length ? `<b class="small">Prerequisites</b><ul class="list small">${ov.prerequisites.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
        <b class="small">Completion criteria</b><ul class="list small">${ov.completion.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></details>`
        : `<div class="card"><p class="small">No course overview yet. <button type="button" class="btn btn-sm" data-s="build-ov">Build overview</button></p></div>`}
      <nav class="study-nav s-subnav" role="tablist" aria-label="Course sections">${tabs.map(([k, v]) => `<button type="button" class="chip" role="tab" data-s="ctab" data-tab="${k}" aria-selected="${S.tab === k}">${v}</button>`).join('')}</nav>
      <div id="s-course-body"></div>`;
    renderCourseTab();
  }

  function renderCourseTab() {
    stopPractice(); S.test = null;
    if (S.tab !== 'practice') stopTimer();
    if (S.noAuto) { S.noAuto = false; if (S.tab === 'practice') return; }   // the caller starts a module practice or test itself
    const body = $('#s-course-body');
    if (S.tab === 'roadmap') {
      body.innerHTML = roadmapHtml();
      if (S.focusModule) { const m = body.querySelector(`[data-mod="${CSS.escape(S.focusModule)}"]`); S.focusModule = null; m?.scrollIntoView({ block: 'center' }); m?.querySelector('button')?.focus({ preventScroll: true }); }
    }
    if (S.tab === 'practice') startPractice({});
    if (S.tab === 'cards') openRevision('daily', S.cid);
    if (S.tab === 'capstone') renderCapstone();
    if (S.tab === 'progress') body.innerHTML = progressHtml();
    if (S.tab === 'interview') renderCourseInterview();
  }

  /* ---------- 9.8 practice interview on this course or one module, with its history ---------- */
  async function renderCourseInterview() {
    const body = $('#s-course-body');
    body.innerHTML = skeleton(4, 'list');
    let lst;
    try { lst = await sApi(`/learn/mock?course_id=${encodeURIComponent(S.cid)}`); } catch (e) { body.innerHTML = errHtml("Couldn't load interviews", e); return; }
    if (S.tab !== 'interview') return;
    const scores = lst.sessions.filter((m) => m.summary?.percent != null);
    body.innerHTML = `<form class="card" id="s-cmock-form"><h3>Practice interview</h3>
        <p class="muted small">Interview questions on this course${S.detail.track === 'genai' ? ', from a written set with a model answer outline for each' : ', one per lesson'},
          with a behavioural (STAR) question now and then. Questions you haven't had yet come first. Each answer is scored for relevance, depth and structure, quoting only what you said.</p>
        <div class="row-tight"><label class="field"><span>On</span><select class="select" id="s-cmock-scope"><option value="">The whole course</option>
          ${S.detail.modules.map((m) => `<option value="${esc(m.id)}">${esc(m.title)}</option>`).join('')}</select></label>
        <label class="field"><span>Questions</span><select class="select" id="s-cmock-n">${[4, 6, 8, 10].map((n) => `<option value="${n}" ${n === 6 ? 'selected' : ''}>${n}</option>`).join('')}</select></label></div>
        <button class="btn btn-primary btn-sm" type="submit">Start interview</button></form>
      ${lst.sessions.length ? `<h3 class="set-h">Earlier interviews on this course</h3>
        ${scores.length >= 2 ? `<p class="small">Scores so far, oldest first: ${scores.slice().reverse().map((m) => `${m.summary.percent}%`).join(' → ')}</p>` : ''}
        ${lst.sessions.map((m) => `<div class="card s-row-flex"><button type="button" class="s-row" data-s="mock-open" data-id="${esc(m.id)}">
          <b>${esc(new Date(m.created).toLocaleString())} · ${esc(m.module || 'Whole course')}</b><span class="muted small">${m.answered}/${m.questions} answered${m.summary?.percent != null ? ` · ${m.summary.percent}%` : ''}</span></button>
          <button type="button" class="link-btn" data-s="mock-del" data-id="${esc(m.id)}" aria-label="Delete this interview">Delete</button></div>`).join('')}` : ''}`;
  }

  function roadmapHtml() {
    const d = S.dash, m = Object.fromEntries(d.mastery.map((x) => [x.module, x])), focus = d.overview?.focus || {};
    return `<ol class="s-road">${S.detail.modules.map((mod, i) => {
      const r = m[mod.id];
      return `<li class="card s-mod ${r.optional ? 's-optional' : ''}${S.focusModule === mod.id ? ' s-mod-focus' : ''}" data-mod="${esc(mod.id)}"><div class="s-mod-head"><span class="s-mod-n">${i + 1}</span><div><b>${esc(mod.title)}</b>
        ${r.optional ? '<span class="s-tag">optional review</span>' : ''}${r.weak ? '<span class="s-tag s-tag-bad">needs revision</span>' : ''}
        ${focus[mod.id] ? `<p class="muted small">${esc(focus[mod.id])}</p>` : ''}</div>
        <span class="muted small">${r.lessons_done}/${r.lessons_total} · ${esc(r.level)}</span></div>${bar(r.score, `${mod.title} mastery`)}
        <ul class="s-lessons">${mod.lessons.map((l) => `<li><button type="button" class="s-lesson ${l.done ? 'done' : ''}" data-s="open-lesson" data-lid="${esc(l.id)}">
          <span aria-hidden="true">${l.done ? '✓' : l.ready ? '●' : '○'}</span>${esc(l.title)}<span class="sr-only">${l.done ? ' (done)' : l.ready ? ' (written)' : ''}</span></button></li>`).join('')}</ul>
        <div class="row-tight"><button type="button" class="chip" data-s="practice-mod" data-mid="${esc(mod.id)}">MCQs</button>
          <button type="button" class="chip" data-s="mod-test" data-mid="${esc(mod.id)}">Module test</button>${testBadge(r.test)}</div></li>`;
    }).join('')}</ol>`;
  }

  function progressHtml() {
    const d = S.dash, sc = d.schedule, today = iso();
    const lessonTitle = Object.fromEntries(S.detail.modules.flatMap((m) => m.lessons.map((l) => [l.id, l.title])));
    const modTitle = Object.fromEntries(S.detail.modules.map((m) => [m.id, m.title]));
    return `<div class="card"><span class="card-title">Weekly milestones</span>${sc.weeks.length ? `<ol class="list small">${sc.weeks.map((w) => `<li><b>Week ${w.week}</b> (${esc(w.from)} → ${esc(w.to)}): ${w.lessons} lessons${w.modules_completed.length ? ` · finish ${w.modules_completed.map((x) => esc(modTitle[x])).join(', ')}` : ''}</li>`).join('')}</ol>` : '<p class="small">Every lesson is done.</p>'}
        <p class="muted small">${sc.per_day} lesson${sc.per_day === 1 ? '' : 's'} a day at ${d.prefs.minutes} min, a revision day every 7th day. It moves with you: done lessons drop out.</p></div>
      <div class="card"><span class="card-title">Next 7 days</span><ul class="list small">${sc.days.slice(0, 7).map((x) => `<li${x.date === today ? ' class="s-today"' : ''}><b>${esc(x.date)}</b>: ${x.kind === 'revision' ? 'Revision day (flashcards and missed questions)' : x.lessons.map((l) => esc(lessonTitle[l] || l)).join(', ')}</li>`).join('')}</ul></div>
      <div class="card"><span class="card-title">Weak topics</span>${d.weak.length ? `<ul class="list small">${d.weak.map((w) => `<li>${esc(w.title)} <button type="button" class="link-btn" data-s="practice-mod" data-mid="${esc(w.id)}">Practise</button></li>`).join('')}</ul>` : '<p class="small muted">None yet: a module is weak after 3+ answers under 60% right.</p>'}</div>
      <div class="card"><span class="card-title">Learning history</span>${d.history.length ? `<ul class="list small">${d.history.map((h) => `<li>${esc(new Date(h.at).toLocaleString())} · ${esc({ lesson: 'Read', done: 'Finished', exercise: 'Exercise done', cards: 'Flashcards made', capstone: 'Capstone planned', 'capstone step': 'Capstone step done', tutor: 'Asked the tutor about', prefs: 'Goal set' }[h.kind] || h.kind)}: ${esc(h.detail)}</li>`).join('')}</ul>` : '<p class="small muted">Nothing yet.</p>'}</div>`;
  }

  async function renderCapstone() {
    const body = $('#s-course-body');
    const cap = S.detail.capstone;
    if (!cap) {
      body.innerHTML = `<div class="card"><h3>Capstone project</h3><p class="small">One project that uses what this course teaches, sized for your goal and level, doable on a laptop for free.</p>
        <button type="button" class="btn btn-primary btn-sm" data-s="make-capstone">Plan my capstone</button></div>`;
      return;
    }
    body.innerHTML = `<div class="card"><h3>${esc(cap.title)}</h3><p>${esc(cap.brief)}</p>
      <ul class="s-items">${cap.milestones.map((m, i) => `<li><label class="field check inline"><input type="checkbox" data-s="cap-step" data-i="${i}" ${m.done ? 'checked' : ''}><span>${esc(m.title)}</span></label></li>`).join('')}</ul>
      ${cap.stretch?.length ? `<b class="small">Stretch goals</b><ul class="list small">${cap.stretch.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      <button type="button" class="link-btn" data-s="make-capstone">Plan a different capstone</button></div>`;
  }

  /* ---------- a lesson ---------- */
  async function openLesson(lid, refresh = false) {
    const cid = S.cid;
    show('lesson');
    const el = $('#sv-lesson');
    const mod = S.detail.modules.find((m) => m.lessons.some((l) => l.id === lid));
    const l = mod.lessons.find((x) => x.id === lid);
    el.innerHTML = `<button type="button" class="chip" data-s="back-course">← ${esc(S.detail.title)}</button>
      ${busyHtml(l.ready && !refresh ? 'Opening the lesson…' : 'Writing your lesson for your goal and level… on a local model this can take a few minutes.')}`;
    let les;
    try { les = await sApi('/learn/lesson', { method: 'POST', body: { course_id: cid, lesson_id: lid, refresh, ...model() } }); } catch (e) { el.innerHTML = `<button type="button" class="chip" data-s="back-course">← ${esc(S.detail.title)}</button>${errHtml("Couldn't write the lesson", e)}<button type="button" class="btn btn-sm" data-s="open-lesson" data-lid="${esc(lid)}">Try again</button>`; return; }
    l.ready = true;
    S.lesson = { lid, mod, l };
    const all = S.detail.modules.flatMap((m) => m.lessons), idx = all.findIndex((x) => x.id === lid), next = all[idx + 1];
    const ex = (S.detail.exercises || []).includes(lid);
    el.innerHTML = `<button type="button" class="chip" data-s="back-course">← ${esc(S.detail.title)}</button>
      <article class="card s-lesson-body"><p class="muted small">${esc(mod.title)} · lesson ${mod.lessons.indexOf(l) + 1} of ${mod.lessons.length}</p><h3>${esc(l.title)}</h3>
        ${les.used?.length ? `<p class="s-used small">Used your personal context: ${les.used.map(esc).join(' · ')}</p>` : ''}
        <div class="md">${md(les.markdown)}</div>
        <p class="muted small">AI-written for your goal and level${les.cached ? ` (saved ${esc(new Date(les.at).toLocaleDateString())})` : ''}; not independently verified. Check anything important against official docs.</p></article>
      <div class="row-tight s-actions">
        <button type="button" class="btn ${l.done ? '' : 'btn-primary'} btn-sm" data-s="lesson-done" aria-pressed="${l.done}">${l.done ? '✓ Lesson done' : 'Mark lesson done'}</button>
        <button type="button" class="btn btn-sm" data-s="exercise-done" aria-pressed="${ex}">${ex ? '✓ Exercise done' : 'I did the exercise'}</button>
        <button type="button" class="btn btn-sm" data-s="make-cards">Make flashcards</button>
        <button type="button" class="btn btn-sm" data-s="practice-mod" data-mid="${esc(mod.id)}">Practise this module</button>
        <button type="button" class="btn btn-sm" data-s="regen">Rewrite lesson</button>
        ${next ? `<button type="button" class="btn btn-sm" data-s="open-lesson" data-lid="${esc(next.id)}">Next lesson →</button>` : ''}
      </div>
      <form class="card s-tutor" id="s-tutor-form"><label class="field"><span>Ask the AI tutor about this lesson</span>
        <textarea class="input" id="s-tutor-q" rows="2" maxlength="1500" placeholder="e.g. Why is this better than the alternative? Show me another example."></textarea></label>
        <p class="muted small">The tutor sees this lesson and your goal, nothing else from your chats or files.</p>
        <button class="btn btn-sm" type="submit">Ask</button><div id="s-tutor-out"></div></form>`;
    startTimer(cid);
    renderDiagrams($('#sv-lesson .s-lesson-body'));
  }

  /* ---------- Mermaid diagrams (vendored, loaded only when a lesson has one; strict security) ---------- */
  let mermaidLoad = null;
  function loadMermaid() {
    mermaidLoad ??= new Promise((ok, fail) => {
      const el = document.createElement('script');
      el.src = 'vendor/mermaid/mermaid-11.4.1.min.js';
      el.onload = () => { try { window.mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: document.documentElement.dataset.theme === 'light' ? 'default' : 'dark' }); ok(window.mermaid); } catch (e) { fail(e); } };
      el.onerror = () => fail(new Error('diagram library unavailable'));
      document.head.appendChild(el);
    });
    return mermaidLoad;
  }
  async function renderDiagrams(root) {
    const blocks = [...(root?.querySelectorAll('code.lang-mermaid') || [])];
    if (!blocks.length) return;
    let m; try { m = await loadMermaid(); } catch { return; }          // the text stays readable
    for (const [i, code] of blocks.entries()) {
      const box = code.closest('.code-block'); if (!box) continue;
      try {
        const { svg } = await m.render(`s-mmd-${Date.now()}-${i}`, code.textContent);
        const fig = document.createElement('figure');
        fig.className = 's-diagram'; fig.setAttribute('role', 'img'); fig.setAttribute('aria-label', 'Diagram (the text version follows)');
        fig.innerHTML = svg;
        box.before(fig);
        box.querySelector('.code-head span').textContent = 'diagram source';
      } catch { box.querySelector('.code-head span').textContent = 'diagram (couldn\'t be drawn; text shown)'; }
    }
  }

  /* ---------- Personal AI Brain opt-in for one course (off by default; only ticked items are used) ---------- */
  async function renderBrain() {
    const el = $('#s-brain');
    if (el.innerHTML) { el.innerHTML = ''; return; }
    el.innerHTML = skeleton(1, 'lesson');
    let src; try { src = await sApi('/learn/brain/sources'); } catch (e) { el.innerHTML = errHtml("Couldn't load your personal context", e); return; }
    const b = S.detail.brain || { enabled: false, memories: [], projects: [] };
    const box = (name, id, text, on) => `<label class="field check inline s-brain-item"><input type="checkbox" name="${name}" value="${esc(id)}" ${on ? 'checked' : ''}><span>${esc(text)}</span></label>`;
    const goals = src.goals.map((g) => box('s-bm', g.id, `Goal: ${g.text}`, b.memories.map(String).includes(String(g.id))));
    const mems = src.memories.map((g) => box('s-bm', g.id, g.text, b.memories.map(String).includes(String(g.id))));
    const projs = src.projects.map((x) => box('s-bp', x.id, `Project: ${x.name}`, b.projects.includes(x.id)));
    el.innerHTML = `<form class="card" id="s-brain-form"><h3>Personal context for this course</h3>
      <p class="muted small">Off by default. When on, lessons and the tutor for <b>this course only</b> may use the items you tick to pick better examples. Chats are never used. Each lesson shows what it used.</p>
      ${src.memory_enabled === false ? '<p class="small s-warn" role="status">Memory is off in Settings, so personal context can\'t be used in lessons. Your choices below are kept for when you turn it back on.</p>' : ''}
      <label class="field check inline"><input type="checkbox" id="s-brain-on" ${b.enabled ? 'checked' : ''}><span>Use my personal context in this course</span></label>
      ${goals.length + mems.length + projs.length ? `<div class="s-brain-list">${[...goals, ...projs, ...mems].join('')}</div>`
        : `<p class="small">Nothing to share yet. Add goals in ${remote() ? 'Memory & history' : 'chat ("remember that my goal is …")'}${remote() ? ' or create a project' : ''}.</p>`}
      <div class="row-tight"><button class="btn btn-primary btn-sm" type="submit">Save</button></div></form>`;
  }

  /* ---------- course progress report: a printable page from recorded numbers only ---------- */
  function openReport() {
    const d = S.dash;
    const rows = d.mastery.map((r) => `<tr><td>${esc(r.title)}${r.optional ? ' (optional)' : ''}</td><td>${r.lessons_done}/${r.lessons_total}</td><td>${r.answered ? `${Math.round(100 * r.correct / r.answered)}% of ${r.answered}` : '–'}</td><td>${esc(r.level)}</td></tr>`).join('');
    const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${esc(d.title)}: progress report</title>
      <style>body{font:14px/1.5 system-ui,sans-serif;color:#111;margin:32px;max-width:760px}h1{font-size:22px;margin:0}h2{font-size:15px;margin:22px 0 6px}
      table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:6px 4px;text-align:left}.muted{color:#555}
      .tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.tile{border:1px solid #ddd;border-radius:8px;padding:8px}.tile b{display:block;font-size:18px}
      @media print{button{display:none}body{margin:12mm}}</style></head><body>
      <button onclick="print()">Print or save as PDF</button>
      <h1>${esc(d.title)}</h1><p class="muted">Goal: ${esc(d.prefs.target)} · ${esc(d.prefs.level)} · ${d.prefs.minutes} min a day · report made ${esc(new Date().toLocaleString())}</p>
      <div class="tiles"><div class="tile"><b>${d.progress}%</b>progress</div><div class="tile"><b>${d.lessons_done}/${d.lessons_total}</b>lessons</div>
      <div class="tile"><b>${d.assessment.percent == null ? '–' : `${d.assessment.percent}%`}</b>score (${d.assessment.answered} answers)</div><div class="tile"><b>${dur(d.seconds)}</b>studied</div>
      <div class="tile"><b>${d.exercises_done}</b>exercises</div><div class="tile"><b>${d.streak}</b>day streak</div><div class="tile"><b>${d.revision.cards_due + d.revision.questions_due}</b>to revise</div>
      <div class="tile"><b>${d.capstone ? `${d.capstone.done}/${d.capstone.total}` : '–'}</b>capstone steps</div></div>
      <h2>Modules</h2><table><tr><th>Module</th><th>Lessons</th><th>Practice</th><th>Level</th></tr>${rows}</table>
      <h2>Weak topics</h2><p>${d.weak.length ? d.weak.map((w) => esc(w.title)).join(', ') : 'None recorded.'}</p>
      ${d.capstone ? `<h2>Capstone</h2><p>${esc(d.capstone.title)}: ${d.capstone.done} of ${d.capstone.total} steps done.</p>` : ''}
      <h2>Recent activity</h2><ul>${d.history.slice(0, 10).map((h) => `<li>${esc(new Date(h.at).toLocaleDateString())}: ${esc(h.kind)}, ${esc(h.detail)}</li>`).join('') || '<li>None yet.</li>'}</ul>
      <p class="muted">Every number is recorded by Abhify.AI ${remote() ? 'on this computer' : 'in this browser'}; nothing is estimated. AI-written lesson content isn't included.</p></body></html>`;
    show('report');
    const body = html.slice(html.indexOf('<body>') + 6, html.indexOf('</body>')).replace('<button onclick="print()">Print or save as PDF</button>', '');
    $('#sv-report').innerHTML = `<div class="row-tight s-noprint"><button type="button" class="chip" data-s="back-course">← ${esc(d.title)}</button>
      <button type="button" class="btn btn-primary btn-sm" data-s="print-report">Print or save as PDF</button></div><article class="card s-report">${body}</article>`;
  }

  /* ---------- unlimited practice: the next batch loads as you scroll ---------- */
  function startPractice({ moduleId = null, weak = false, el = null }) {
    const body = el || $('#s-course-body');
    S.test = null; clearOtherRunner(body);
    S.practice = { cid: S.cid, round: 0, moduleId, weak, busy: false, failed: false, asked: [], n: 0, right: 0, answered: 0, obs: null, empty: 0, ended: false, el: body };
    const mods = S.detail.modules;
    body.innerHTML = `${mcqBack(body)}<div class="card s-practice-head"><label class="field"><span>Practise</span><select class="select" id="s-prac-scope">
        <option value="">All modules (rotating)</option><option value="__weak" ${weak ? 'selected' : ''}>Weak topics first</option>
        ${mods.map((m) => `<option value="${esc(m.id)}" ${moduleId === m.id ? 'selected' : ''}>${esc(m.title)}</option>`).join('')}</select></label>
        <span class="s-pill" id="s-prac-score">0 answered</span></div>
      <p class="muted small">Questions keep coming as you scroll. Level follows your course goal. AI-generated: not independently verified.</p>
      <div id="s-prac-list"></div><div id="s-prac-more" class="s-more" aria-live="polite"></div>`;
    const sentinel = $('#s-prac-more');
    S.practice.obs = new IntersectionObserver((ents) => { if (ents.some((e) => e.isIntersecting)) morePractice(); }, { root: null, rootMargin: '400px' });
    S.practice.obs.observe(sentinel);
    startTimer(S.cid);
    morePractice();
  }
  function stopPractice() { if (S.practice?.obs) S.practice.obs.disconnect(); S.practice = null; }
  async function morePractice(force = false) {
    const P = S.practice;
    if (!P || P.busy || ((P.failed || P.ended) && !force)) return;
    P.busy = true; P.failed = false; P.ended = false;
    const more = $('#s-prac-more');
    more.innerHTML = busyHtml('Writing new questions…');
    try {
      const b = await sApi('/learn/mcq', { method: 'POST', body: { course_id: P.cid, round: P.round, level: 'auto', difficulty: 'auto', count: 5, avoid: P.asked.slice(-40),
        ...(P.moduleId ? { module_id: P.moduleId } : {}), ...(P.weak ? { weak: true } : {}), ...model() } });
      if (S.practice !== P) return;
      P.round += 1;
      const list = $('#s-prac-list');
      const fresh = b.questions.filter((q) => !P.asked.some((a) => a.toLowerCase() === q.q.toLowerCase()));
      P.empty = fresh.length ? 0 : P.empty + 1;
      if (P.empty >= 2) {                                        // nothing new twice in a row: stop instead of generating forever
        P.ended = true;
        more.innerHTML = `${stateHtml('empty', 'No new questions for this module right now', 'Try another module or come back later.', true)}<button type="button" class="btn btn-sm" data-s="prac-retry">Try once more</button>`;
        return;
      }
      if (b.difficulty_reason && b.difficulty_reason !== P.reason) {     // 10.5.0 (S2): why the questions got harder or easier
        P.reason = b.difficulty_reason;
        const note = document.createElement('p'); note.className = 'muted small s-diff'; note.setAttribute('role', 'status'); note.textContent = b.difficulty_reason;
        list.appendChild(note);
      }
      for (const q of fresh) {
        P.asked.push(q.q);
        const i = P.n++;
        const div = document.createElement('div');
        div.className = 'card s-q'; div.dataset.i = String(i);
        div._q = q;
        div.innerHTML = `<div class="q-head"><span class="muted small">${esc(q.module || b.module || '')}</span><span class="q-ai">AI</span></div>
          <p class="q-text">${i + 1}. ${esc(q.q)}</p><div class="options">${q.options.map((o, k) => `<button type="button" class="option" data-s="pick" data-k="${k}"><span class="letter">${'ABCD'[k]}</span>${esc(o)}</button>`).join('')}</div><div class="s-why"></div>`;
        list.appendChild(div);
      }
      more.innerHTML = '';
    } catch (e) {
      if (S.practice !== P) return;
      P.failed = true;
      more.innerHTML = `${stateHtml('error', "Couldn't write more questions", e.message, true)}<button type="button" class="btn btn-sm" data-s="prac-retry">Try again</button>`;
    } finally { P.busy = false; }
    // a short first batch may not fill the screen: keep going while the end is visible
    if (S.practice === P && !P.failed && !P.ended) {
      const r = $('#s-prac-more')?.getBoundingClientRect();
      if (r && r.top < window.innerHeight + 200) setTimeout(() => morePractice(), 50);
    }
  }
  async function pick(card, k) {
    const q = card._q;
    if (!q || card.dataset.done) return;
    card.dataset.done = '1';
    const ok = k === q.answer;
    card.querySelectorAll('.option').forEach((b, j) => { b.disabled = true; if (j === q.answer) b.classList.add('correct'); else if (j === k) b.classList.add('wrong'); });
    card.querySelector('.s-why').innerHTML = `<p class="small"><b>${ok ? '✅ Correct.' : `❌ Not quite: the answer is ${'ABCD'[q.answer]}.`}</b> ${esc(q.explanation)}</p>`;
    const P = S.practice;
    if (P) { P.answered++; if (ok) P.right++; const s = $('#s-prac-score'); if (s) s.textContent = `${P.right}/${P.answered} right`; }
    try { await sApi('/learn/mcq/answer', { method: 'POST', body: { skill: q.skill || S.detail?.title || 'General', question: q, correct: ok, course_id: q.course_id || S.cid, module_id: q.module_id } }); } catch { toast("Your answer couldn't be saved."); }
  }

  /* ---------- study time (real, only while a lesson or practice is open and visible) ---------- */
  function startTimer(cid) {
    if (S.timer && S.timer.cid === cid) return;
    stopTimer();
    S.timer = { cid, id: setInterval(() => {
      if (document.visibilityState === 'visible' && document.hasFocus() && $('#tab-study')?.classList.contains('active')) S.pending += 15;
      if (S.pending >= 60) flushTime();
    }, 15000) };
  }
  function flushTime() {
    const t = S.timer; if (!t || !S.pending) return;
    const sec = Math.min(600, S.pending); S.pending = 0;
    sApi(`/learn/courses/${encodeURIComponent(t.cid)}/time`, { method: 'POST', body: { seconds: sec } }).catch(() => {});
  }
  function stopTimer() { if (!S.timer) return; flushTime(); clearInterval(S.timer.id); S.timer = null; }
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flushTime(); });

  /* ---------- skills → courses (from the plan and weak areas) ---------- */
  async function studySkill(skill, practise = false) {
    const t = await tracks();
    for (const tr of t.tracks) {
      if (tr.hidden) continue;                                            // 10.1.0-dev.3: never send anyone to a retired bundle
      const mod = tr.modules.find((m) => m.skills.includes(skill));
      if (!mod) continue;
      const c = await sApi('/learn/courses', { method: 'POST', body: { track: tr.id } });
      await openCourse(c.id, practise ? 'practice' : 'roadmap');
      if (!S.dash.prefs.chosen) { toast('Choose your goal and level first; then the course opens.'); return; }
      if (practise) { S.tab = 'practice'; renderCourse(); stopPractice(); startPractice({ moduleId: mod.id }); return; }
      const m = S.detail.modules.find((x) => x.id === mod.id);
      const l = m.lessons.find((x) => !x.done) || m.lessons[0];
      openLesson(l.id);
      return;
    }
    if (confirm(`No ready-made course covers "${skill}". Create a course on it with the AI?`)) createCustom(skill);
  }
  /* 10.5.0 (S1): a course from the user's own notes. A file is read first (Windows: on this computer, by the app; Web: text
     files in the browser), and its text is shown in the box before anything is made. */
  async function notesFile(input) {
    const f = input.files?.[0]; input.value = '';
    if (!f) return;
    try {
      let text;
      if (remote()) { const fd = new FormData(); fd.append('file', f); text = (await api('/learn/notes/extract', { method: 'POST', form: fd, timeout: 120000 })).text; }
      else if (/\.(txt|md|markdown)$/i.test(f.name)) text = await f.text();
      else throw new Error('Choose a .txt or .md file, or paste your notes.');
      S.notesDraft = String(text || ''); S.notesName = f.name;
      const box = $('#s-notes-text'); if (box) { box.value = S.notesDraft; box.focus(); }
      toast(`Read ${f.name}. Check the text, then press Make the course.`);
    } catch (e) { toast(e.message, 7000); }
  }
  async function createFromNotes() {
    const notes = $('#s-notes-text').value;
    S.notesDraft = notes;
    show('custom');
    $('#sv-custom').innerHTML = busyHtml('Making a course outline from your notes…');
    try {
      const c = await sApi('/learn/courses/notes', { method: 'POST', body: { notes, name: S.notesName || '', ...model() } });
      S.notesDraft = ''; S.notesName = '';
      if (c.notes_cut) toast('Your notes were long, so the outline was made from the first part.', 7000);
      openCourse(c.id, 'roadmap');
    } catch (e) { toast(e.message, 7000); renderCustom(); }
  }
  async function createCustom(topic, where = 'courses') {
    show(where);
    $(`#sv-${where}`).innerHTML = busyHtml(`Writing a course outline for "${topic}"…`);
    try { const c = await sApi('/learn/courses', { method: 'POST', body: { topic, ...model() } }); openCourse(c.id, 'roadmap'); }
    catch (e) { toast(e.message, 7000); if (where === 'custom') renderCustom(); else renderCourses(); }
  }

  /* ---------- Custom tab: courses you write yourself (or let the AI draft), editable any time ----------
     The outline is checked by backend/course_edit.py (Windows) or study-core.js cleanOutline (Web): same rules. */
  async function renderCustom(quiet = false) {
    const el = $('#sv-custom');
    S.edit = null;
    if (!quiet) el.innerHTML = skeleton(2);
    let st;
    try { st = await sApi('/learn/state'); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't load your courses", e, 'custom'); return; }
    if (S.view !== 'custom' || S.edit) return;
    if (quiet && (el.innerHTML !== el._dom || userEdited(el))) return;
    const mine = st.courses.filter((c) => !c.track);
    put(el, `<div class="card"><h3>Create a course</h3>
        <p class="muted small">For any course or technology. Write the modules and lessons yourself, or let the AI draft them and edit afterwards.
          Lessons are written by the AI when you open them, and every course has MCQs and module tests.</p>
        <button type="button" class="btn btn-primary btn-sm" data-s="custom-new">Write my own course</button>
        <form class="s-custom" id="s-custom-ai-form"><label class="field"><span>Or let the AI draft it from a topic</span>
          <input class="input" id="s-custom-ai-topic" maxlength="120" placeholder="e.g. Kafka, Spring AI, System design for fintech" required></label>
          <button class="btn btn-sm" type="submit">Draft with AI</button></form>
        <details class="s-notes"${S.notesDraft ? ' open' : ''}><summary>Or make a course from my notes or a file</summary>
          <form class="s-custom" id="s-notes-form"><label class="field"><span>Paste your notes</span>
            <textarea class="input" id="s-notes-text" rows="6" maxlength="100000" placeholder="Your class notes, a syllabus or a chapter list">${esc(S.notesDraft || '')}</textarea></label>
            <label class="field"><span>Or read a file (${remote() ? 'PDF, Word, PowerPoint, Excel or text' : '.txt or .md'})</span>
              <input type="file" class="input" id="s-notes-file" accept="${remote() ? '.pdf,.docx,.pptx,.xlsx,.csv,.txt,.md' : '.txt,.md,.markdown'}"></label>
            <p class="muted small">The AI on this ${remote() ? 'computer' : 'device'} reads your notes; they are never sent online. Only the course outline is saved, not the notes.</p>
            <button class="btn btn-sm" type="submit">Make the course</button></form></details></div>
      <h3 class="set-h">Your own courses</h3>
      ${mine.length ? mine.map((c) => `<div class="card s-row-flex"><button type="button" class="s-row" data-s="open-course" data-cid="${esc(c.id)}">
          <b>${esc(c.title)}</b><span class="muted small">${c.done} of ${c.total} lessons</span></button>
          <span class="row-tight"><button type="button" class="btn btn-sm" data-s="custom-edit" data-cid="${esc(c.id)}">Edit</button>
            <button type="button" class="link-btn" data-s="custom-del" data-cid="${esc(c.id)}" data-title="${esc(c.title)}">Delete</button></span></div>`).join('')
        : stateHtml('empty', 'No courses of your own yet', 'Write one above, or let the AI draft one from a topic.', true)}`, quiet);
  }
  const blankModule = () => ({ title: '', lessons: [{ title: '' }] });
  async function editCourse(cid) {
    show('custom');
    const el = $('#sv-custom');
    if (!cid) { S.edit = { cid: null, title: '', modules: [blankModule()], doneIds: [] }; renderEditor('[data-ce="title"]'); return; }
    S.edit = { cid, loading: true };
    el.innerHTML = skeleton(2);
    try {
      const c = await sApi(`/learn/courses/${encodeURIComponent(cid)}`);
      if (c.track) { S.edit = null; toast("Ready-made courses can't be edited. Write your own course here instead."); renderCustom(); return; }
      const modules = c.modules.map((m) => ({ id: m.id, title: m.title, lessons: m.lessons.map((l) => ({ id: l.id, title: l.title, done: Boolean(l.done) })) }));
      S.edit = { cid, title: c.title, modules, doneIds: modules.flatMap((m) => m.lessons.filter((l) => l.done).map((l) => l.id)) };
      renderEditor('[data-ce="title"]');
    } catch (e) { S.edit = null; el.innerHTML = errHtml("Couldn't open the course", e, 'custom'); }
  }
  const moveBtns = (kind, mi, li, n, label) => {
    const i = kind === 'mod' ? mi : li, ds = `data-kind="${kind}" data-mi="${mi}"${li == null ? '' : ` data-li="${li}"`}`;
    return `<span class="s-ce-btns"><button type="button" class="icon-btn" data-s="ce-up" ${ds} ${i === 0 ? 'disabled' : ''} aria-label="Move ${label} up">↑</button>`
      + `<button type="button" class="icon-btn" data-s="ce-down" ${ds} ${i === n - 1 ? 'disabled' : ''} aria-label="Move ${label} down">↓</button>`
      + `<button type="button" class="icon-btn" data-s="ce-del" ${ds} aria-label="Remove ${label}">✕</button></span>`;
  };
  function renderEditor(focus = null) {
    const E = S.edit, el = $('#sv-custom');
    const total = E.modules.reduce((n, m) => n + m.lessons.length, 0);
    el.innerHTML = `<button type="button" class="chip" data-s="custom">← Custom</button>
      <form class="card s-ce" id="s-ce-form" novalidate><h3>${E.cid ? 'Edit course' : 'Write your own course'}</h3>
        <label class="field"><span>Course name</span><input class="input" data-ce="title" maxlength="120" value="${esc(E.title)}" placeholder="e.g. Kafka for beginners"></label>
        <p class="muted small">Press Enter in a lesson to add the next one. Paste a list (one lesson per line) to add them all at once. Up to 30 modules, 20 lessons each.</p>
        ${E.modules.map((m, mi) => `<fieldset class="s-ce-mod"><legend class="sr-only">Module ${mi + 1}</legend>
          <div class="s-ce-row"><span class="s-mod-n">${mi + 1}</span><input class="input" data-ce="mod" data-mi="${mi}" maxlength="120" value="${esc(m.title)}" placeholder="Module name" aria-label="Module ${mi + 1} name">
            ${moveBtns('mod', mi, null, E.modules.length, `module ${mi + 1}`)}</div>
          <ol class="s-ce-lessons">${m.lessons.map((l, li) => `<li class="s-ce-row"><input class="input" data-ce="les" data-mi="${mi}" data-li="${li}" maxlength="120" value="${esc(l.title)}" placeholder="Lesson name" aria-label="Module ${mi + 1}, lesson ${li + 1}">
            ${l.done ? '<span class="s-tag s-tag-good" title="You finished this lesson">✓ done</span>' : ''}${moveBtns('les', mi, li, m.lessons.length, `lesson ${li + 1} of module ${mi + 1}`)}</li>`).join('')}</ol>
          <button type="button" class="link-btn" data-s="ce-add-les" data-mi="${mi}">+ Add lesson</button></fieldset>`).join('')}
        <button type="button" class="btn btn-sm" data-s="ce-add-mod">+ Add module</button>
        <p class="muted small" aria-live="polite">${E.modules.length} module${E.modules.length === 1 ? '' : 's'} · ${total} lesson${total === 1 ? '' : 's'}</p>
        <div class="row-tight"><button class="btn btn-primary btn-sm" type="submit">${E.cid ? 'Save changes' : 'Create course'}</button>
          <button type="button" class="btn btn-sm btn-ghost" data-s="custom">Cancel</button></div></form>`;
    if (focus) el.querySelector(focus)?.focus();
  }
  function ceOp(a, b) {
    const E = S.edit; if (!E?.modules) return;
    const mi = +b.dataset.mi, isMod = b.dataset.kind === 'mod', li = b.dataset.li == null ? null : +b.dataset.li;
    let focus = null;
    if (a === 'ce-add-mod') { E.modules.push(blankModule()); focus = `[data-ce="mod"][data-mi="${E.modules.length - 1}"]`; }
    else if (a === 'ce-add-les') { E.modules[mi].lessons.push({ title: '' }); focus = `[data-ce="les"][data-mi="${mi}"][data-li="${E.modules[mi].lessons.length - 1}"]`; }
    else {
      const list = isMod ? E.modules : E.modules[mi].lessons, i = isMod ? mi : li;
      if (a === 'ce-up' || a === 'ce-down') {
        const j = a === 'ce-up' ? i - 1 : i + 1;
        if (j < 0 || j >= list.length) return;
        [list[i], list[j]] = [list[j], list[i]];
        focus = isMod ? `[data-ce="mod"][data-mi="${j}"]` : `[data-ce="les"][data-mi="${mi}"][data-li="${j}"]`;
      } else if (a === 'ce-del') {
        list.splice(i, 1);
        if (isMod && !E.modules.length) E.modules.push(blankModule());
        if (!isMod && !list.length) list.push({ title: '' });
        focus = isMod ? '[data-s="ce-add-mod"]' : `[data-s="ce-add-les"][data-mi="${mi}"]`;
      }
    }
    renderEditor(focus);
  }
  async function saveEditor(btn) {
    const E = S.edit; if (!E?.modules) return;
    const modules = E.modules.map((m) => ({ ...(m.id ? { id: m.id } : {}), title: m.title,
      lessons: m.lessons.map((l) => ({ ...(l.id ? { id: l.id } : {}), title: l.title })) }));
    if (E.cid) {                                                   // finished lessons removed in this edit lose their progress: ask first
      const kept = new Set(E.modules.flatMap((m) => (m.title.trim() ? m.lessons : []).filter((l) => l.title.trim() && l.id).map((l) => l.id)));
      const lost = E.doneIds.filter((x) => !kept.has(x)).length;
      if (lost && !confirm(`${lost} finished lesson${lost === 1 ? '' : 's'} will be removed with ${lost === 1 ? 'its' : 'their'} progress. Save anyway?`)) return;
    }
    btn.disabled = true;
    try {
      const c = E.cid ? await sApi(`/learn/courses/${encodeURIComponent(E.cid)}/outline`, { method: 'PUT', body: { title: E.title, modules } })
        : await sApi('/learn/courses/own', { method: 'POST', body: { title: E.title, modules } });
      S.edit = null; toast(E.cid ? 'Course saved' : 'Course created'); openCourse(c.id, 'roadmap');
    } catch (err) { toast(err.message, 7000); btn.disabled = false; }
  }
  function onInput(e) {
    const t = e.target, E = S.edit;
    if (t.id === 's-notes-text') { S.notesDraft = t.value; return; }   // 10.5.0: kept if making the course fails
    if (!E?.modules || !t.dataset?.ce) return;
    if (t.dataset.ce === 'title') E.title = t.value;
    else if (t.dataset.ce === 'mod') E.modules[+t.dataset.mi].title = t.value;
    else if (t.dataset.ce === 'les') E.modules[+t.dataset.mi].lessons[+t.dataset.li].title = t.value;
  }
  function editorKey(e) {                                           // Enter adds the next lesson instead of submitting the form
    const t = e.target, E = S.edit;
    if (e.key !== 'Enter' || !E?.modules || !t.dataset?.ce || e.isComposing) return false;
    e.preventDefault();
    const mi = +t.dataset.mi;
    if (t.dataset.ce === 'les') {
      const li = +t.dataset.li;
      E.modules[mi].lessons.splice(li + 1, 0, { title: '' });
      renderEditor(`[data-ce="les"][data-mi="${mi}"][data-li="${li + 1}"]`);
    } else if (t.dataset.ce === 'mod') $(`#sv-custom [data-ce="les"][data-mi="${mi}"][data-li="0"]`)?.focus();
    else $('#sv-custom [data-ce="mod"][data-mi="0"]')?.focus();
    return true;
  }
  function onPaste(e) {                                             // a pasted list becomes one lesson per line
    const t = e.target, E = S.edit;
    if (!E?.modules || t.dataset?.ce !== 'les') return;
    const lines = (e.clipboardData?.getData('text') || '').split(/\r?\n/).map((s) => s.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, '').trim()).filter(Boolean);
    if (lines.length < 2) return;
    e.preventDefault();
    const mi = +t.dataset.mi, li = +t.dataset.li, ls = E.modules[mi].lessons;
    if (!ls[li].title.trim()) ls[li].title = lines.shift();
    ls.splice(li + 1, 0, ...lines.map((title) => ({ title })));
    renderEditor(`[data-ce="les"][data-mi="${mi}"][data-li="${li + lines.length}"]`);
  }

  /* ---------- module test: 10 questions on one module, scored at the end (70% passes; the best score is kept) ---------- */
  const TEST_SIZE = 10;                                             // study-core.js TEST_SIZE / course_edit.py TEST_SIZE
  const testBadge = (t) => (t ? `<span class="s-tag ${t.passed ? 's-tag-good' : ''}">Test: best ${t.best}%${t.passed ? ' ✓ passed' : ''}</span>` : '');
  function clearOtherRunner(body) {                                 // one practice or test on screen at a time (its parts use fixed ids)
    for (const sel of ['#s-course-body', '#s-mcq-body']) { const o = $(sel); if (o && o !== body && o.querySelector('#s-prac-list, #s-test')) o.innerHTML = ''; }
  }
  const mcqBack = (body) => (body.id === 's-mcq-body' ? '<button type="button" class="chip" data-s="mcq-menu">← Modules</button>' : '');
  async function startTest(mid, el = null) {
    const body = el || $('#s-course-body');
    stopPractice(); clearOtherRunner(body);
    const mod = S.detail.modules.find((m) => m.id === mid); if (!mod) return;
    const T = S.test = { cid: S.cid, mid, title: mod.title, qs: [], picks: [], done: false, el: body };
    const back = mcqBack(body), retry = `<button type="button" class="btn btn-sm" data-s="mod-test" data-mid="${esc(mid)}">Try again</button>`;
    body.innerHTML = `${back}${busyHtml(`Writing a ${TEST_SIZE}-question test on "${mod.title}"…`)}`;
    startTimer(S.cid);
    const asked = [];
    let err = null;
    try {
      for (let round = 0; round < 5 && T.qs.length < TEST_SIZE; round++) {
        const b = await sApi('/learn/mcq', { method: 'POST', body: { course_id: T.cid, round, level: 'auto', count: 5, module_id: mid, avoid: asked.slice(-40), ...model() } });
        if (S.test !== T) return;
        for (const q of b.questions) if (T.qs.length < TEST_SIZE && !asked.some((a) => a.toLowerCase() === q.q.toLowerCase())) { asked.push(q.q); T.qs.push(q); }
      }
    } catch (e) { err = e; }
    if (S.test !== T) return;
    if (T.qs.length < 5) {
      body.innerHTML = back + (err ? errHtml("Couldn't write the test", err) : stateHtml('empty', "Couldn't write enough questions", 'Try again, or pick another module.', true)) + retry;
      return;
    }
    body.innerHTML = `${back}<div class="card s-practice-head"><b>Module test: ${esc(T.title)}</b><span class="s-pill" id="s-test-count">0/${T.qs.length} answered</span></div>
      <p class="muted small">Answer every question, then finish to see your score and the right answers. 70% passes. AI-generated: not independently verified.</p>
      <div id="s-test-result"></div>
      <div id="s-test">${T.qs.map((q, i) => `<div class="card s-q" data-i="${i}"><p class="q-text">${i + 1}. ${esc(q.q)}</p>
        <div class="options" role="radiogroup" aria-label="Question ${i + 1}">${q.options.map((o, k) => `<button type="button" class="option" role="radio" aria-checked="false" data-s="test-pick" data-i="${i}" data-k="${k}"><span class="letter">${'ABCD'[k]}</span>${esc(o)}</button>`).join('')}</div>
        <div class="s-why"></div></div>`).join('')}</div>
      <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-s="test-finish" disabled>Finish test</button></div>`;
  }
  function testPick(b) {
    const T = S.test; if (!T || T.done) return;
    const i = +b.dataset.i, k = +b.dataset.k;
    T.picks[i] = k;
    b.closest('.options').querySelectorAll('.option').forEach((o) => { const on = o === b; o.classList.toggle('selected', on); o.setAttribute('aria-checked', String(on)); });
    const n = T.picks.filter((p) => p != null).length;
    const c = $('#s-test-count'); if (c) c.textContent = `${n}/${T.qs.length} answered`;
    const f = T.el.querySelector('[data-s="test-finish"]'); if (f) f.disabled = n < T.qs.length;
  }
  async function finishTest(btn) {
    const T = S.test; if (!T || T.done) return;
    T.done = true; btn.disabled = true;
    const answers = T.qs.map((q, i) => T.picks[i] === q.answer);
    T.el.querySelectorAll('#s-test .s-q').forEach((card, i) => {
      const q = T.qs[i], k = T.picks[i];
      card.querySelectorAll('.option').forEach((o, j) => { o.disabled = true; if (j === q.answer) o.classList.add('correct'); else if (j === k) o.classList.add('wrong'); });
      card.querySelector('.s-why').innerHTML = `<p class="small"><b>${answers[i] ? '✅ Correct.' : `❌ The answer is ${'ABCD'[q.answer]}.`}</b> ${esc(q.explanation || '')}</p>`;
    });
    for (const [i, q] of T.qs.entries()) {                          // each answer counts for mastery and review, like practice
      try { await sApi('/learn/mcq/answer', { method: 'POST', body: { skill: q.skill || S.detail?.title || 'General', question: q, correct: answers[i], course_id: T.cid, module_id: T.mid } }); } catch { /* the test score below still saves */ }
    }
    const out = $('#s-test-result');
    let r;
    try { r = await sApi(`/learn/courses/${encodeURIComponent(T.cid)}/test`, { method: 'POST', body: { module_id: T.mid, answers } }); }
    catch (e) { if (out) out.innerHTML = errHtml("Your test score couldn't be saved", e); return; }
    const row = S.dash?.mastery?.find((m) => m.module === T.mid); if (row && S.cid === T.cid) row.test = r.record;
    const again = T.el.id === 's-mcq-body' ? `data-s="mcq-start" data-mid="${esc(T.mid)}"` : `data-s="practice-mod" data-mid="${esc(T.mid)}"`;
    if (out && S.test === T) {
      out.innerHTML = `<div class="card s-test-result" role="status"><h3>${r.percent}% · ${r.correct} of ${r.total} right</h3>
        <p>${r.passed ? '✅ Passed.' : 'Not passed yet: 70% passes.'} Best so far: ${r.record.best}% (${r.record.taken} test${r.record.taken === 1 ? '' : 's'}).</p>
        <div class="row-tight"><button type="button" class="btn btn-sm" data-s="mod-test" data-mid="${esc(T.mid)}">Take another test</button>
          <button type="button" class="btn btn-sm" ${again}>Practise this module</button></div></div>`;
      out.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }
  }

  /* ---------- Course MCQs tab: pick any course, then practise a module or take its test ---------- */
  async function renderMcqs(quiet = false) {
    const el = $('#sv-mcqs');
    if (!quiet) { stopPractice(); S.test = null; el.innerHTML = skeleton(4, 'list'); }
    let st;
    try { st = await sApi('/learn/state'); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't load your courses", e, 'mcqs'); return; }
    if (S.view !== 'mcqs') return;
    if (quiet && (el.innerHTML !== el._dom || userEdited(el) || S.test)) return;
    if (!st.courses.length) {
      put(el, `${stateHtml('empty', 'No courses yet', 'Add a ready-made course or create your own; then practise its MCQs here.', true)}
        <div class="row-tight"><button type="button" class="btn btn-sm" data-sv="courses">Courses</button><button type="button" class="btn btn-sm" data-sv="custom">Custom</button></div>`, quiet);
      return;
    }
    const cid = st.courses.some((c) => c.id === S.mcqCid) ? S.mcqCid : st.courses[0].id;
    S.mcqCid = cid;
    put(el, `<div class="card"><label class="field"><span>Course</span><select class="select" id="s-mcq-course">${st.courses.map((c) => `<option value="${esc(c.id)}" ${c.id === cid ? 'selected' : ''}>${esc(c.title)}</option>`).join('')}</select></label>
      <p class="muted small">Practise as many questions as you like, or take a ${TEST_SIZE}-question module test (70% passes; your best score is kept). AI-generated: not independently verified.</p></div>
      <div id="s-mcq-body"></div>`, quiet);
    await loadMcqCourse(cid, quiet);
  }
  async function loadMcqCourse(cid, quiet = false) {
    const body = $('#s-mcq-body'); if (!body) return;
    if (quiet && body._dom !== undefined && body.innerHTML !== body._dom) return;   // a practice or test runs here
    if (!quiet) { stopPractice(); S.test = null; body.innerHTML = skeleton(4, 'list'); }
    let dash, detail;
    try { [dash, detail] = await Promise.all([sApi(`/learn/courses/${encodeURIComponent(cid)}/dashboard`), sApi(`/learn/courses/${encodeURIComponent(cid)}`)]); }
    catch (e) { if (!quiet) body.innerHTML = errHtml("Couldn't open the course", e); return; }
    if (S.view !== 'mcqs' || S.mcqCid !== cid) return;
    if (quiet && (S.test || (body._dom !== undefined && body.innerHTML !== body._dom))) return;
    S.cid = cid; S.dash = dash; S.detail = detail;
    const m = Object.fromEntries(dash.mastery.map((x) => [x.module, x]));
    put(body, `<div class="row-tight s-actions"><button type="button" class="btn btn-primary btn-sm" data-s="mcq-start">MCQs from all modules</button>
        ${dash.weak.length ? '<button type="button" class="btn btn-sm" data-s="mcq-start" data-weak="1">Weak topics first</button>' : ''}</div>
      <ol class="s-road">${detail.modules.map((mod, i) => { const r = m[mod.id]; return `<li class="card s-row-flex"><div><b>${i + 1}. ${esc(mod.title)}</b>
        <span class="muted small">${r.answered ? `${r.correct}/${r.answered} right in practice` : 'Not practised yet'}</span> ${testBadge(r.test)}</div>
        <span class="row-tight"><button type="button" class="btn btn-sm" data-s="mcq-start" data-mid="${esc(mod.id)}">MCQs</button>
          <button type="button" class="btn btn-sm" data-s="mod-test" data-mid="${esc(mod.id)}">Module test</button></span></li>`; }).join('')}</ol>`, quiet);
  }

  /* ---------- interview plan from a job description ---------- */
  function planItemHtml(it, key) {
    const act = { lesson: ['Study', 'study-skill'], mcq: ['Practise', 'practise-skill'], story: ['Stories', 'stories'], review: ['Revise', 'rev-daily'] }[it.type];
    const realSkill = !['All skills', 'Missed questions', 'Behavioural'].includes(it.skill);
    return `<li><label class="field check inline"><input type="checkbox" data-s="plan-item" data-key="${esc(key)}" ${it.done ? 'checked' : ''}>
      <span>${esc(it.title)} <span class="muted small">· ${it.minutes} min</span></span></label>
      ${act && (realSkill || it.type === 'story' || it.type === 'review') ? `<button type="button" class="link-btn" data-s="${act[1]}" data-skill="${esc(it.skill)}">${act[0]}</button>` : ''}</li>`;
  }
  async function renderPlan(forceForm = false, quiet = false) {
    const el = $('#sv-plan');
    if (!quiet) el.innerHTML = skeleton(4, 'list');
    let st; try { st = await sApi('/learn/state'); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't load the plan", e, 'plan'); return; }
    if (quiet && (S.view !== 'plan' || el.innerHTML !== el._dom || userEdited(el))) return;
    const p = st.plan;
    if (!p || forceForm) {
      put(el, `<form class="card" id="s-plan-form"><h3>Interview plan from a job description</h3>
        <p class="muted small">Paste the job description. Abhify finds the skills it asks for, compares them with your resume and makes a day-by-day plan until your interview. Everything stays ${remote() ? 'on this computer' : 'in this browser'}.</p>
        <label class="field"><span>Job description</span><textarea class="input" id="s-jd" rows="8" maxlength="20000" required placeholder="Paste the full job post, including the requirements"></textarea></label>
        <label class="field"><span>Your resume or skills (optional)</span><textarea class="input" id="s-resume" rows="4" maxlength="20000" placeholder="Paste your resume text, or just a list of your skills"></textarea></label>
        <div class="s-form-row"><label class="field"><span>Interview date (optional)</span><input class="input" type="date" id="s-date" min="${iso()}"></label>
          <label class="field"><span>Time per day</span><select class="select" id="s-pmin">${[30, 45, 60, 90, 120].map((m) => `<option value="${m}" ${m === 60 ? 'selected' : ''}>${m} minutes</option>`).join('')}</select></label></div>
        <div class="row-tight"><button class="btn btn-primary btn-sm" type="submit">Make my plan</button>${p ? '<button type="button" class="btn btn-sm" data-s="plan">Cancel</button>' : ''}</div>
        <p class="muted small">To see which skills you still need for a job and the lesson for each, use <button type="button" class="link-btn" data-s="job-check">Check a job against My skills</button>.</p></form>`, quiet);
      return;
    }
    const today = iso(), left = p.interview ? Math.round((Date.parse(`${p.interview}T00:00:00`) - Date.parse(`${today}T00:00:00`)) / 86400000) : null;
    put(el, `<div class="card"><div class="card-head"><div><h3>${esc(p.jd_title || 'Your interview plan')}</h3>
        <p class="muted small">${p.interview ? `Interview ${esc(p.interview)}${left >= 0 ? ` · ${left} day${left === 1 ? '' : 's'} to go` : ' (date passed)'}` : `${p.days.length}-day plan (no interview date)`} · ${p.minutes} min a day</p></div>
        <div class="row-tight"><button type="button" class="chip" data-s="plan-new">New plan</button><button type="button" class="chip" data-s="plan-del">Delete</button></div></div>
        ${ring(st.readiness.overall, 'Readiness for this job')}<p class="small"><b>${esc(st.readiness.level)}</b> · from your practice answers and finished lessons on these skills</p>
        <b class="small">The job asks for</b><p>${p.skills.required.map((s) => `<span class="s-tag">${esc(s)}</span>`).join(' ')}${p.skills.preferred.map((s) => `<span class="s-tag s-tag-soft">${esc(s)} (nice to have)</span>`).join(' ')}</p>
        ${p.resume_skills.length ? `<b class="small">Found on your resume</b><p class="small muted">${p.resume_skills.map(esc).join(', ')}</p>` : ''}
        <b class="small">Focus, in order</b><ol class="list small">${p.gaps.map((g) => { const r = st.readiness.skills.find((x) => x.skill === g.skill); return `<li>${esc(g.skill)} <span class="muted">· ${esc(g.why)}${r ? ` · ${r.score}%` : ''}</span> <button type="button" class="link-btn" data-s="study-skill" data-skill="${esc(g.skill)}">Study</button></li>`; }).join('')}</ol></div>
      ${st.plan_history?.length ? `<details class="card"><summary><b>Earlier plans</b> <span class="muted small">(${st.plan_history.length}, kept for reference)</span></summary>
        <ul class="list small">${st.plan_history.slice().reverse().map((h) => `<li>${esc(h.jd_title || 'Plan')} · made ${esc(new Date(h.created).toLocaleDateString())} · replaced ${esc(new Date(h.archived_at).toLocaleDateString())} · ${h.gaps.length} focus skills</li>`).join('')}</ul></details>` : ''}
      <div class="s-days">${p.days.map((d) => { const doneN = d.items.filter((_, j) => p.done.includes(`${d.day}:${j}`)).length; return `<details class="card s-day ${d.date === today ? 's-today' : ''}" ${d.date === today ? 'open' : ''}>
        <summary><b>Day ${d.day}</b> · ${esc(d.date)}${d.date === today ? ' · today' : ''} <span class="muted small">${doneN}/${d.items.length} done</span></summary>
        <ul class="s-items">${d.items.map((it, j) => planItemHtml({ ...it, done: p.done.includes(`${d.day}:${j}`) }, `${d.day}:${j}`)).join('')}</ul></details>`; }).join('')}</div>`, quiet);
  }

  /* ---------- STAR stories ---------- */
  const STAR = [['situation', 'Situation', 'Where and when? What was going on?'], ['task', 'Task', 'What were you responsible for?'],
    ['action', 'Action', 'What did *you* do, step by step?'], ['result', 'Result', 'What changed? Numbers if you have them.']];
  async function renderStories(editId = null, quiet = false) {
    const el = $('#sv-stories');
    if (!quiet) el.innerHTML = skeleton(2);
    let r; try { r = await sApi('/learn/stories'); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't load stories", e, 'stories'); return; }
    if (quiet && (S.view !== 'stories' || el.innerHTML !== el._dom)) return;
    const count = Object.fromEntries(r.competencies.map((c) => [c.id, r.stories.filter((s) => s.competencies.includes(c.id)).length]));
    if (editId !== null) { storyEditor(r, editId === '' ? null : r.stories.find((s) => s.id === editId)); return; }
    put(el, `<div class="card"><h3>STAR story bank</h3><p class="muted small">Behavioural interviews ask for stories. Write each once (Situation, Task, Action, Result), get AI coaching, and cover all 8 common themes.</p>
        <div class="s-comp">${r.competencies.map((c) => `<span class="s-tag ${count[c.id] ? '' : 's-tag-soft'}" title="${esc(c.question)}">${count[c.id] ? '✓' : '○'} ${esc(c.title)}</span>`).join('')}</div>
        <button type="button" class="btn btn-primary btn-sm" data-s="story-new">Write a story</button></div>
      ${r.stories.length ? r.stories.slice().sort((a, b) => b.updated - a.updated).map((s) => `<button type="button" class="card card--interactive s-row" data-s="story-edit" data-id="${esc(s.id)}">
        <b>${esc(s.title)}</b><span class="muted small">${s.competencies.map((k) => esc(r.competencies.find((c) => c.id === k)?.title || k)).join(', ') || 'no theme chosen'}${s.coach ? ` · coached: ${Object.values(s.coach.scores).reduce((a, b) => a + b, 0)}/20` : ''}</span></button>`).join('')
        : stateHtml('empty', 'No stories yet', `Start with: ${r.competencies[0].question}`)}`, quiet);
  }
  function storyEditor(r, s) {
    const el = $('#sv-stories');
    s ||= { id: null, title: '', competencies: [], situation: '', task: '', action: '', result: '', coach: null };
    el.innerHTML = `<button type="button" class="chip" data-s="stories">← Stories</button>
      <form class="card" id="s-story-form" data-id="${esc(s.id || '')}"><label class="field"><span>Title</span><input class="input" id="s-st-title" maxlength="120" required value="${esc(s.title)}" placeholder="e.g. Rescued a failing data migration"></label>
        <fieldset class="s-pref"><legend>Themes this story shows</legend><div class="s-comp">${r.competencies.map((c) => `<label class="s-tag s-check"><input type="checkbox" name="s-comp" value="${esc(c.id)}" ${s.competencies.includes(c.id) ? 'checked' : ''}> ${esc(c.title)}</label>`).join('')}</div></fieldset>
        ${STAR.map(([k, t, h]) => `<label class="field"><span>${t}</span><textarea class="input" data-f="${k}" rows="3" maxlength="2000" placeholder="${esc(h)}">${esc(s[k])}</textarea></label>`).join('')}
        <div class="row-tight"><button class="btn btn-primary btn-sm" type="submit">Save</button><button type="button" class="btn btn-sm" data-s="story-coach">Save and get coaching</button>
          ${s.id ? '<button type="button" class="btn btn-sm" data-s="story-del">Delete</button>' : ''}</div></form>
      <div id="s-coach-out">${s.coach ? coachHtml(s.coach) : ''}</div>`;
  }
  function coachHtml(c) {
    return `<div class="card"><span class="card-title">Coaching</span><div class="s-star">${STAR.map(([k, t]) => `<div><span class="small">${t}</span>${bar(c.scores[k] * 20, `${t} score`)}<b class="small">${c.scores[k]}/5</b></div>`).join('')}</div>
      ${c.missing.length ? `<b class="small">Missing</b><ul class="list small">${c.missing.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      ${c.tips.length ? `<b class="small">Tips</b><ul class="list small">${c.tips.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      ${c.improved ? `<b class="small">A tighter version (only your facts)</b><blockquote class="s-quote">${esc(c.improved)}</blockquote><button type="button" class="link-btn" data-s="copy-improved">Copy</button>` : ''}
      <p class="muted small">AI feedback; your story stays as you wrote it.</p></div>`;
  }
  async function saveStory(coach) {
    const f = $('#s-story-form');
    const body = { title: $('#s-st-title').value.trim(), competencies: [...f.querySelectorAll('input[name="s-comp"]:checked')].map((x) => x.value) };
    if (f.dataset.id) body.id = f.dataset.id;
    f.querySelectorAll('textarea[data-f]').forEach((t) => { body[t.dataset.f] = t.value.trim(); });
    if (!body.title) { toast('Give the story a short title.'); return; }
    let s; try { s = await sApi('/learn/stories', { method: 'POST', body }); } catch (e) { toast(e.message, 6000); return; }
    f.dataset.id = s.id;
    if (!coach) { toast('Story saved'); renderStories(); return; }
    $('#s-coach-out').innerHTML = busyHtml('Your coach is reading the story…');
    try { const c = await sApi(`/learn/stories/${encodeURIComponent(s.id)}/coach`, { method: 'POST', body: model() }); $('#s-coach-out').innerHTML = coachHtml(c); } catch (e) { $('#s-coach-out').innerHTML = errHtml("Couldn't get coaching", e); }
  }

  /* ---------- mock interview (dev.2): questions from the interview plan, spoken with the app's voice; mic only while answering ---------- */
  const MOCK = { s: null, i: 0, t0: 0, tick: 0, rec: null };
  async function renderMock(sid = null, quiet = false) {
    const el = $('#sv-mock');
    if (!quiet) stopMockTimer();
    if (sid) {
      el.innerHTML = skeleton(2);
      try { MOCK.s = await sApi(`/learn/mock/${encodeURIComponent(sid)}`); } catch (e) { el.innerHTML = errHtml("Couldn't open the session", e, 'mock'); return; }
      MOCK.i = Math.max(0, MOCK.s.questions.findIndex((q) => !q.answer));
      if (MOCK.s.finished || MOCK.s.questions.every((q) => q.answer)) { mockSummary(); return; }
      mockQuestion(); return;
    }
    if (!quiet) el.innerHTML = skeleton(2);
    let lst, st;
    try { [lst, st] = await Promise.all([sApi('/learn/mock'), sApi('/learn/state')]); } catch (e) { if (!quiet) el.innerHTML = errHtml("Couldn't load interviews", e, 'mock'); return; }
    if (quiet && (S.view !== 'mock' || el.innerHTML !== el._dom || userEdited(el))) return;
    put(el, `<form class="card" id="s-mock-form"><h3>Mock interview</h3>
        <p class="muted small">${st.plan ? `Questions on the skills in your interview plan (${esc(st.plan.jd_title || 'job')}), alternating with behavioural questions.` : 'Make an interview plan first for job-specific questions; otherwise your weakest practice skills are used.'}
        Each answer is scored for relevance, depth and structure, quoting only what you said. ${remote() ? 'Speech is transcribed on this computer.' : ''}</p>
        <label class="field"><span>Questions</span><select class="select" id="s-mock-n">${[4, 6, 8, 10].map((n) => `<option value="${n}" ${n === 6 ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
        <button class="btn btn-primary btn-sm" type="submit">Start interview</button></form>
      ${lst.sessions.length ? `<h3 class="set-h">Earlier interviews</h3>${lst.sessions.map((m) => `<div class="card s-row-flex"><button type="button" class="s-row" data-s="mock-open" data-id="${esc(m.id)}">
        <b>${esc(new Date(m.created).toLocaleString())}${m.job ? ` · ${esc(m.job)}` : ''}</b><span class="muted small">${m.answered}/${m.questions} answered${m.summary?.percent != null ? ` · ${m.summary.percent}%` : ''}</span></button>
        <button type="button" class="link-btn" data-s="mock-del" data-id="${esc(m.id)}" aria-label="Delete this interview">Delete</button></div>`).join('')}` : ''}`, quiet);
  }
  /** A course interview goes back to its course's Interview tab; others to the interview list. */
  const mockBack = () => (MOCK.s?.course_id ? `<button type="button" class="chip" data-s="cmock-back" data-cid="${esc(MOCK.s.course_id)}">← Course</button>`
    : '<button type="button" class="chip" data-s="mock">← Interviews</button>');
  function stopMockTimer() { clearInterval(MOCK.tick); MOCK.tick = 0; try { MOCK.rec?.stop(); } catch { /* stopped */ } }
  function mockQuestion() {
    const s = MOCK.s, q = s.questions[MOCK.i], el = $('#sv-mock');
    el.innerHTML = `${mockBack()}
      <div class="card"><p class="muted small">${s.course ? `${esc(s.course)}${s.module ? ` · ${esc(s.module)}` : ''} · ` : ''}Question ${MOCK.i + 1} of ${s.questions.length} · ${q.kind === 'technical' ? (s.module && q.skill === s.module ? 'Technical' : esc(q.skill)) : 'Behavioural'}</p>
        <h3 class="s-mock-q">${esc(q.question)}</h3>
        <div class="row-tight"><button type="button" class="btn btn-sm" data-s="mock-speak">▶ Read it to me</button><span class="s-pill" id="s-mock-timer" aria-live="off">0:00 / 2:00</span></div>
        <label class="field"><span>Your answer</span><textarea class="input" id="s-mock-a" rows="6" maxlength="4000" placeholder="Type, or use the microphone">${esc(q.answer || '')}</textarea></label>
        <div class="row-tight"><button type="button" class="btn btn-sm" data-s="mock-mic" aria-pressed="false">🎤 Answer by voice</button>
          <button type="button" class="btn btn-primary btn-sm" data-s="mock-submit">Submit answer</button>
          <button type="button" class="link-btn" data-s="mock-skip">${MOCK.i + 1 < s.questions.length ? 'Skip' : 'Finish'}</button></div>
        <div id="s-mock-fb">${q.feedback ? feedbackHtml(q.feedback) + outlineHtml(q.outline) : ''}</div></div>`;
    MOCK.t0 = Date.now();
    MOCK.tick = setInterval(() => {
      const sec = Math.round((Date.now() - MOCK.t0) / 1000), t = $('#s-mock-timer');
      if (t) { t.textContent = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')} / 2:00`; t.classList.toggle('s-bad', sec > 120); }
    }, 1000);
  }
  function feedbackHtml(f) {
    return `<div class="s-star">${['relevance', 'depth', 'structure'].map((k) => `<div><span class="small">${k[0].toUpperCase() + k.slice(1)}</span>${bar(f.scores[k] * 20, `${k} score`)}<b class="small">${f.scores[k]}/5</b></div>`).join('')}</div>
      ${f.evidence.length ? `<b class="small">From your answer</b><ul class="list small">${f.evidence.map((x) => `<li>“${esc(x)}”</li>`).join('')}</ul>` : ''}
      ${f.tips.length ? `<b class="small">Tips</b><ul class="list small">${f.tips.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}`;
  }
  /** 9.8: the points a good answer covers (written questions only), shown after you answer. */
  const outlineHtml = (o) => (o?.length ? `<div class="s-outline"><b class="small">A good answer covers</b><ul class="list small">${o.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '');
  async function mockSummary() {
    stopMockTimer();
    const s = await sApi(`/learn/mock/${encodeURIComponent(MOCK.s.id)}/finish`, { method: 'POST' });
    MOCK.s = s;
    const m = s.summary;
    $('#sv-mock').innerHTML = `${mockBack()}
      <div class="card"><h3>Interview result${s.course ? `: ${esc(s.module || s.course)}` : ''}</h3>${m.percent == null ? '<p>No answers were scored.</p>' : `${ring(m.percent, 'Interview score')}
        <p class="small">${m.answered} answer${m.answered === 1 ? '' : 's'} scored · relevance ${m.means.relevance} · depth ${m.means.depth} · structure ${m.means.structure} (out of 5). Work most on <b>${esc(m.weakest)}</b>.</p>`}</div>
      ${s.questions.map((q, i) => `<details class="card"><summary><b>${i + 1}. ${esc(q.question)}</b>${q.feedback ? ` <span class="muted small">${q.feedback.total}/15</span>` : q.answer ? ' <span class="muted small">not scored</span>' : ' <span class="muted small">skipped</span>'}</summary>
        ${q.answer ? `<p class="small"><b>You said:</b> ${esc(q.answer)}${q.seconds != null ? ` <span class="muted">(${q.seconds}s)</span>` : ''}</p>` : ''}${q.feedback ? feedbackHtml(q.feedback) : ''}${outlineHtml(q.outline)}</details>`).join('')}
      <p class="muted small">AI feedback from a local model; it can be wrong. The transcript is saved ${remote() ? 'on this computer' : 'in this browser'}.</p>`;
  }
  async function mockMic(btn) {
    if (MOCK.rec) { MOCK.rec.stop(); return; }
    const box = $('#s-mock-a');
    if (remote()) {                                                // this computer's Whisper (/transcribe), like the voice button
      let stream; try { stream = await openMic(); } catch (e) { toast(micErrorMessage(e), 8000); return; }
      const chunks = [], rec = new MediaRecorder(stream);
      MOCK.rec = rec; btn.setAttribute('aria-pressed', 'true'); btn.textContent = '■ Stop';
      rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop()); MOCK.rec = null; btn.setAttribute('aria-pressed', 'false'); btn.textContent = 'Transcribing…';
        const form = new FormData(); form.append('file', new Blob(chunks, { type: rec.mimeType || 'audio/webm' }), 'answer.webm');
        if (speechLang().whisper) form.append('language', speechLang().whisper);   // 9.9: Settings → Voice → language
        try { const r = await api('/transcribe', { method: 'POST', form, timeout: 180000 }); if (r.text) box.value = `${box.value ? `${box.value} ` : ''}${r.text}`; else toast('No speech was recognised. Try again a little closer to the microphone.', 6000); }
        catch (e) { toast(`Transcription failed: ${e.message}`, 7000); }
        btn.textContent = '🎤 Answer by voice';
      };
      rec.start(); setTimeout(() => { if (MOCK.rec === rec) rec.stop(); }, 180000);
      return;
    }
    if (!SR) { toast("This browser can't turn speech into text. Type your answer instead.", 6000); return; }
    if (!store.get('abhify.study.srNotice')) {
      if (!confirm("Speech recognition in the browser is done by the browser's maker (online). Your spoken answer is sent to them to be turned into text. Continue?")) return;
      store.set('abhify.study.srNotice', '1');
    }
    const r = new SR(); r.lang = speechLang().browser; r.continuous = true; r.interimResults = false;
    MOCK.rec = r; btn.setAttribute('aria-pressed', 'true'); btn.textContent = '■ Stop';
    r.onresult = (e) => { for (let k = e.resultIndex; k < e.results.length; k++) if (e.results[k].isFinal) box.value = `${box.value ? `${box.value} ` : ''}${e.results[k][0].transcript.trim()}`; };
    r.onerror = (e) => toast(srErrorMessage ? srErrorMessage(e.error) : 'Speech recognition stopped.', 6000);
    r.onend = () => { MOCK.rec = null; btn.setAttribute('aria-pressed', 'false'); btn.textContent = '🎤 Answer by voice'; };
    r.start();
  }

  /* ---------- resume tailoring (dev.2): only facts already in the resume; nothing stored ---------- */
  function renderResume() {
    $('#sv-resume').innerHTML = `<form class="card" id="s-resume-form"><h3>Tailor your resume to a job</h3>
        <p class="muted small">Your most relevant bullet points are rewritten for the job. A rewrite that adds a number or a skill that isn't in your resume is left out. Nothing is saved${remote() ? ' or sent online' : ' or sent anywhere'}.</p>
        <label class="field"><span>Job description</span><textarea class="input" id="s-tl-jd" rows="7" maxlength="20000" required placeholder="Paste the full job post"></textarea></label>
        <label class="field"><span>Your resume</span><textarea class="input" id="s-tl-cv" rows="8" maxlength="30000" required placeholder="Paste your resume text (one achievement per line)"></textarea></label>
        <button class="btn btn-primary btn-sm" type="submit">Tailor my bullets</button></form><div id="s-tl-out"></div>`;
  }
  function tailorHtml(r) {
    const ok = r.bullets.filter((b) => b.rewritten);
    return `<div class="card"><p class="small"><b>The job asks for:</b> ${r.job_skills.map((x) => `<span class="s-tag ${r.covered.includes(x) ? '' : 's-tag-soft'}">${esc(x)}${r.covered.includes(x) ? '' : ' (not in your resume)'}</span>`).join(' ')}</p>
        ${ok.length ? `<button type="button" class="btn btn-sm" data-s="tl-copy-all">Copy all ${ok.length} rewritten bullets</button>` : ''}</div>
      ${r.bullets.map((b, i) => `<div class="card s-tl"><p class="small muted">Original</p><p>${esc(b.original)}</p>
        ${b.rewritten ? `<p class="small muted">Rewritten</p><p class="s-tl-new" id="s-tl-${i}">${esc(b.rewritten)}</p><button type="button" class="link-btn" data-s="tl-copy" data-i="${i}">Copy</button>`
          : `<p class="small s-warn">${esc(b.rejected)}</p>`}</div>`).join('')}
      <p class="muted small">${esc(r.note)} Missing skills are listed so you can decide honestly how to cover them; never add experience you don't have.</p>`;
  }

  /* ---------- events (one delegated handler) ---------- */
  async function onClick(e) {
    const b = e.target.closest('[data-s], [data-sv]');
    if (!b || !$('#tab-study').contains(b)) return;
    if (b.dataset.sv) { go(b.dataset.sv); return; }
    const a = b.dataset.s;
    if (b.tagName === 'INPUT') return;                         // checkboxes are handled on change
    try {
      switch (a) {
        case 'today': case 'courses': case 'plan': case 'stories': case 'progress': case 'custom': case 'mcqs': go(a); break;
        case 'custom-new': editCourse(null); break;
        case 'custom-edit': editCourse(b.dataset.cid); break;
        case 'edit-course': stopTimer(); editCourse(S.cid); break;
        case 'custom-del':
          if (confirm(`Delete "${b.dataset.title}" with all its progress, saved lessons and flashcards? This can't be undone.`)) {
            await sApi(`/learn/courses/${encodeURIComponent(b.dataset.cid)}`, { method: 'DELETE' }); toast('Course deleted'); renderCustom();
          }
          break;
        case 'ce-add-mod': case 'ce-add-les': case 'ce-up': case 'ce-down': case 'ce-del': ceOp(a, b); break;
        case 'mcq-menu': loadMcqCourse(S.mcqCid); break;
        case 'mcq-start': startPractice({ moduleId: b.dataset.mid || null, weak: Boolean(b.dataset.weak), el: $('#s-mcq-body') }); break;
        case 'mod-test':
          if (S.view === 'mcqs') { startTest(b.dataset.mid, $('#s-mcq-body')); break; }
          if (S.view === 'lesson') { stopTimer(); await openCourse(S.cid); }
          S.tab = 'practice'; S.noAuto = true; renderCourse(); startTest(b.dataset.mid); break;
        case 'test-pick': testPick(b); break;
        case 'test-finish': finishTest(b); break;
        case 'rev-daily': if (S.view !== 'today') show('today'); openRevision('daily'); break;
        case 'rev-weekly': openRevision('weekly'); break;
        case 'flip': { b.querySelector('.s-flash-back')?.classList.remove('hidden'); b.querySelector('.s-flash-front span:last-child')?.remove(); $('#s-grade')?.classList.remove('hidden'); break; }
        case 'grade': {
          const R = S.revision, card = R.cards[R.i];
          await sApi(`/learn/cards/${encodeURIComponent(card.id)}`, { method: 'POST', body: { grade: b.dataset.grade } });
          if (b.dataset.grade !== 'again') R.right++;
          R.i++; renderRevisionStep(); break;
        }
        case 'rev-pick': {
          const R = S.revision, it = R.due[R.i - R.cards.length], q = it.question, k = +b.dataset.i, ok = k === q.answer;
          b.closest('.options').querySelectorAll('.option').forEach((o, j) => { o.disabled = true; if (j === q.answer) o.classList.add('correct'); else if (j === k) o.classList.add('wrong'); });
          $('#s-rev-why').innerHTML = `<p class="small"><b>${ok ? '✅ Correct.' : '❌ Not yet.'}</b> ${esc(q.explanation || '')}</p><button type="button" class="btn btn-sm" data-s="rev-next">Next</button>`;
          if (ok) R.right++;
          await sApi('/learn/mcq/answer', { method: 'POST', body: { skill: it.skill || 'General', question: q, correct: ok, course_id: it.course || null } });
          break;
        }
        case 'rev-next': S.revision.i++; renderRevisionStep(); break;
        case 'open-course': openCourse(b.dataset.cid, 'roadmap'); break;
        case 'add-track': { const c = await sApi('/learn/courses', { method: 'POST', body: { track: b.dataset.track } }); openCourse(c.id, 'roadmap'); break; }
        case 'save-prefs': savePrefs(); break;
        case 'cancel-prefs': renderCourse(); break;
        case 'edit-prefs': renderPrefs(); break;
        case 'build-ov': $('#sv-course').innerHTML = busyHtml('Building the course overview…');
          try { await sApi(`/learn/courses/${encodeURIComponent(S.cid)}/overview`, { method: 'POST', body: model() }); } catch (err) { toast(err.message, 6000); }
          openCourse(S.cid); break;
        case 'ctab': S.tab = b.dataset.tab; document.querySelectorAll('#sv-course [data-s="ctab"]').forEach((x) => x.setAttribute('aria-selected', String(x === b))); renderCourseTab(); break;
        case 'open-lesson': openLesson(b.dataset.lid); break;
        case 'back-course': stopTimer(); openCourse(S.cid); break;
        case 'regen': openLesson(S.lesson.lid, true); break;
        case 'lesson-done': {                       // 10.4 (P2): shown at once, saved, put back if saving fails
          const lesson = S.lesson.l, done = !lesson.done, cid = S.cid, lid = S.lesson.lid;
          const show = (v) => { lesson.done = v; b.textContent = v ? '✓ Lesson done' : 'Mark lesson done'; b.classList.toggle('btn-primary', !v); b.setAttribute('aria-pressed', String(v)); };
          if (await optimistic({ key: `lesson:${cid}:${lid}`, el: b, apply: () => show(done), revert: () => show(!done), failText: "Couldn't save the lesson",
            commit: () => sApi('/learn/lesson/done', { method: 'POST', body: { course_id: cid, lesson_id: lid, done } }) }) && done) toast('Lesson done. Nice work!');
          break;
        }
        case 'exercise-done': {
          const done = b.getAttribute('aria-pressed') !== 'true', cid = S.cid, lid = S.lesson.lid;
          const show = (v) => { b.textContent = v ? '✓ Exercise done' : 'I did the exercise'; b.setAttribute('aria-pressed', String(v)); };
          await optimistic({ key: `exercise:${cid}:${lid}`, el: b, apply: () => show(done), revert: () => show(!done), failText: "Couldn't save the exercise",
            commit: async () => { const c = await sApi(`/learn/courses/${encodeURIComponent(cid)}/exercise`, { method: 'POST', body: { course_id: cid, lesson_id: lid, done } }); if (S.cid === cid) S.detail.exercises = c.exercises; } });
          break;
        }
        case 'make-cards': {
          b.disabled = true; b.textContent = 'Making flashcards…';
          try { const r = await sApi(`/learn/courses/${encodeURIComponent(S.cid)}/cards`, { method: 'POST', body: { course_id: S.cid, lesson_id: S.lesson.lid, ...model() } }); toast(`${r.cards.length} flashcards added to today's revision`); b.textContent = '✓ Flashcards made'; } catch (err) { toast(err.message, 6000); b.disabled = false; b.textContent = 'Make flashcards'; }
          break;
        }
        case 'practice-mod': case 'practice-weak': {
          if (S.view === 'lesson') { stopTimer(); await openCourse(S.cid); }
          S.tab = 'practice'; renderCourse(); stopPractice();
          startPractice(a === 'practice-weak' ? { weak: true } : { moduleId: b.dataset.mid }); break;
        }
        case 'prac-retry': morePractice(true); break;
        case 'pick': pick(b.closest('.s-q'), +b.dataset.k); break;
        case 'make-capstone': {
          $('#s-course-body').innerHTML = busyHtml('Designing a capstone project for your goal…');
          try { S.detail.capstone = await sApi(`/learn/courses/${encodeURIComponent(S.cid)}/capstone`, { method: 'POST', body: model() }); } catch (err) { toast(err.message, 6000); }
          renderCapstone(); break;
        }
        case 'study-skill': studySkill(b.dataset.skill); break;
        case 'practise-skill': studySkill(b.dataset.skill, true); break;
        case 'plan-new': renderPlan(true); break;
        case 'plan-del': if (confirm('Delete this interview plan? Your course progress and stories stay.')) { await sApi('/learn/plan', { method: 'DELETE' }); renderPlan(); } break;
        case 'story-new': renderStories(''); break;
        case 'story-edit': renderStories(b.dataset.id); break;
        case 'story-coach': saveStory(true); break;
        case 'story-del': if (confirm('Delete this story?')) { await sApi(`/learn/stories/${encodeURIComponent($('#s-story-form').dataset.id)}`, { method: 'DELETE' }); renderStories(); } break;
        case 'export': {
          const data = await sApi('/learn/export');
          const a2 = document.createElement('a');
          a2.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], { type: 'application/json' }));
          a2.download = `abhify-study-${iso()}.json`; document.body.appendChild(a2); a2.click(); a2.remove();
          setTimeout(() => URL.revokeObjectURL(a2.href), 5000); toast('Study data exported'); break;
        }
        case 'import': $('#s-import-file').click(); break;
        case 'copies-remove': {
          if (!confirm(`Remove ${b.dataset.n} older ${b.dataset.n === '1' ? 'copy' : 'copies'} of your Study data? The newest 3 are kept, and your current Study data is not changed.`)) break;
          const r = await sApi('/learn/copies/remove', { method: 'POST' });
          toast(`Removed ${r.removed} older ${r.removed === 1 ? 'copy' : 'copies'}`); fillCopies(); break;
        }
        case 'copy-improved': if (await copyText(b.previousElementSibling.textContent)) toast('Copied'); break;
        case 'quality': {
          b.disabled = true; b.textContent = 'Checking (3 short prompts)…';
          try { await sApi('/learn/quality', { method: 'POST', body: { ...model(), model_label: modelLabel() } }); } catch (err) { toast(err.message, 6000); }
          renderQuality(); break;
        }
        case 'brain': renderBrain(); break;
        case 'report': openReport(); break;
        case 'print-report': document.body.classList.add('s-printing'); window.print(); setTimeout(() => document.body.classList.remove('s-printing'), 500); break;
        case 'mock': renderMock(); break;
        case 'mock-open': show('mock'); renderMock(b.dataset.id); break;
        case 'mock-del': if (confirm('Delete this interview and its transcript?')) { await sApi(`/learn/mock/${encodeURIComponent(b.dataset.id)}`, { method: 'DELETE' }); if (S.view === 'course') renderCourseInterview(); else renderMock(); } break;
        case 'job-check': (await import('./career-ui.js')).openSkills('jobs'); break;   // 9.8: the job check
        case 'cmock-back': stopMockTimer(); openCourse(b.dataset.cid, 'interview'); break;
        case 'mock-speak': speak(MOCK.s.questions[MOCK.i].question, 'study'); break;
        case 'mock-mic': mockMic(b); break;
        case 'mock-submit': {
          const a = $('#s-mock-a').value.trim(); if (!a) { toast('Say or type your answer first.'); break; }
          stopMockTimer();
          const sec = Math.round((Date.now() - MOCK.t0) / 1000);
          b.disabled = true; $('#s-mock-fb').innerHTML = busyHtml('Scoring your answer…');
          try {
            const r = await sApi(`/learn/mock/${encodeURIComponent(MOCK.s.id)}/answer`, { method: 'POST', body: { i: MOCK.i, answer: a, seconds: sec, ...model() } });
            MOCK.s.questions[MOCK.i] = { ...MOCK.s.questions[MOCK.i], answer: a, seconds: sec, feedback: r.feedback };
            $('#s-mock-fb').innerHTML = (r.feedback ? feedbackHtml(r.feedback) : `<p class="small s-warn">${esc(r.note)}</p>`) + outlineHtml(r.outline)
              + `<button type="button" class="btn btn-primary btn-sm" data-s="mock-next">${MOCK.i + 1 < MOCK.s.questions.length ? 'Next question' : 'See result'}</button>`;
          } catch (err) { $('#s-mock-fb').innerHTML = errHtml("Couldn't score the answer", err); b.disabled = false; }
          break;
        }
        case 'mock-skip': case 'mock-next':
          if (MOCK.i + 1 < MOCK.s.questions.length) { MOCK.i++; stopMockTimer(); mockQuestion(); } else mockSummary();
          break;
        case 'tl-copy': if (await copyText($(`#s-tl-${b.dataset.i}`).textContent)) toast('Copied'); break;
        case 'tl-copy-all': if (await copyText([...document.querySelectorAll('.s-tl-new')].map((x) => `• ${x.textContent}`).join('\n'))) toast('Copied'); break;
        default: break;
      }
    } catch (err) { toast(err.message || String(err), 6000); }
  }
  async function onChange(e) {
    const t = e.target;
    if (t.id === 's-notes-file') { notesFile(t); return; }
    try {
      if (t.dataset.s === 'plan-item') {
        const [day, index] = t.dataset.key.split(':').map(Number);
        await sApi('/learn/plan/item', { method: 'POST', body: { day, index, done: t.checked } });
      } else if (t.dataset.s === 'rev-reminder') {                   // 9.8: off by default
        await sApi('/learn/review/reminder', { method: 'PUT', body: { on: t.checked } });
        toast(t.checked ? 'You will get one notice a day when reviews are due.' : 'Review reminder off.');
      } else if (t.dataset.s === 'cap-step') {
        S.detail.capstone = await sApi(`/learn/courses/${encodeURIComponent(S.cid)}/capstone/step`, { method: 'POST', body: { index: +t.dataset.i, done: t.checked } });
      } else if (t.id === 's-import-file' && t.files?.[0]) {
        const body = JSON.parse(await t.files[0].text()); t.value = '';
        if (!confirm('Replace the Study data here with this file? Your current Study data is kept as a separate copy first.')) return;
        const r = await sApi('/learn/import', { method: 'POST', body });
        toast(`Imported ${r.courses} courses, ${r.stories} stories, ${r.cards} flashcards`); renderToday();
      } else if (t.id === 's-prac-scope') {
        const v = t.value, el = S.practice?.el || null; stopPractice(); startPractice({ ...(v === '__weak' ? { weak: true } : v ? { moduleId: v } : {}), el });
      } else if (t.id === 's-mcq-course') {
        S.mcqCid = t.value; loadMcqCourse(t.value);
      } else if (t.name === 's-target' || t.name === 's-level') {
        const custom = $(t.name === 's-target' ? '#s-target-custom' : '#s-level-custom');
        if (t.value === '__custom') custom.focus();
      }
    } catch (err) { t.checked = !t.checked; toast(err.message, 6000); }
  }
  async function onSubmit(e) {
    const f = e.target;
    if (!$('#tab-study').contains(f) || !f.id?.startsWith('s-')) return;
    e.preventDefault();
    if (f.id === 's-custom-form') createCustom($('#s-custom-topic').value.trim());
    if (f.id === 's-custom-ai-form') createCustom($('#s-custom-ai-topic').value.trim(), 'custom');
    if (f.id === 's-notes-form') createFromNotes();
    if (f.id === 's-ce-form') saveEditor(f.querySelector('button[type="submit"]'));
    if (f.id === 's-story-form') saveStory(false);
    if (f.id === 's-plan-form') {
      const btn = f.querySelector('button[type="submit"]'); btn.disabled = true;
      try {
        await sApi('/learn/plan', { method: 'POST', body: { jd: $('#s-jd').value, resume_text: $('#s-resume').value, interview_date: $('#s-date').value || null, minutes: +$('#s-pmin').value } });
        renderPlan();
      } catch (err) { toast(err.message, 7000); btn.disabled = false; }
    }
    if (f.id === 's-brain-form') {
      const body = { enabled: $('#s-brain-on').checked, memories: [...f.querySelectorAll('input[name="s-bm"]:checked')].map((x) => (remote() ? +x.value : x.value)),
        projects: [...f.querySelectorAll('input[name="s-bp"]:checked')].map((x) => x.value) };
      try { S.detail.brain = await sApi(`/learn/courses/${encodeURIComponent(S.cid)}/brain`, { method: 'PUT', body }); toast(body.enabled ? 'Personal context is on for this course' : 'Personal context is off'); openCourse(S.cid); } catch (err) { toast(err.message, 6000); }
    }
    if (f.id === 's-mock-form') {
      const btn = f.querySelector('button[type="submit"]'); btn.disabled = true; btn.textContent = 'Preparing questions…';
      try { MOCK.s = await sApi('/learn/mock', { method: 'POST', body: { count: +$('#s-mock-n').value, ...model() } }); MOCK.i = 0; mockQuestion(); }
      catch (err) { toast(err.message, 7000); btn.disabled = false; btn.textContent = 'Start interview'; }
    }
    if (f.id === 's-cmock-form') {                                // 9.8: written questions, ready at once
      const btn = f.querySelector('button[type="submit"]'); btn.disabled = true;
      try {
        MOCK.s = await sApi('/learn/mock', { method: 'POST', body: { course_id: S.cid, module_id: $('#s-cmock-scope').value || null, count: +$('#s-cmock-n').value } });
        MOCK.i = 0; show('mock'); mockQuestion();
      } catch (err) { toast(err.message, 7000); btn.disabled = false; }
    }
    if (f.id === 's-resume-form') {
      const out = $('#s-tl-out'); out.innerHTML = busyHtml('Rewriting your most relevant bullets…');
      try { out.innerHTML = tailorHtml(await sApi('/learn/resume/tailor', { method: 'POST', body: { jd: $('#s-tl-jd').value, resume_text: $('#s-tl-cv').value, ...model() } })); }
      catch (err) { out.innerHTML = errHtml("Couldn't tailor the resume", err); }
    }
    if (f.id === 's-tutor-form') {
      const q = $('#s-tutor-q').value.trim(); if (!q) return;
      const out = $('#s-tutor-out'), item = document.createElement('div');
      item.className = 's-tutor-a'; item.innerHTML = `<p class="small"><b>You:</b> ${esc(q)}</p>${busyHtml('Thinking…')}`;
      out.prepend(item); $('#s-tutor-q').value = '';
      try { const r = await sApi(`/learn/courses/${encodeURIComponent(S.cid)}/tutor`, { method: 'POST', body: { lesson_id: S.lesson.lid, question: q, ...model() } }); item.innerHTML = `<p class="small"><b>You:</b> ${esc(q)}</p><div class="md">${md(r.answer)}</div>`; } catch (err) { item.innerHTML = `<p class="small"><b>You:</b> ${esc(q)}</p>${stateHtml('error', "The tutor couldn't answer", err.message, true)}`; }
    }
  }
  function onKey(e) {
    if (editorKey(e)) return;
    const b = e.target.closest?.('[data-s="flip"]');
    if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); b.click(); }
  }

  function bind() {
    const root = $('#tab-study'); if (!root) return;
    root.addEventListener('click', onClick);
    root.addEventListener('change', onChange);
    root.addEventListener('submit', onSubmit);
    root.addEventListener('keydown', onKey);
    root.addEventListener('input', onInput);                     // Custom tab: the course editor keeps what you type
    root.addEventListener('paste', onPaste);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind); else bind();
  window.abhifyStudy = { sApi, remote, go };                  // for tests and the Home "Practise" shortcut
})();
