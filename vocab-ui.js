/* 10.3 (P1) Personal vocabulary, Windows and Web. Your own words (names, technical terms, Hindi/Hinglish words) with optional
   "sounds like" spellings.
   - Windows: kept by Abhify.AI on this computer (data/voice_vocab.json, in backups); the more accurate local speech models get
     them as a hint, and every transcript is corrected after recognition.
   - Web: kept in this browser only; the browser's recognizer can't take hints, so words are corrected after recognition.
   Every change is shown ("Corrected … with your vocabulary") and you can use the words as heard. A sound-alike that could mean
   two of your words is left as heard. Never synced, never sent anywhere.
   Uses app.js globals: $, esc, api, store, toast, PLATFORM, state. */
import { validate, cleanList, correct, explain, words, MAX_ENTRIES } from './vocab-core.js';

const LS = 'abhify_voice_vocab_v1';
const LANG_LABEL = { en: 'English', hi: 'Hindi', hinglish: 'Hinglish' };
let entries = [];
let loaded = false;
let editing = null;                                                   // the id being edited, or null

const local = () => PLATFORM === 'web' || state.apiBase === null || state.remote || state.engine === 'device';
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(4)), (b) => b.toString(16).padStart(2, '0')).join('');

/** The browser's saved list, checked by the shared rules (cleanList), each entry keeping its id. */
function readLocal() {
  const raw = store.json(LS, []);
  const ids = new Map((Array.isArray(raw) ? raw : []).filter((e) => e && typeof e === 'object').map((e) => [words(e.term || '').join(' '), e.id]));
  return cleanList(raw).map((c) => ({ id: String(ids.get(words(c.term).join(' ')) || newId()).slice(0, 16), ...c }));
}

export async function load() {
  try {
    if (local()) entries = readLocal();
    else entries = (await api('/voice/vocab', { timeout: 6000 })).entries || [];
  } catch { entries = local() ? [] : entries; }
  loaded = true;
  return entries;
}

/** { text, heard, note } for a transcript: the corrected text, what was heard, and the plain explanation ('' = unchanged). */
export function apply(raw) {
  const heard = String(raw ?? '');
  if (!loaded || !entries.length || !heard.trim()) return { text: heard, heard, note: '' };
  const r = correct(heard, entries);
  return { text: r.text, heard, note: explain(r) || '' };
}

function saveLocal(list) { store.set(LS, JSON.stringify(list)); entries = list; }

async function add(entry) {
  const [clean, err] = validate(entry);
  if (err) throw new Error(err);
  if (local()) {
    if (entries.length >= MAX_ENTRIES) throw new Error(`You can keep up to ${MAX_ENTRIES} words.`);
    if (entries.some((e) => e.term.toLowerCase() === clean.term.toLowerCase())) throw new Error('That word is already in your vocabulary.');
    saveLocal([...entries, { id: newId(), ...clean }]);
  } else { await api('/voice/vocab', { method: 'POST', body: clean }); await load(); }
}

async function update(id, entry) {
  const [clean, err] = validate(entry);
  if (err) throw new Error(err);
  if (local()) {
    if (entries.some((e) => e.id !== id && e.term.toLowerCase() === clean.term.toLowerCase())) throw new Error('That word is already in your vocabulary.');
    saveLocal(entries.map((e) => (e.id === id ? { id, ...clean } : e)));
  } else { await api(`/voice/vocab/${encodeURIComponent(id)}`, { method: 'PUT', body: clean }); await load(); }
}

async function remove(id) {
  if (local()) saveLocal(entries.filter((e) => e.id !== id));
  else { await api(`/voice/vocab/${encodeURIComponent(id)}`, { method: 'DELETE' }); await load(); }
}

const sounds = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);

/** Settings → Voice → My words. */
export async function render() {
  const box = $('#vocabBox'); if (!box) return;
  await load();
  const where = local()
    ? 'Kept in this browser only. The browser\'s recognizer can\'t be given hints, so these words are corrected after recognition, and each change is shown.'
    : 'Kept on this computer (included in your backups). The "More accurate" speech models get them as a hint, and transcripts are corrected after recognition; each change is shown.';
  const rows = entries.map((e) => `<li class="vocab-row">
      <span><b>${esc(e.term)}</b> <span class="muted small">${esc(LANG_LABEL[e.lang] || e.lang)}${e.sounds_like?.length ? ` · sounds like ${esc(e.sounds_like.join(', '))}` : ''}</span></span>
      <span class="row-tight"><button type="button" class="mini-btn" data-vocab-edit="${esc(e.id)}" aria-label="Edit ${esc(e.term)}">Edit</button>
      <button type="button" class="mini-btn" data-vocab-del="${esc(e.id)}" aria-label="Delete ${esc(e.term)}">Delete</button></span></li>`).join('');
  const cur = entries.find((e) => e.id === editing) || null;
  box.innerHTML = `<p class="muted small">${where} Nothing is synced or sent anywhere.</p>
    ${entries.length ? `<ul class="vocab-list" aria-label="My words">${rows}</ul>` : '<p class="muted small">No words yet. Add names and terms the recognizer gets wrong.</p>'}
    <form id="vocabForm" class="vocab-form" autocomplete="off">
      <label class="field">Word or phrase <input id="vocabTerm" maxlength="60" required placeholder="e.g. Abhify, Kubernetes, Priyanka" value="${esc(cur?.term || '')}"></label>
      <label class="field">Sounds like (optional; separate with commas) <input id="vocabSounds" maxlength="200" placeholder="e.g. a bify, abby fy" value="${esc((cur?.sounds_like || []).join(', '))}"></label>
      <label class="field">Language <select id="vocabLang">${Object.entries(LANG_LABEL).map(([k, v]) => `<option value="${k}"${(cur?.lang || 'en') === k ? ' selected' : ''}>${v}</option>`).join('')}</select></label>
      <div class="row-tight"><button type="submit" class="btn btn-ghost btn-sm">${cur ? 'Save changes' : 'Add word'}</button>
      ${cur ? '<button type="button" class="btn btn-ghost btn-sm" id="vocabCancel">Cancel</button>' : ''}</div>
      <small class="err" id="vocabErr" role="alert"></small>
    </form>`;
  box.querySelector('#vocabForm').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const entry = { term: $('#vocabTerm').value, sounds_like: sounds($('#vocabSounds').value), lang: $('#vocabLang').value };
    try { if (editing) await update(editing, entry); else await add(entry); editing = null; await render(); toast('✅ Saved to your vocabulary.'); }
    catch (e) { $('#vocabErr').textContent = e.message; }
  });
  box.querySelector('#vocabCancel')?.addEventListener('click', () => { editing = null; render(); });
  box.querySelectorAll('[data-vocab-edit]').forEach((b) => b.addEventListener('click', () => { editing = b.dataset.vocabEdit; render().then(() => $('#vocabTerm')?.focus()); }));
  box.querySelectorAll('[data-vocab-del]').forEach((b) => b.addEventListener('click', async () => {
    const e = entries.find((x) => x.id === b.dataset.vocabDel);
    if (!e || !confirm(`Delete "${e.term}" from your vocabulary?`)) return;
    try { await remove(e.id); if (editing === e.id) editing = null; await render(); } catch (err) { toast(`Couldn't delete: ${err.message}`, 6000); }
  }));
}
