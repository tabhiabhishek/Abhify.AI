/* 9.9 dev.3: Transcripts. Saved transcripts (text and times only, never audio) with sections, search with times,
   .srt / .vtt / .md export, "Ask about it in chat" and, on Windows, "Add to Knowledge".
   - Windows app: the library on this computer (/transcripts), filled by "Save to Transcripts" after a transcription
     and by importing subtitle or transcript files.
   - Web app: the library in this browser (localStorage), filled by importing .srt / .vtt / .txt / .md files (D8: the
     Web app doesn't transcribe audio itself).
   Both need the Privacy Center switch "Keep transcripts you save" (media.transcripts.local, undecided until chosen).
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, store, stateHtml, PLATFORM, consentMod,
   newChat, switchTab, uploadKnowledge). */
import * as mc from './media-core.js';

const CELL = 'media.transcripts.local';
const KEY = 'abhify.transcripts.v1';
const WEB_MAX_ITEMS = 50, WEB_MAX_CHARS = 3_000_000, IMPORT_MAX = 5 * 1024 * 1024, SHOW_MAX = 3000;
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));
const NOT_ALLOWED = 'Keeping transcripts is off. Turn on "Keep transcripts you save" (Privacy Center → Audio and video) to keep them.';

/** The record's file base name: no characters Windows forbids, at most 80 characters. */
export function baseName(name) { return String(name || '').replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80) || 'transcript'; }

/** Readable Markdown, the same layout as the Windows app's export (it imports back as timed text). */
export function markdown(rec) {
  const segs = rec.segments || [];
  if (!rec.timed) return `# Transcript: ${rec.name}\n\n${segs.map((s) => s.text).join('\n\n')}\n`;
  const secs = mc.sections(segs), scenes = rec.scenes || [];
  const head = `# Transcript: ${rec.name}\n\n_Length ${mc.clock(rec.duration || 0)} · language ${rec.language || 'unknown'}_\n\n`;
  const outline = secs.length > 1 ? `_Sections: ${secs.map((s) => `${s.time} ${s.title}`).join(' · ')}_\n\n` : '';
  const sc = scenes.length ? `_Scenes: ${scenes.map((x) => `${mc.clock(x.start)}${x.text ? ` ${x.text}` : ''}`).join(' · ')}_\n\n` : '';
  return `${head}${outline}${sc}${segs.map((s) => `[${mc.clock(s.start)}] ${s.text}`).join('\n')}\n`;
}

/** A record from an imported file's text (pure; tested): null when there is no text. */
export function fromText(name, text, now = Date.now()) {
  const t = mc.parseTranscript(text);
  if (!t.segments.length) return null;
  const segs = t.timed ? t.segments : t.segments.map((s) => ({ ...s, start: 0, end: 0 }));
  return { schema: 1, id: (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + now).replace(/-/g, '').slice(0, 32),
    name: String(name || '').replace(/\.[^.]+$/, '').replace(/\s+/g, ' ').trim().slice(0, 200) || 'Transcript',
    source: 'import', format: t.format, timed: t.timed, language: null,
    duration: t.timed ? Math.max(...segs.map((s) => s.end)) : 0, created: now, segments: segs, scenes: [] };
}

function summary(r) {
  return { id: r.id, name: r.name, source: r.source, format: r.format, timed: !!r.timed, language: r.language, duration: r.duration,
    created: r.created, segments: (r.segments || []).length, scenes: (r.scenes || []).length,
    preview: (r.segments || []).slice(0, 3).map((s) => s.text).join(' ').slice(0, 160) };
}

/* ---------- where transcripts live ---------- */
const local = {
  data() { const d = store.json(KEY, null); return d && Array.isArray(d.items) ? d : { schema: 1, items: [] }; },
  save(d) {
    if (JSON.stringify(d).length > WEB_MAX_CHARS) throw new Error('Transcripts in this browser are full. Delete some you no longer need first.');
    store.setJson(KEY, d);
  },
  async allowed() { try { return (await consentMod()).allows(CELL); } catch { return false; } },
  async allow() { (await consentMod()).setGrant(CELL, true); },
  async list() { return { allowed: await this.allowed(), items: this.data().items.map(summary).sort((a, b) => b.created - a.created) }; },
  async get(id) { const r = this.data().items.find((x) => x.id === id); if (!r) throw new Error('No such transcript.'); return r; },
  async importFile(file) {
    if (!(await this.allowed())) throw new Error(NOT_ALLOWED);
    const rec = fromText(file.name, await file.text());
    if (!rec) throw new Error('No text was found in this file.');
    const d = this.data();
    if (d.items.length >= WEB_MAX_ITEMS) throw new Error(`Transcripts in this browser holds at most ${WEB_MAX_ITEMS}. Delete some first.`);
    d.items.push(rec); this.save(d); return summary(rec);
  },
  async rename(id, name) { const d = this.data(), r = d.items.find((x) => x.id === id); if (!r) throw new Error('No such transcript.'); r.name = name.replace(/\s+/g, ' ').trim().slice(0, 200) || r.name; this.save(d); return summary(r); },
  async remove(id) { const d = this.data(); d.items = d.items.filter((x) => x.id !== id); this.save(d); },
};
const remote = {
  async list() { return api('/transcripts'); },
  async allow() { await api('/privacy/consent', { method: 'PUT', body: { cell: CELL, value: true } }); },
  async get(id) { return api(`/transcripts/${encodeURIComponent(id)}`); },
  async importFile(file) { const form = new FormData(); form.append('file', file, file.name); return api('/transcripts/import', { method: 'POST', form, timeout: 60000 }); },
  async rename(id, name) { return api(`/transcripts/${encodeURIComponent(id)}`, { method: 'PUT', body: { name } }); },
  async remove(id) { return api(`/transcripts/${encodeURIComponent(id)}?confirm=true`, { method: 'DELETE' }); },
};
const lib = () => (web() ? local : remote);

/* ---------- the page ---------- */
let current = null, bound = false;

export async function openTranscripts(id = null, at = null) {
  if (!bound) bind();
  closePages(); openSheet('transcriptsSheet');
  $('#trIntro').textContent = web()
    ? 'Add a subtitle or transcript file (.srt, .vtt, .txt or .md). It is kept in this browser only, as text and times. This app doesn\'t record or transcribe audio itself.'
    : 'Transcripts you save after "Transcribe audio or video", or add from a subtitle or transcript file. Only text and times are kept on this computer, never the audio.';
  $('#trTranscribe')?.classList.toggle('hidden', web());
  await renderList();
  if (id) await show(id, at);
}

/** 9.9 dev.4 (Web search, behind search.transcripts.local): matching lines in this browser's transcripts, cited with their time. */
export function searchLocal(q, limit = 6) {
  const out = [];
  for (const r of local.data().items) {
    for (const h of mc.search(r.segments || [], q, limit)) {
      out.push({ kind: 'transcript', ref: r.timed ? `${r.id}@${Math.trunc(h.start)}` : r.id, start: r.timed ? h.start : null,
        title: mc.cite({ name: r.name, kind: 'transcript', start: r.timed ? h.start : null }), preview: h.text.slice(0, 160) });
      if (out.length >= limit) return out;
    }
  }
  return out;
}

/** Windows: called after a transcription ("Save to Transcripts"). Returns the saved summary, or null when not allowed. */
export async function saveResult(r) {
  try {
    const s = await api('/transcripts', { method: 'POST', body: { name: r.name, segments: r.segments, language: r.language, duration: r.duration, scenes: r.scenes || null } });
    toast('Saved to Transcripts'); return s;
  } catch (e) {
    if (e.status === 403) { await openTranscripts(); toast(NOT_ALLOWED, 8000); return null; }
    toast(errText(e)); return null;
  }
}

function permHtml() {
  return `<div class="card"><p class="small"><b>Keep transcripts?</b> Transcripts you save or add stay ${web() ? 'in this browser' : 'on this computer'} as text and times (never audio), until you delete them. You can change this any time in the Privacy Center (Audio and video).</p>
    <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-tr="allow">Allow</button><button type="button" class="btn btn-ghost btn-sm" data-tr="deny">Not now</button></div></div>`;
}

async function renderList() {
  const box = $('#trList'), perm = $('#trPerm');
  box.innerHTML = stateHtml('loading', 'Loading transcripts…', '', true);
  try {
    const { allowed, items } = await lib().list();
    perm.innerHTML = allowed ? '' : permHtml();
    box.innerHTML = items.length ? items.map((t) => `<div class="list-item" data-tid="${esc(t.id)}"><div class="text"><b>${esc(t.name)}</b>
        <div class="meta">${t.timed ? esc(mc.clock(t.duration || 0)) : 'no times'} · ${t.segments} line${t.segments === 1 ? '' : 's'}${t.scenes ? ` · ${t.scenes} scenes` : ''} · ${t.source === 'import' ? `added from .${esc(t.format === 'timed_text' ? 'txt' : t.format === 'text' ? 'txt' : t.format)}` : 'transcribed here'} · ${new Date(t.created).toLocaleDateString()}</div>
        <div class="meta">${esc(t.preview)}</div></div><span class="actions"><button type="button" class="btn btn-ghost btn-sm" data-tr="open">Open</button></span></div>`).join('')
      : `<p class="muted small">No transcripts yet.${allowed ? '' : ' Allow keeping transcripts first.'}</p>`;
  } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load transcripts", errText(e)); }
}

async function show(id, at = null) {
  const view = $('#trView');
  try { current = await lib().get(id); } catch (e) { toast(errText(e)); return; }
  const r = current, segs = r.segments || [], secs = r.timed ? mc.sections(segs) : [];
  view.innerHTML = `<div class="card"><div class="task-top"><h3>${esc(r.name)}</h3></div>
    <p class="muted small">${r.timed ? `Length ${esc(mc.clock(r.duration || 0))} · ` : 'No times in this file · '}${segs.length} lines${r.language ? ` · language ${esc(r.language)}` : ''}</p>
    ${secs.length > 1 ? `<h4 class="set-h">Sections</h4><div class="chips">${secs.map((s) => `<button type="button" class="chip" data-tr="jump" data-i="${s.first}">${esc(s.time)} ${esc(s.title)}</button>`).join('')}</div>` : ''}
    ${(r.scenes || []).length ? `<h4 class="set-h">Scenes</h4><div class="chips">${r.scenes.map((x) => `<span class="chip">${esc(mc.clock(x.start))}${x.text ? ` ${esc(x.text)}` : ''}</span>`).join('')}</div>` : ''}
    <label class="field">Search this transcript<input class="input" id="trQ" maxlength="200" placeholder='Words, or a "quoted phrase"'></label>
    <div id="trHits" aria-live="polite"></div>
    <div class="row-tight">
      ${r.timed ? '<button type="button" class="btn btn-ghost btn-sm" data-tr="srt">Export .srt</button><button type="button" class="btn btn-ghost btn-sm" data-tr="vtt">Export .vtt</button>' : ''}
      <button type="button" class="btn btn-ghost btn-sm" data-tr="md">Export .md</button>
      <button type="button" class="btn btn-ghost btn-sm" data-tr="ask">Ask about it in chat</button>
      ${web() ? '' : '<button type="button" class="btn btn-ghost btn-sm" data-tr="knowledge">Add to Knowledge</button>'}
      <button type="button" class="btn btn-ghost btn-sm" data-tr="rename">Rename</button>
      <button type="button" class="btn btn-ghost btn-sm" data-tr="delete">Delete</button></div>
    <div class="tr-lines">${segs.slice(0, SHOW_MAX).map((s, i) => `<p class="small" id="tr-seg-${i}">${r.timed ? `<b>${esc(mc.clock(s.start))}</b> ` : ''}${esc(s.text)}</p>`).join('')}
    ${segs.length > SHOW_MAX ? `<p class="muted small">Showing the first ${SHOW_MAX} lines; search and export cover all ${segs.length}.</p>` : ''}</div></div>`;
  view.scrollIntoView({ block: 'start' });
  if (!web()) {                                                       // 10.0 dev.4: the Related panel (the Graph's links of this transcript)
    view.querySelector('.card')?.insertAdjacentHTML('beforeend', '<h4 class="set-h">Related</h4><div id="trRelated"></div>');
    import('./related-ui.js').then((m) => m.fill(document.getElementById('trRelated'), `transcript:${r.id}`)).catch(() => {});
  }
  if (at !== null && at !== undefined && r.timed) {                 // opened from search or a citation: go to that time
    let i = 0; segs.forEach((sg, k) => { if (sg.start <= at + 0.01) i = k; }); jump(i);
  }
}

function jump(i) {
  const el = $(`#tr-seg-${i}`); if (!el) { toast('That line is past the part shown here; export to see it all.'); return; }
  el.scrollIntoView({ block: 'center' }); el.classList.add('hl'); setTimeout(() => el.classList.remove('hl'), 2000);
}

function download(name, type, text) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  Object.assign(document.createElement('a'), { href: url, download: name }).click(); setTimeout(() => URL.revokeObjectURL(url), 2000);
}

async function act(e) {
  const b = e.target.closest('[data-tr]'); if (!b) return;
  const a = b.dataset.tr, row = b.closest('[data-tid]');
  try {
    if (a === 'allow') { await lib().allow(); toast('✅ Transcripts you save are kept now.'); renderList(); return; }
    if (a === 'deny') { $('#trPerm').innerHTML = ''; return; }
    if (a === 'open' && row) { show(row.dataset.tid); return; }
    const r = current; if (!r) return;
    const base = baseName(r.name);
    if (a === 'jump') jump(+b.dataset.i);
    if (a === 'srt') download(`${base}.srt`, 'application/x-subrip', mc.toSrt(r.segments));
    if (a === 'vtt') download(`${base}.vtt`, 'text/vtt', mc.toVtt(r.segments));
    if (a === 'md') download(`${base} (transcript).md`, 'text/markdown', markdown(r));
    if (a === 'knowledge') {
      if (!confirm('Add this transcript to Knowledge? Answers can then quote it with its times (not your personal memory).')) return;
      uploadKnowledge(new File([markdown(r)], `${base} (transcript).md`, { type: 'text/markdown' }));
    }
    if (a === 'ask') {
      closeSheet('transcriptsSheet'); newChat(); switchTab('chat');
      const box = $('#chatText'), body = markdown(r).split('\n').slice(r.timed ? 2 : 2).join('\n').slice(0, 12000);
      box.value = `Summarize this transcript of "${r.name}", list the key points with their times, and any action items:\n\n${body}`;
      window.abhifyMediaText = { kind: 'transcript', text: body };          // 10.4.0-dev.2 (H3): private, kept on this computer
      box.dispatchEvent(new Event('input')); box.focus();
    }
    if (a === 'rename') { const n = prompt('New name', r.name); if (n && n.trim()) { await lib().rename(r.id, n.trim()); await renderList(); show(r.id); } }
    if (a === 'delete') {
      if (!confirm(`Delete "${r.name}" from Transcripts? ${web() ? '' : 'Anything you added to Knowledge stays there.'}`)) return;
      await lib().remove(r.id); current = null; $('#trView').innerHTML = ''; renderList(); toast('Deleted');
    }
  } catch (err) { toast(errText(err)); }
}

function search() {
  const r = current, q = $('#trQ')?.value || '', box = $('#trHits'); if (!r || !box) return;
  if (!q.trim()) { box.innerHTML = ''; return; }
  const hits = mc.search(r.segments, q);
  box.innerHTML = hits.length ? `<p class="muted small">${hits.length === mc.SEARCH_LIMIT ? `First ${hits.length}` : hits.length} match${hits.length === 1 ? '' : 'es'}</p>`
    + hits.map((h) => `<button type="button" class="list-item small" data-tr="jump" data-i="${h.index}">${r.timed ? `<b>${esc(h.time)}</b> ` : ''}${esc(h.text.slice(0, 200))}</button>`).join('')
    : '<p class="muted small">No line has all those words.</p>';
}

async function importFile(file) {
  if (!file) return;
  if (!/\.(srt|vtt|txt|md)$/i.test(file.name)) { toast('Choose a subtitle or transcript file: .srt, .vtt, .txt or .md.'); return; }
  if (file.size > IMPORT_MAX) { toast('The file is larger than 5 MB.'); return; }
  try { const s = await lib().importFile(file); toast(`Added ${s.name}`); await renderList(); show(s.id); }
  catch (e) { if (e.status === 403) { await renderList(); toast(NOT_ALLOWED, 8000); } else toast(errText(e)); }
}

function bind() {
  bound = true;
  $('#trClose').addEventListener('click', () => closeSheet('transcriptsSheet'));
  $('#transcriptsSheet').addEventListener('click', act);
  $('#trFile').addEventListener('change', (e) => { importFile(e.target.files[0]); e.target.value = ''; });
  $('#trTranscribe')?.addEventListener('click', () => { closeSheet('transcriptsSheet'); $('#openKnowledge').click(); setTimeout(() => $('#mediaBox')?.scrollIntoView({ block: 'center' }), 300); });
  let t = null;
  $('#trView').addEventListener('input', (e) => { if (e.target.id === 'trQ') { clearTimeout(t); t = setTimeout(search, 200); } });
}

export const _limits = { WEB_MAX_ITEMS, WEB_MAX_CHARS, IMPORT_MAX };
