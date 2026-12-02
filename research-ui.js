/* 7.7 Knowledge & Research Intelligence: research notebooks.
   A notebook: a question, sources you pin from your own material, your notes, and a short brief the LOCAL model drafts from
   the pinned sources only. Every claim must cite a pinned source ([S1]); uncited claims and citations to sources that don't
   exist are shown (research-core.js check). Freshness of each source is shown in words; a missing date is never guessed.
   Windows: the local backend (/research/*; search = the existing local search, each kind behind its own permission;
   briefs = local Ollama only). Web app: this browser only (search over this browser's chats, memories, lessons and STAR
   stories, behind the same permissions; briefs = the on-device model). Nothing is sent online.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, store, stateHtml, md, PLATFORM, consentMod,
   onDevice, state, checkDevice, setupDevice). Loaded on first use. */
import * as rc from './research-core.js';
import * as hc from './hub-core.js';

const KEY = 'abhify.notebooks.v1';
const offsetMin = () => -new Date().getTimezoneOffset();
const todayDay = () => hc.today(Date.now(), offsetMin());
const rid = (p) => p + (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)).replace(/-/g, '').slice(0, 10);
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));

/* ---------- the Web app's local store ---------- */
const local = {
  data() { const d = store.json(KEY, null); return d && Array.isArray(d.notebooks) ? d : { schema: 1, notebooks: [] }; },
  save(d) { store.setJson(KEY, d); },
  view(nb) { const t = todayDay(); return { ...nb, pins: (nb.pins || []).map((p, i) => ({ ...p, n: i + 1, freshness: rc.freshness(p.day, t) })) }; },
  list() { return { notebooks: this.data().notebooks.map((n) => ({ id: n.id, title: n.title, question: n.question || '', sources: (n.pins || []).length, has_brief: !!n.brief, updated_at: n.updated_at })) }; },
  get(id) { const nb = this.data().notebooks.find((n) => n.id === id); if (!nb) throw new Error('Notebook not found'); return this.view(nb); },
  saveNb(body, id = null) {
    const d = this.data(), now = Date.now(), keep = {};
    for (const k of ['title', 'question', 'notes']) if (body[k] !== undefined) keep[k] = body[k];
    let nb;
    if (id) { const old = d.notebooks.find((n) => n.id === id); if (!old) throw new Error('Notebook not found'); nb = rc.validateNotebook({ ...old, ...keep, updated_at: now }); d.notebooks = d.notebooks.map((n) => (n.id === id ? nb : n)); }
    else { if (d.notebooks.length >= rc.MAX_NOTEBOOKS) throw new Error(`You can keep up to ${rc.MAX_NOTEBOOKS} notebooks.`); nb = rc.validateNotebook({ pins: [], brief: null, ...keep, id: rid('n-'), created_at: now, updated_at: now }); d.notebooks.push(nb); }
    this.save(d); return this.view(nb);
  },
  remove(id) { const d = this.data(), n = d.notebooks.length; d.notebooks = d.notebooks.filter((x) => x.id !== id); this.save(d); return n !== d.notebooks.length; },
  update(id, fn) { const d = this.data(), nb = d.notebooks.find((n) => n.id === id); if (!nb) throw new Error('Notebook not found'); fn(nb); nb.updated_at = Date.now(); this.save(d); return this.view(nb); },
  pin(id, src) { return this.update(id, (nb) => { nb.pins = rc.addPin(nb.pins || [], src).pins; }); },
  unpin(id, i) { return this.update(id, (nb) => { if (!(i >= 0 && i < (nb.pins || []).length)) throw new Error('No such source.'); nb.pins.splice(i, 1); if (nb.brief) nb.brief.stale = true; }); },
  async search(q) {                                  // this browser's own material, behind the same permissions as search
    const cm = await consentMod();
    if (!cm.allows('search.semantic.local')) return { allowed: false, results: [], message: 'Searching your material is off. Turn on "Search my chats, memories and Study" in Settings → Privacy Center.' };
    const words = q.toLowerCase().match(/[a-z0-9]{2,}/g) || [];
    if (!words.length) return { allowed: true, results: [] };
    const score = (t) => { const s = String(t || '').toLowerCase(); return words.filter((w) => s.includes(w)).length / words.length; };
    const od = await onDevice(), out = [];
    for (const m of (await od.local.allMessages()) || []) { const s = score(m.content); if (s > 0) out.push({ kind: 'conversation', ref: String(m.id ?? `${m.conversation_id}:${m.created_at}`), title: m.role === 'user' ? 'You said' : 'Abhi said', excerpt: m.content, day: m.created_at ? hc.today(m.created_at, offsetMin()) : null, s }); }
    if (cm.allows('assistant.memories.local')) for (const m of (await od.local.memories()) || []) {
      if (m.expires_at && m.expires_at < Date.now()) continue;
      const s = score(m.content); if (s > 0) out.push({ kind: 'memory', ref: String(m.id), title: `Memory (${m.category || 'general'})`, excerpt: m.content, day: m.created_at ? hc.today(m.created_at, offsetMin()) : null, s });
    }
    try {
      const sd = JSON.parse(localStorage.getItem('abhify.study.v1') || '{}');
      for (const [k, e] of Object.entries(sd.lessons || {})) { const s = score(`${e.title} ${e.markdown}`); if (s > 0) out.push({ kind: 'lesson', ref: k, title: e.title || 'Lesson', excerpt: e.markdown, day: e.at ? hc.today(e.at, offsetMin()) : null, s }); }
      for (const st of sd.stories || []) { const body = `${st.situation || ''} ${st.task || ''} ${st.action || ''} ${st.result || ''}`; const s = score(`${st.title} ${body}`); if (s > 0) out.push({ kind: 'story', ref: st.id, title: st.title || 'Story', excerpt: body, day: null, s }); }
    } catch { /* no Study data */ }
    return { allowed: true, method: 'keyword', results: out.sort((a, b) => b.s - a.s).slice(0, 12).map(({ s, ...r }) => ({ ...r, excerpt: String(r.excerpt || '').slice(0, rc.MAX_EXCERPT) })) };
  },
  async draft(id) {
    const nb = this.get(id);
    if (!nb.pins.length) throw new Error('Pin at least one source first.');
    if (!String(nb.question || '').trim()) throw new Error('Write the question first.');
    const d = state.device;
    if (!d.support) await checkDevice();
    if (!d.support?.ok) throw new Error(d.support?.reason || "This device can't run the AI itself.");
    if (!d.ready && !(await setupDevice())) throw new Error(d.error || "The on-device AI isn't set up yet.");
    const od = await onDevice();
    const text = String(await od.chat([{ role: 'system', content: 'You write short, factual research briefs that cite their sources.' },
      { role: 'user', content: rc.prompt(nb.question, nb.pins, nb.notes || '') }], { maxTokens: 700 }) || '').trim();
    if (!text) throw new Error('The on-device model returned an empty brief. Try again.');
    const brief = { text: text.slice(0, 6000), at: Date.now(), check: rc.check(text, nb.pins.length), stale: false, sources: nb.pins.length };
    return this.update(id, (x) => { x.brief = brief; });
  },
};

const R = {
  list: () => (web() ? local.list() : api('/research/notebooks')),
  get: (id) => (web() ? local.get(id) : api(`/research/notebooks/${encodeURIComponent(id)}`)),
  save: (body, id) => (web() ? local.saveNb(body, id) : api(id ? `/research/notebooks/${encodeURIComponent(id)}` : '/research/notebooks', { method: id ? 'PATCH' : 'POST', body })),
  remove: (id) => (web() ? local.remove(id) : api(`/research/notebooks/${encodeURIComponent(id)}`, { method: 'DELETE' })),
  pin: (id, src) => (web() ? local.pin(id, src) : api(`/research/notebooks/${encodeURIComponent(id)}/pins`, { method: 'POST', body: src })),
  unpin: (id, i) => (web() ? local.unpin(id, i) : api(`/research/notebooks/${encodeURIComponent(id)}/pins/${i}`, { method: 'DELETE' })),
  search: (q) => (web() ? local.search(q) : api(`/research/search?q=${encodeURIComponent(q)}`, { timeout: 30000 })),
  draft: (id) => (web() ? local.draft(id) : api(`/research/notebooks/${encodeURIComponent(id)}/draft${state.chatModel ? `?model=${encodeURIComponent(state.chatModel)}` : ''}`, { method: 'POST', timeout: 600000 })),
};

/* ---------- views ---------- */
let CUR = null, FOUND = [];
const KIND_ICON = { document: '📄', memory: '🧠', lesson: '📘', story: '⭐', conversation: '💬', project: '📁', note: '📝' };

function briefView(nb) {
  const b = nb.brief; if (!b) return '<p class="muted small">No brief yet. Pin sources, write the question, then draft one.</p>';
  const c = b.check;
  const sents = rc.sentences(b.text);
  const html = sents.map((s, i) => `<span class="${c.uncited.includes(i) ? 'uncited' : ''}">${esc(s)}</span>`).join(' ');
  return `<div class="card brief-card"><div class="card-head"><b>Brief</b><span class="tag">${c.ok ? 'every claim cited' : `${c.coverage}% of claims cited`}</span></div>
    ${b.stale ? '<p class="small" role="alert">Sources changed since this brief was written; the numbers may no longer match. Draft it again.</p>' : ''}
    <p class="brief-text">${html}</p>
    ${c.uncited.length ? `<p class="small">⚠ ${c.uncited.length} claim${c.uncited.length === 1 ? '' : 's'} without a citation (underlined): check them yourself.</p>` : ''}
    ${c.invalid.length ? `<p class="small" role="alert">⚠ Cites sources that don't exist: ${c.invalid.map((n) => `S${n}`).join(', ')}.</p>` : ''}
    ${c.unused.length ? `<p class="muted small">Not used: ${c.unused.map((n) => `S${n}`).join(', ')}</p>` : ''}
    <p class="muted small">Drafted ${esc(new Date(b.at).toLocaleString())} by the ${web() ? 'on-device' : 'local'} model from the pinned sources only. AI can still be wrong.</p></div>`;
}

function notebookView(nb) {
  return `<div class="row-tight"><button class="btn btn-ghost btn-sm" id="nbBack">← All notebooks</button><button class="btn btn-ghost btn-sm" id="nbDelete">Delete notebook</button></div>
    <label class="field">Title<input class="input" id="nbTitle" maxlength="120" value="${esc(nb.title)}"></label>
    <label class="field">Question<textarea class="input" id="nbQuestion" rows="2" maxlength="500">${esc(nb.question || '')}</textarea></label>
    <section aria-label="Sources"><h3 class="set-h">Sources (${nb.pins.length} of ${rc.MAX_PINS})</h3>
      ${nb.pins.length ? `<ol class="list nb-pins">${nb.pins.map((p, i) => `<li class="card"><div class="card-head"><b>[S${p.n}] ${KIND_ICON[p.kind] || ''} ${esc(p.title)}</b><button class="btn btn-ghost btn-sm" data-unpin="${i}" aria-label="Remove source S${p.n}">Remove</button></div>
        <p class="muted small">${esc(rc.KIND_TEXT[p.kind] || p.kind)} · ${esc(p.freshness)}</p><p class="small">${esc(String(p.excerpt || '').slice(0, 300))}${String(p.excerpt || '').length > 300 ? '…' : ''}</p></li>`).join('')}</ol>`
        : '<p class="muted small">No sources yet. Search your material below and pin what answers the question.</p>'}
      <div class="row-tight"><input class="input" id="nbSearch" placeholder="Search your ${web() ? 'chats, memories, lessons and stories' : 'documents, chats, memories, lessons and projects'}" aria-label="Search your material"><button class="btn btn-ghost btn-sm" id="nbFind">Search</button></div>
      <div id="nbFound" aria-live="polite"></div></section>
    <label class="field">Notes (yours, not a source)<textarea class="input" id="nbNotes" rows="3" maxlength="10000">${esc(nb.notes || '')}</textarea></label>
    <div class="row-tight"><button class="btn btn-ghost btn-sm" id="nbSave">Save</button><button class="btn btn-primary btn-sm" id="nbDraft" ${nb.pins.length ? '' : 'disabled'}>Draft a brief</button></div>
    <div id="nbBrief">${briefView(nb)}</div>`;
}

function foundView(r) {
  if (r.allowed === false) return stateHtml('empty', 'Search is off', r.message || 'Turn it on in Settings → Privacy Center.', true);
  if (!r.results.length) return '<p class="muted small">Nothing found.</p>';
  return `${r.method === 'keyword' ? '<p class="muted small">Matched by words.</p>' : ''}<div class="list">${r.results.map((x, i) => `<div class="row-tight"><span class="small">${KIND_ICON[x.kind] || ''} <b>${esc(x.title)}</b> · ${esc(String(x.excerpt || '').slice(0, 140))}</span><button class="btn btn-ghost btn-sm" data-pin="${i}" aria-label="Pin ${esc(x.title)}">Pin</button></div>`).join('')}</div>`;
}

async function listView() {
  const box = $('#researchBody');
  let r; try { r = await R.list(); } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load notebooks", errText(e)); return; }
  box.innerHTML = `<div class="card-head"><p class="small">${r.notebooks.length} notebook${r.notebooks.length === 1 ? '' : 's'}</p><button class="btn btn-ghost btn-sm" id="nbNew">New notebook</button></div>
    ${r.notebooks.length ? `<div class="list">${r.notebooks.map((n) => `<button type="button" class="card nb-open" data-open="${esc(n.id)}"><b>${esc(n.title)}</b><span class="muted small">${esc(n.question || 'No question yet')} · ${n.sources} source${n.sources === 1 ? '' : 's'}${n.has_brief ? ' · brief' : ''}</span></button>`).join('')}</div>`
      : stateHtml('empty', 'No notebooks yet', 'A notebook collects sources from your own material for one question, and drafts a cited brief with the local AI.', true)}`;
}

async function show(id) {
  const box = $('#researchBody');
  try { CUR = await R.get(id); } catch (e) { toast(errText(e)); CUR = null; listView(); return; }
  box.innerHTML = notebookView(CUR);
}

const fields = () => ({ title: $('#nbTitle').value, question: $('#nbQuestion').value, notes: $('#nbNotes').value });
function click(ev) {
  const b = ev.target.closest('button'); if (!b) return;
  const fail = (e) => toast(errText(e));
  if (b.id === 'nbNew') { const t = prompt('Notebook title'); if (t && t.trim()) Promise.resolve(R.save({ title: t })).then((nb) => show(nb.id)).catch(fail); return; }
  if (b.dataset.open) { show(b.dataset.open); return; }
  if (!CUR) return;
  if (b.id === 'nbBack') { CUR = null; listView(); return; }
  if (b.id === 'nbDelete') { if (confirm(`Delete this notebook? Its sources stay where they are.\n\n${CUR.title}`)) Promise.resolve(R.remove(CUR.id)).then(() => { CUR = null; listView(); }).catch(fail); return; }
  if (b.id === 'nbSave') { Promise.resolve(R.save(fields(), CUR.id)).then((nb) => { CUR = nb; toast('Saved'); }).catch(fail); return; }
  if (b.id === 'nbFind') {
    const q = $('#nbSearch').value.trim(); if (q.length < 2) return;
    $('#nbFound').innerHTML = skeleton(2);
    Promise.resolve(R.search(q)).then((r) => { FOUND = r.results || []; $('#nbFound').innerHTML = foundView(r); }).catch((e) => { $('#nbFound').innerHTML = stateHtml('error', "Couldn't search", errText(e), true); });
    return;
  }
  if (b.dataset.pin) {
    const x = FOUND[+b.dataset.pin]; if (!x) return;
    Promise.resolve(R.save(fields(), CUR.id)).then(() => R.pin(CUR.id, { kind: x.kind, ref: x.ref, title: x.title, excerpt: x.excerpt, day: x.day ?? null }))
      .then((nb) => { CUR = nb; $('#researchBody').innerHTML = notebookView(nb); }).catch(fail);
    return;
  }
  if (b.dataset.unpin) { Promise.resolve(R.unpin(CUR.id, +b.dataset.unpin)).then((nb) => { CUR = nb; $('#researchBody').innerHTML = notebookView(nb); }).catch(fail); return; }
  if (b.id === 'nbDraft') {
    b.disabled = true; $('#nbBrief').innerHTML = `<p class="muted small" role="status">Drafting with the ${web() ? 'on-device' : 'local'} model… this can take a minute.</p>`;
    Promise.resolve(R.save(fields(), CUR.id)).then(() => R.draft(CUR.id)).then((nb) => { CUR = nb; $('#nbBrief').innerHTML = briefView(nb); })
      .catch((e) => { $('#nbBrief').innerHTML = stateHtml('error', "Couldn't draft the brief", errText(e), true); }).finally(() => { b.disabled = false; });
  }
}

let wired = false;
export async function openResearch() {
  closePages(); openSheet('researchSheet');
  if (!wired) {
    wired = true;
    $('#researchBody').addEventListener('click', click);
    $('#researchBody').addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.id === 'nbSearch') { e.preventDefault(); $('#nbFind').click(); } });
    $('#researchClose').addEventListener('click', () => closeSheet('researchSheet'));
  }
  $('#researchWhere').textContent = web() ? 'Notebooks stay in this browser; briefs use the on-device model.' : 'Notebooks stay on this computer; briefs use your local model only.';
  if (CUR) show(CUR.id); else listView();
}

/* Test hooks (the Node harness): the Web app's local store only. */
export const _local = local;
