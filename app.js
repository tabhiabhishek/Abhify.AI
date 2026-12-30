/* =====================================================================
   Abhify.AI: frontend logic (vanilla JS, no build step)

   Sections
     1. Config & state           6. MCQ quiz
     2. Utilities                7. Chat + knowledge base upload
     3. API client + offline     8. Voice (Web Speech API / Whisper fallback)
     4. News                     9. Progress, settings, PWA install
     5. Interview questions     10. Boot
    11. Setup wizard, memory manager, system & data (v2)

   Browser storage holds only preferences, caches and the offline queue.
   Progress, conversations and memories live in the backend's SQLite database.
   ===================================================================== */
'use strict';

/* ---------- storage helpers (defined first: state below depends on them) ---------- */
const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode / quota */ } },
  json: (k, fallback) => { try { return JSON.parse(localStorage.getItem(k)) ?? fallback; } catch { return fallback; } },
  setJson: (k, v) => store.set(k, JSON.stringify(v)),
};
/* 7.3 M1: did this browser hold Abhify.AI data before this start? Read before anything below writes storage, so the first
   7.3 start can tell an upgraded browser (7.2.1 behaviour kept) from a new one (asked once about memories). */
const PRE_EXISTING_DATA = (() => {
  try { return Object.keys(localStorage).some((k) => k.startsWith('abhify_') && !k.startsWith('abhify_consent')); } catch { return false; }
})();
function newId() { return (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random()).replace(/-/g, ''); }

/* ---------- 1. CONFIG & STATE ---------- */
const LS = {                                   // localStorage keys
  api: 'abhify_api', name: 'abhify_name', user: 'abhify_user', whisper: 'abhify_whisper', token: 'abhify_token',
  news: 'abhify_cache_news', questions: 'abhify_cache_questions', mcqs: 'abhify_cache_mcqs',
  progress: 'abhify_progress', queue: 'abhify_queue', thread: 'abhify_thread',
  migrated: 'abhify_migrated_v1',
  engine: 'abhify_engine', deviceThread: 'abhify_device_thread',
  unusedReview: 'abhify_memory_unused_days',                          // 9.6 dev.3: 0 = off (Web app, in-browser AI)
  memDismissed: 'abhify_memory_dismissed',                            // 9.6 dev.3: review findings the user chose to keep
  earlierChats: 'abhify_earlier_chats',                             // 9.6 dev.2 (D2): '0' = off (Web app, in-browser AI)   // on-device mode (Abhify Lite)
  threadModels: 'abhify_thread_models',        // dev.8: chat model chosen per conversation (this browser only)
};

/** One-time, idempotent copy of v1 ("aitp_*") browser data to the new keys.
 *  Never overwrites a value that already exists under the new key. */
(function migrateBrowserStorage() {
  if (store.get(LS.migrated)) return;
  for (const [k, newKey] of Object.entries(LS)) {
    if (k === 'migrated') continue;
    const oldVal = store.get(newKey.replace(/^abhify_/, 'aitp_'));
    if (oldVal !== null && store.get(newKey) === null) store.set(newKey, oldVal);
  }
  store.set(LS.migrated, new Date().toISOString());
})();

const CATEGORIES = [
  ['all', 'All'], ['python', 'Python'], ['ml', 'ML'], ['dl', 'Deep Learning'], ['nlp', 'NLP'],
  ['cv', 'Computer Vision'], ['llm', 'LLMs & RAG'], ['mlops', 'MLOps'], ['ai', 'AI Fundamentals'],
];

/** 7.1.0-dev.2: which installation this is. 'web' = the standalone Web app (its own browser storage and on-device AI,
 *  never a backend); 'desktop' = the page served by the Windows app on this computer. */
const PLATFORM = document.querySelector('meta[name="abhify-platform"]')?.content === 'web' ? 'web' : 'desktop';
const state = {
  apiBase: null,            // resolved backend URL ('' = same origin)
  online: false,
  userId: store.get(LS.user) || newId(),
  userName: ['there', 'Abhi'].includes(store.get(LS.name)) ? '' : (store.get(LS.name) || ''),   // 5.6: only a configured name
  threadId: store.get(LS.thread) || null,
  category: 'all',
  mcqCategory: 'all',
  questions: store.json(LS.questions, []),
  quiz: { items: [], index: 0, answers: {} },   // answers[i] = chosen option index
  progress: store.json(LS.progress, { mcq_total: 0, mcq_correct: 0, interview_viewed: 0, streak_days: 0 }),
  busy: { news: false, questions: false, mcq: false, chat: false },
  ready: Promise.resolve(),   // resolves after the first backend connection check
  remote: !['localhost', '127.0.0.1', '[::1]', ''].includes(location.hostname),   // refined by /health
  everConnected: false,       // used to tell "connection lost" from "never connected"
  engine: PLATFORM === 'web' || store.get(LS.engine) === 'device' ? 'device' : 'pc',   // where the AI runs: 'pc' (default) or 'device'
  device: { support: null, downloaded: false, ready: false, loading: null, progress: null, error: null },
  // dev.8 chat model picker: what /models reports (installed Ollama chat models) and this chat's choice (null = default)
  models: { list: [], def: null, ollama: null, error: null, locked: false, loaded: false, loading: false, forbidden: false },
  chatModel: null,
};
store.set(LS.user, state.userId);

/* ---------- 2. UTILITIES ---------- */
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// 10.4.0-dev.2 (H2): an Ollama cloud model or an Ollama on another computer is online: said wherever models are listed
// 10.4.0-dev.2 (H3): the kind of private media text this message carries ('transcript' / 'image'): it contains text that
// Ask in chat put into the box during this session (also when the message is sent again: Retry, Regenerate, an edit).
const mediaProbes = [];
function mediaKindOf(text) {
  const m = window.abhifyMediaText;
  if (m && m.text) {
    const probe = m.text.trim().slice(0, 200);
    if (probe && !mediaProbes.some((p) => p.probe === probe)) mediaProbes.push({ kind: m.kind, probe });
    window.abhifyMediaText = null;
  }
  const s = String(text);
  return (mediaProbes.find((p) => s.includes(p.probe)) || {}).kind || null;
}
function isOnlineModel(name) {
  if (!name) return false;
  if (String(name).startsWith('@')) return true;                                  // a connected online provider
  const m = (state.models?.list || []).find((x) => x.name === name);
  return Boolean(m && m.online);                                                    // an Ollama cloud model / another computer
}
function modelName(name) { return String(name || '').replace(/^@/, '').replace(/:/, ' ') || 'the online model'; }

function ollamaWhere(m) {
  if (!m || !m.online) return '';
  return m.where === 'cloud' ? ' · online (Ollama cloud)' : ' · online (another computer)';
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/* 6.1 lightweight code highlighting (no library): comments, strings, numbers, keywords and calls for common languages.
   Works on the raw code and escapes every piece, so it can never inject markup. Unknown languages are shown plain. */
const HL_SETS = {
  py: 'and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield self',
  js: 'async await break case catch class const continue default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while yield interface type enum implements',
  c: 'abstract break case catch char class const continue default do double else enum extends false final finally float for fun if implements import in int interface internal is long new null object override package private protected public return short static String struct super switch this throw true try val var void when while func go let mut fn impl use pub match self Self namespace using',
  sql: 'select from where join inner left right full outer on group by order having limit offset insert into values update set delete create table view index primary key foreign references as and or not null is in between like distinct union all case when then else end count sum avg min max with drop alter add asc desc',
  sh: 'if then else elif fi for do done while until case esac function in return export local echo cd ls sudo pip python npm git set unset source',
};
const HL_ALIAS = { python: 'py', py: 'py', javascript: 'js', js: 'js', jsx: 'js', ts: 'js', tsx: 'js', typescript: 'js', json: 'js', node: 'js',
  java: 'c', kotlin: 'c', kt: 'c', c: 'c', cpp: 'c', cc: 'c', h: 'c', cs: 'c', csharp: 'c', go: 'c', golang: 'c', rust: 'c', rs: 'c', swift: 'c', dart: 'c', scala: 'c',
  sql: 'sql', mysql: 'sql', postgres: 'sql', postgresql: 'sql', sqlite: 'sql', bash: 'sh', sh: 'sh', shell: 'sh', zsh: 'sh', console: 'sh', powershell: 'sh', ps1: 'sh', ps: 'sh', yaml: 'sh', yml: 'sh', toml: 'sh', dockerfile: 'sh' };
const HL_KW = Object.fromEntries(Object.entries(HL_SETS).map(([k, v]) => [k, new Set(v.split(' '))]));
const HL_RE = {
  py: /(#[^\n]*)|("{3}[\s\S]*?"{3}|'{3}[\s\S]*?'{3}|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(\b\d[\d_]*(?:\.\d+)?\b)|([A-Za-z_]\w*)/g,
  sh: /(#[^\n]*)|("(?:\\.|[^"\\])*"|'[^'\n]*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][\w-]*)/g,
  sql: /(--[^\n]*|\/\*[\s\S]*?\*\/)|('(?:''|[^'])*'|"(?:[^"])*")|(\b\d+(?:\.\d+)?\b)|([A-Za-z_]\w*)/g,
  js: /(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|(\b\d[\d_]*(?:\.\d+)?\b)|([A-Za-z_$][\w$]*)/g,
  c: /(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(\b\d[\d_]*(?:\.\d+)?[fFlLuU]?\b)|([A-Za-z_]\w*)/g,
};
function highlight(raw, lang) {
  const fam = HL_ALIAS[String(lang || '').toLowerCase()];
  if (!fam) return esc(raw);
  const re = new RegExp(HL_RE[fam].source, 'g'), kw = HL_KW[fam];
  let out = '', last = 0, m;
  while ((m = re.exec(raw))) {
    out += esc(raw.slice(last, m.index)); last = re.lastIndex;
    const t = m[0];
    if (m[1]) out += `<span class="tk-c">${esc(t)}</span>`;
    else if (m[2]) out += `<span class="tk-s">${esc(t)}</span>`;
    else if (m[3]) out += `<span class="tk-n">${esc(t)}</span>`;
    else if (kw.has(fam === 'sql' ? t.toLowerCase() : t)) out += `<span class="tk-k">${esc(t)}</span>`;
    else if (raw[last] === '(') out += `<span class="tk-f">${esc(t)}</span>`;
    else out += esc(t);
  }
  return out + esc(raw.slice(last));
}
const unesc = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
function codeBlockHtml(code, lang) {
  return `<div class="code-block"><div class="code-head"><span>${esc(lang || 'code')}</span>`
    + `<button type="button" class="code-copy" data-copy="code" aria-label="Copy code">Copy</button></div>`
    + `<pre><code${lang ? ` class="lang-${esc(lang)}"` : ''}>${highlight(code, lang)}</code></pre></div>`;
}

/** Tiny, safe Markdown renderer for chat answers (escape first, then format). 6.1: headings, simple tables, and code blocks
 *  with the language, a Copy button and highlighting. */
function md(text) {
  const blocks = [];
  let s = esc(text).replace(/```([\w+#.-]*)[^\n]*\n?([\s\S]*?)```/g, (_, lang, code) => {
    blocks.push(codeBlockHtml(unesc(code.replace(/^\n+|\s+$/g, '')), lang)); return `\u0000${blocks.length - 1}\u0000`;
  });
  s = s
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>')
    .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<i>$2</i>')
    .replace(/\[([WL]\d+)\]\((?!https?:\/\/)[^)\s]*\)/g, '[$1]')   // 6.2: a model's "[W4](#)" is just the citation (the real link is the chip)
    .replace(/\[unsupported\]/g, '<span class="cite-unsupported" title="No retrieved source supports this statement (checked by Abhify.AI)">unsupported</span>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  // headings, tables, lists + paragraphs
  const out = []; const lines = s.split('\n');
  const cells = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
  // 8.0: nested lists (indented items go inside the item above), instead of one flat list
  const stack = [];                                       // open lists: { type, indent }; each has one open <li>
  const closeLists = (indent = -1) => { while (stack.length && stack[stack.length - 1].indent > indent) out.push(`</li></${stack.pop().type}>`); };
  for (let k = 0; k < lines.length; k++) {
    const line = lines[k];
    const ul = line.match(/^(\s*)[-*•]\s+(.*)/), ol = line.match(/^(\s*)\d+[.)]\s+(.*)/), h = line.match(/^\s*(#{1,4})\s+(.*)/);
    if (ul || ol) {
      const type = ul ? 'ul' : 'ol', m = ul || ol, indent = m[1].replace(/\t/g, '    ').length;
      closeLists(indent);
      const top = stack[stack.length - 1];
      if (!top || top.indent < indent) { out.push(`<${type}>`); stack.push({ type, indent }); }
      else if (top.type !== type) { out.push(`</li></${top.type}><${type}>`); top.type = type; }
      else out.push('</li>');
      out.push(`<li>${m[2]}`);
      continue;
    }
    if (stack.length && !line.trim() && /^\s+([-*•]|\d+[.)])\s/.test(lines[k + 1] || '')) continue;   // a blank line inside a nested list
    closeLists();
    if (h) { out.push(`<h4 class="md-h">${h[2].replace(/#+\s*$/, '')}</h4>`); continue; }
    if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|?\s*:?-{2,}/.test(lines[k + 1] || '')) {          // | a | b | then |---|---|
      const head = cells(line); const rows = []; k += 2;
      while (k < lines.length && /^\s*\|.*\|\s*$/.test(lines[k])) rows.push(cells(lines[k++]));
      k--;
      out.push(`<div class="md-table"><table><thead><tr>${head.map((c) => `<th>${c}</th>`).join('')}</tr></thead><tbody>`
        + rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('') + '</tbody></table></div>');
      continue;
    }
    if (/^\u0000\d+\u0000$/.test(line.trim())) out.push(line.trim());   // a code block stands alone (no <p> around a <div>)
    else if (line.trim()) out.push(`<p>${line}</p>`);
  }
  closeLists();
  return out.join('').replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[i]);
}

/** 6.1: copy text (Clipboard API, or the older execCommand fallback on plain-http phone connections). */
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch { /* fall back */ }
  const ta = document.createElement('textarea');
  ta.value = t; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;opacity:0;left:-9999px';
  document.body.appendChild(ta); ta.select();
  let ok = false; try { ok = document.execCommand('copy'); } catch { /* not allowed */ }
  ta.remove(); return ok;
}

/** 8.12: success / error / warning / info toasts (from the message, or [kind]), with an icon and a countdown bar. */
function toastKind(msg) {
  const m = String(msg || '');
  if (/^\s*(✅|✓|👍)/.test(m)) return 'ok';
  if (/^\s*(⚠️|❌|✗|⛔)/.test(m) || /\b(failed|couldn't|could not|error|not started|refused)\b/i.test(m)) return 'err';
  if (/^\s*(📴|⏳)/.test(m)) return 'warn';
  return 'info';
}
function toast(msg, ms = 2800, kind = '') {
  const t = $('#toast'); const k = kind || toastKind(msg);
  const ico = { ok: '✓', err: '!', warn: '•', info: 'i' }[k];
  t.className = `toast t-${k}`; t.setAttribute('role', k === 'err' ? 'alert' : 'status');
  t.innerHTML = `<span class="t-ico" aria-hidden="true">${ico}</span><span class="t-msg">${esc(String(msg).replace(/^\s*(✅|✓|⚠️|❌|✗)\s*/, ''))}</span><span class="t-bar" style="animation-duration:${ms}ms" aria-hidden="true"></span>`;
  t.classList.remove('hidden');
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add('hidden'), ms);
}
function stars(diff) { const n = { easy: 2, medium: 3, hard: 5 }[diff] || 3; return '★'.repeat(n) + '☆'.repeat(5 - n); }
/** 5.6: the configured name, or '' (then greetings stay neutral). */
function displayName() { const n = (state.userName || '').trim(); return n && n !== 'there' ? n : ''; }
function setNameUI() { const n = displayName(), el = document.getElementById('userName'); if (el) el.textContent = n ? `Hi, ${n}` : 'Personal AI Assistant'; }
/** 5.6 shared state (one look everywhere). Text is escaped here. 10.4 (P5): each kind of "nothing here" looks and reads
 *  differently, so an error is never shown as empty:
 *  'empty' no data yet · 'nomatch' a search found nothing · 'loading' · 'offline' the app/computer can't be reached ·
 *  'unavailable' not on this platform · 'permission' turned off or not allowed · 'error' something failed · 'ok'.
 *  [action] {label, attr} adds one button (e.g. {label: 'Try again', attr: 'data-retry-x'}); the caller wires it. */
const STATE_KINDS = { empty: ['∅', ''], nomatch: ['⌕', 'nomatch'], loading: ['', 'loading'], offline: ['⌁', 'offline'], unavailable: ['–', 'unavailable'],
  permission: ['🔒', 'permission'], error: ['!', 'error'], ok: ['✓', 'ok'] };
function stateHtml(kind, title, text = '', compact = false, action = null) {
  const [ico0, cls] = STATE_KINDS[kind] || STATE_KINDS.empty;
  const ico = kind === 'loading' ? '<span class="spin" aria-hidden="true"></span>' : ico0;   // 8.10: loading shows a spinner
  const btn = action && action.label ? `<button type="button" class="btn btn-ghost btn-sm state-act" ${action.attr ? esc(action.attr) : ''}>${esc(action.label)}</button>` : '';
  return `<div class="state ${cls}${compact ? ' compact' : ''}" data-state="${esc(kind)}" role="${kind === 'error' ? 'alert' : 'status'}"${kind === 'loading' ? ' aria-busy="true"' : ''}>`
    + `${compact ? '' : `<span class="state-ico" aria-hidden="true">${ico}</span>`}<b>${esc(title)}</b>${text ? `<span>${esc(text)}</span>` : ''}${btn}</div>`;
}
/** 10.4 (P5): the right state for a failed load: 'offline' when the app on the computer can't be reached, else 'error'. */
function failState(e, what, compact = false, action = null) {
  const off = e && (e.message === 'offline' || e.status === 0 || /failed to fetch|network/i.test(String(e.message || '')));
  return off ? stateHtml('offline', `${what} isn't available offline`, 'Start the Abhify.AI app on your computer, or check the connection.', compact, action)
    : stateHtml('error', `Couldn't load ${what.toLowerCase()}`, e?.message || '', compact, action);
}
/** Loading placeholders shaped like what is coming (10.4 P1): 'card' (default; a title and two lines), 'list' (rows with a
 *  dot and two lines), 'lesson' (a heading and paragraphs), 'stats' (small tiles). They appear only after 150 ms, so a fast
 *  load shows no flash, are still with reduced motion, and are announced once as "Loading". */
function skeleton(n = 3, shape = 'card') {
  const line = (w = '') => `<span class="skel-line${w ? ` ${w}` : ''}"></span>`;
  const one = { card: () => `<div class="skeleton sk-card">${line('title')}${line()}${line('short')}</div>`,
    list: () => `<div class="sk-row"><span class="sk-dot"></span><span class="sk-text">${line()}${line('short')}</span></div>`,
    lesson: () => `<div class="sk-lesson">${line('title')}${line()}${line()}${line()}${line('short')}</div>`,
    stats: () => '<div class="sk-tile"><span class="skel-line short"></span><span class="skel-line title"></span></div>' }[shape] || (() => '<div class="skeleton"></div>');
  const body = Array.from({ length: Math.max(1, n) }, one).join('');
  return `<div class="skel-wrap sk-${shape}" role="status" aria-busy="true" aria-label="Loading">${body}</div>`;
}
/** 10.4 (P2) safe optimistic update, for small reversible switches only (lesson done, exercise done, pin). Never for
 *  deleting, restoring, exporting, permanent changes or anything sensitive: those keep their confirmations and wait.
 *  apply() shows the new state at once; commit() saves it; if saving fails, revert() puts the old state back and the
 *  error is shown and announced. One save per key at a time: a second tap while one is saving is ignored (no duplicate
 *  submissions; the control is marked busy). Resolves true when saved, false when rolled back or ignored. */
const optimisticBusy = new Set();
async function optimistic({ key, el = null, apply, commit, revert, failText = "Couldn't save that" }) {
  if (key && optimisticBusy.has(key)) return false;
  if (key) optimisticBusy.add(key);
  el?.setAttribute('aria-busy', 'true');
  try { apply(); } catch { /* the view will refresh from what was saved */ }
  try { await commit(); return true; }
  catch (e) {
    try { revert(); } catch { /* ignore */ }
    const why = e?.message === 'offline' ? 'the app on your computer is not reachable' : String(e?.message || e).trim().replace(/[.!。।]+$/u, '');   // 10.4.0-dev.2: no ".."
    toast(`${failText}: ${why}. Nothing was changed.`, 6000);
    return false;
  } finally { if (key) optimisticBusy.delete(key); el?.removeAttribute('aria-busy'); }
}
function timeAgo(ts) {
  const m = Math.round((Date.now() - ts) / 60000);
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
}

/* ---------- 3. API CLIENT + OFFLINE DETECTION ---------- */
/** Candidate backends: saved URL > same origin (if served by FastAPI) > localhost:8000. */
function apiCandidates() {
  if (PLATFORM === 'web') return [];                               // 7.1.0-dev.2: the standalone Web app never needs a backend
  const saved = (store.get(LS.api) || '').trim().replace(/\/+$/, '');
  if (saved) return [saved];
  const list = [];
  if (location.protocol.startsWith('http')) list.push('');      // same origin
  list.push('http://localhost:8000');
  return [...new Set(list)];
}

/** Adds the companion access token when this device talks to another computer (Mode B). */
function authHeaders(h = {}) {
  const t = store.get(LS.token);
  return t ? { ...h, Authorization: `Bearer ${t}` } : h;
}

/* 10.2 (P5): Performance Center measurements, kept in this app's storage on this device only (perf-core.js describes the
   entries; at most 400). Written at most every 2 s and when the page is hidden. Request times are kept in memory only, per
   request path (the last 20 of each). Nothing is ever sent anywhere. */
const PERF = { buf: null, timer: 0, api: new Map(), started: false };
function perfMark(k, v, x = null) {
  if (!Number.isFinite(v)) return;
  try {
    PERF.buf ??= store.json('abhify_perf_history', []);
    if (!Array.isArray(PERF.buf)) PERF.buf = [];
    PERF.buf.push(x ? { k, v: Math.round(v * 10) / 10, t: Date.now(), x } : { k, v: Math.round(v * 10) / 10, t: Date.now() });
    if (PERF.buf.length > 400) PERF.buf.splice(0, PERF.buf.length - 400);
    clearTimeout(PERF.timer); PERF.timer = setTimeout(perfFlush, 2000);
  } catch { /* measuring never breaks the app */ }
}
function perfFlush() { clearTimeout(PERF.timer); if (PERF.buf) { try { store.setJson('abhify_perf_history', PERF.buf); } catch { /* storage full: keep in memory */ } } }
function perfClear() { PERF.buf = []; PERF.api.clear(); perfFlush(); }
function perfApi(path, ms) {
  const key = String(path).split('?')[0].replace(/\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?=\/|$)/gi, '/:id')
    .replace(/\/[0-9a-f]{12,}(?=\/|$)/gi, '/:id').replace(/\/\d+(?=\/|$)/g, '/:n');
  const a = PERF.api.get(key) || []; a.push(Math.round(ms)); if (a.length > 20) a.shift(); PERF.api.set(key, a);
}
Object.assign(window, { PERF, perfMark, perfFlush, perfClear });
addEventListener('pagehide', perfFlush);

/* 10.2 (P1/P3): when anything was last changed through the app (any request that isn't a GET, from any page). Home and
   Study keep showing what they loaded only while nothing changed since; a change elsewhere makes them load again. */
let dataChangedAt = 0;
const NOT_A_CHANGE = ['/chat/warm', '/os/reminders/check', '/voice/wake', '/system/presence'];   // routine housekeeping, nothing a page shows
async function api(path, { method = 'GET', body, form, timeout = 120000 } = {}) {
  if (state.apiBase === null) throw new Error('offline');
  const writes = method !== 'GET' && !NOT_A_CHANGE.some((p) => path.startsWith(p));
  if (writes) dataChangedAt = Date.now();
  const t0 = performance.now(); let answered = false;                // 10.2 (P5): local API response time
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  try {
    const res = await fetch(state.apiBase + path, {
      method,
      signal: ctrl.signal,
      headers: authHeaders(body ? { 'Content-Type': 'application/json' } : {}),
      body: form || (body ? JSON.stringify(body) : undefined),
    });
    const data = await res.json().catch(() => ({}));
    answered = true;
    if (res.status === 401) recheckSoon();                         // token missing / revoked: show "Not paired"
    if (!res.ok) { const err = new Error(data.detail || `HTTP ${res.status}`); if (data.code) err.code = data.code; throw err; }   // 10.4.0-dev.3: + the reason code
    return data;
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('The request timed out');
    if (e instanceof TypeError) { setOnline(false); throw new Error('offline'); }  // network failure
    throw e;
  } finally { clearTimeout(timer); if (writes) dataChangedAt = Date.now(); if (answered) perfApi(path, performance.now() - t0); }
}

/** POST [body] to a newline-delimited JSON stream (e.g. /chat/stream) and call onEvent for every event as it arrives.
 *  Same base URL and credentials as api(). Throws an Error with .status when the server refuses the stream. */
const STREAM_STALL_MS = 330000;
async function apiStream(path, body, onEvent, signal) {
  if (state.apiBase === null) throw new Error('offline');
  dataChangedAt = Date.now();                                      // 10.2: a chat adds to Recent chats on Home
  let res;
  try {
    res = await fetch(state.apiBase + path, { method: 'POST', signal, headers: authHeaders({ 'Content-Type': 'application/json' }), body: JSON.stringify(body) });
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    setOnline(false); throw new Error('offline');
  }
  if (!res.ok || !res.body) {
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) recheckSoon();
    throw Object.assign(new Error(data.detail || `HTTP ${res.status}`), { status: res.status });
  }
  const reader = res.body.getReader(), dec = new TextDecoder();
  let buf = '';
  for (;;) {
    // 10.1 (E2): if nothing at all arrives for 330 s (the computer gives up at 300 s and says why), stop waiting. Only the
    // silence is limited, never the length of an answer. The question stays in the box for Try again; nothing half is saved.
    let stall;
    const quiet = new Promise((_, no) => { stall = setTimeout(() => no(Object.assign(new Error('The model stopped responding. Try again or choose another model.'), { stalled: true })), STREAM_STALL_MS); });
    let got;
    try { got = await Promise.race([reader.read(), quiet]); }
    catch (e) { if (e.stalled) reader.cancel().catch(() => {}); throw e; }
    finally { clearTimeout(stall); }
    const { value, done } = got;
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let nl;
    while ((nl = buf.indexOf('\n')) >= 0) { const line = buf.slice(0, nl).trim(); buf = buf.slice(nl + 1); if (line) onEvent(JSON.parse(line)); }
  }
  if (buf.trim()) onEvent(JSON.parse(buf));
}

/** Probe /health on each candidate. The AI counts as usable only when the model is ready AND, on a
 *  phone, this device is paired (the backend reports `authorized` for the token we send). */
async function checkConnection() {
  if (state.engine === 'device') return checkDevice();
  for (const base of apiCandidates()) {
    try {
      const ctrl = new AbortController(); const t = setTimeout(() => ctrl.abort(), 4000);
      const res = await fetch(base + '/health', { signal: ctrl.signal, cache: 'no-store', headers: authHeaders() });
      clearTimeout(t);
      if (!res.ok) continue;
      const h = await res.json();
      state.apiBase = base;
      if (typeof h.remote === 'boolean') state.remote = h.remote;
      state.everConnected = true;
      setOnline(Boolean(h.ollama && h.llm_ready && h.authorized !== false), h);
      return state.online;
    } catch { /* try next candidate */ }
  }
  state.apiBase = state.apiBase ?? null;
  setOnline(false);
  return false;
}

let recheckTimer = null;
function recheckSoon() { clearTimeout(recheckTimer); recheckTimer = setTimeout(checkConnection, 300); }

/** One honest status line. Inference always runs on the computer, never on the phone. Returns
 *  [status text, dot class, banner text (shown when the AI isn't usable)]. */
function connectionStatus(on, h) {
  const paired = Boolean(store.get(LS.token));
  if (!h) {
    if (!navigator.onLine) return ['Offline mode', 'off', '📴 <strong>Offline mode</strong>: this device has no network. Showing saved content.'];
    if (state.remote) {
      return paired
        ? [state.everConnected ? 'Connection to your computer lost · retrying' : 'Paired · your computer isn\'t reachable', 'off',
          '📴 <strong>Your computer isn\'t reachable.</strong> Check that it\'s on, Abhify.AI is running, and both devices are on the same network or Tailscale. Showing saved content.']
        : ['Not paired', 'off', '🔗 <strong>Not paired.</strong> Open the pairing link from your computer, or enter its address and access token in Settings.'];
    }
    return [state.everConnected ? 'Connection lost · retrying' : 'Offline', 'off',
      '📴 <strong>Offline mode</strong>: showing saved content. AI features return when the backend is reachable.'];
  }
  if (h.remote) {
    if (h.authorized === false) {
      if (h.companion_enabled === false) return ['Companion access is off on your computer', 'off',
        '🔒 <strong>Companion access is turned off</strong> on your computer. Turn it on there (Settings → System & data).'];
      if (!paired && h.registration === 'public') return ['Not paired', 'off',
        '🔓 <strong>This computer accepts new guest devices.</strong> <button class="btn btn-sm btn-primary" data-join="1">Join as guest</button> Guests can use news, quizzes and a private guest chat; they never see the owner\'s data.'];
      return [paired ? 'Not paired · access token rejected' : 'Not paired', 'off',
        paired ? '🔗 <strong>This device\'s access was rejected</strong> (revoked, expired or replaced). Ask the owner for a new invitation.'
          : '🔗 <strong>Not paired.</strong> Open the invitation link from the computer\'s owner, or enter an access token in Settings.'];
    }
    if (!h.ollama) return ['Computer connected · Ollama not running', 'warn',
      '⚠️ <strong>Your computer is connected, but Ollama isn\'t running there.</strong> Start Ollama on the computer.'];
    if (!h.llm_ready) return ['Computer connected · AI model not installed', 'warn',
      '⚠️ <strong>Your computer is connected, but its AI model isn\'t installed.</strong> Finish setup on the computer.'];
    return [h.role === 'member' ? 'AI ready · runs on the owner\'s computer (guest)' : 'AI ready · runs on your computer', 'on', ''];
  }
  if (on) return [h.internet ? 'Online · AI ready' : 'Local AI ready · no internet', 'on', ''];
  return [h.ollama ? 'Backend up · model not installed' : 'Backend up · Ollama offline', 'off',
    '📴 <strong>Local AI unavailable</strong>: showing saved content. Open Settings → System & data → Models & setup.'];
}

/* 10.1 (C3): a paired phone swaps its key for a new one once the computer says it is a week old. The new key replaces the
   old one here; the old one keeps working for 5 minutes, and other open tabs pick the new one up through the storage event.
   Tried at most every 6 hours; a failure is silent and tried again later. */
let keyRenewTried = 0;
async function maybeRenewKey(health) {
  if (!health?.remote || !health.authorized || !store.get(LS.token) || Date.now() - keyRenewTried < 6 * 3600e3) return;
  keyRenewTried = Date.now();
  try { const r = await api('/companion/token/renew', { method: 'POST' }); if (r?.renewed && r.token) store.set(LS.token, r.token); } catch { /* later */ }
}

let lastStatusKey = null;
function setOnline(on, health) {
  if (state.engine === 'device') { renderDevice(); return; }
  const was = state.online;
  state.online = on;
  state.health = health || null;
  if (on) maybeRenewKey(health);
  const [text, dot, banner] = connectionStatus(on, health || null);
  // 6.1: a failed request reports "offline" again and again (every Home card's request does). Re-render Home only when the
  // status really changed or fresh health arrived; before, Home's own failing requests re-rendered Home, which sent the
  // requests again: an endless, growing request loop (gigabytes of memory) whenever the backend stopped with Home open.
  const key = `${on}|${text}|${banner}`, changed = key !== lastStatusKey;
  lastStatusKey = key;
  document.body.classList.toggle('guest', Boolean(health && health.role === 'member'));   // cosmetic; the server enforces
  $('#statusDot').className = 'dot ' + dot;
  $('#statusText').textContent = text;
  $('#offlineText').innerHTML = banner;
  $('#offlineBanner').classList.toggle('hidden', on);
  if (health && health.knowledge_chunks != null) $('#kbInfo').textContent = `📚 ${health.knowledge_chunks} chunks`;
  if (on && !was) { flushQueue(); refreshProgress(); if (!state.remote) { loadModels().then(() => { if (current === 'home') renderHomeStatus(); warmAtStartup(); }); loadProviders().catch(() => {}); /* 9.0: router settings for Ask before sending online */ } else { state.models.forbidden = true; state.models.loaded = true; renderModelChip(); startupReady('remote'); } }
  // 10.2 (P1): a routine connection check (every 30 s) used to redraw all of Home and fetch its 7 cards again. Now: the AI
  // coming or going reloads the cards once (their content depends on it); any other change updates the status parts only;
  // fresh health refreshes the cards only when they are over a minute old.
  if (current === 'home') { if (on !== was) refreshHome(true); else if (changed) renderHomeStatus(); else if (health) refreshHome(false); }
  updateOrb();
}

/* ---------- 4. NEWS ---------- */
async function loadNews(refresh = false) {
  if (state.busy.news) return;
  state.busy.news = true;
  const list = $('#newsList'), meta = $('#newsMeta'), btn = $('#newsRefresh');
  const cached = store.json(LS.news, null);
  if (cached?.items?.length) renderNews(cached.items, `Saved ${timeAgo(cached.at)}`);
  else list.innerHTML = skeleton(4);
  btn.disabled = true;

  try {
    if (!state.online) throw new Error('offline');
    meta.textContent = 'Fetching & summarizing with AI…';
    const data = await api(`/news?limit=8${refresh ? '&refresh=true' : ''}`, { timeout: 240000 });
    store.setJson(LS.news, { at: Date.now(), items: data.items });
    renderNews(data.items, 'Live · AI-summarized');
  } catch (e) {
    if (cached?.items?.length) renderNews(cached.items, `Offline · saved ${timeAgo(cached.at)}`);
    else if (window.MOCK?.news?.length) renderNews(window.MOCK?.news, 'Offline · sample stories');
    else { renderNews([], 'Offline · no saved stories yet'); $('#newsList').innerHTML = stateHtml('offline', 'No news saved on this device yet', 'News needs a connection the first time.'); }
    if (refresh && e.message !== 'offline') toast(`News unavailable: ${e.message}`);
  } finally { state.busy.news = false; btn.disabled = false; }
}

function renderNews(items, label) {
  $('#newsMeta').textContent = label;
  $('#newsList').innerHTML = items.map((n) => `
    <article class="card">
      <h3 class="news-title">${n.url ? `<a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.title)}</a>` : esc(n.title)}</h3>
      <p class="news-summary">${esc(n.summary)}</p>
      <button class="link-btn" data-action="expand">Read more</button>
      <div class="news-meta">
        <span class="muted">${esc(n.time || '')}</span>
        <span>
          <span class="source">${esc(n.source)}</span>
          ${n.isBreaking ? '<span class="breaking">🔥 BREAKING</span>' : ''}
        </span>
      </div>
    </article>`).join('') || stateHtml('empty', 'No news right now');
}

/* ---------- 4b. NEWS CENTER (dev.8) ----------
   /news/feed, /news/search and /news/ai (backend news_center.py): publisher RSS feeds and Google News by category, region
   and search, cached in News's own folder. Nothing here touches memory, knowledge or chat history; "Save" keeps a
   reading list in this browser only. If the News Center isn't available (older backend, guest device, offline with no
   cache) the classic /news view below is used. */
const NEWS_ACC = { foryou: 'chat', ai: 'chat', local: 'career', india: 'career', world: 'docs', technology: 'docs', business: 'know',
  startups: 'know', sports: 'study', health: 'study', environment: 'study', science: 'system', education: 'system' };
const news = { cats: [], prefs: null, cat: 'foryou', result: null, query: '', saved: store.json('abhify_news_saved', []) };
async function newsCenterInit() {
  try {
    const r = await api('/news/categories', { timeout: 8000 });
    news.cats = r.categories; news.prefs = r.prefs; markNewsLang();
    $('#newsCats').innerHTML = news.cats.map((c) => `<button class="chip${c.id === news.cat ? ' active' : ''}" role="tab" data-cat="${esc(c.id)}" data-acc="${NEWS_ACC[c.id] || 'memory'}" aria-selected="${c.id === news.cat}">${esc(c.label)}</button>`).join('');
    return true;
  } catch { return false; }
}
/* Refresh rules: one refresh at a time (a second tap or pull while one runs is ignored); only the latest request may
   update the screen (a slow answer for a category you left is dropped); a failed refresh keeps the stories on screen
   and says so. It fetches stories only: no AI briefing is made, and Listen is not touched. */
let newsSeq = 0;
async function newsOpen(cat = news.cat, refresh = false) {
  if (refresh && news.refreshing && cat === news.cat) return news.refreshing;
  news.cat = cat; news.query = '';
  $$('#newsCats .chip').forEach((b) => { const on = b.dataset.cat === cat; b.classList.toggle('active', on); b.setAttribute('aria-selected', on); });
  if (!news.cats.length && !(await newsCenterInit())) return loadNews(refresh);          // classic view
  const seq = ++newsSeq, before = new Set((news.result?.articles || []).map((a) => a.id));
  $('#newsMeta').textContent = refresh ? 'Refreshing…' : 'Getting the latest stories…';
  if (!news.result) $('#newsList').innerHTML = skeleton(4);
  $('#newsRefresh').disabled = true;
  const run = (async () => {
    try {
      const r = await api(`/news/feed?category=${encodeURIComponent(cat)}${refresh ? '&refresh=true' : ''}`, { timeout: 60000 });
      if (seq !== newsSeq) return;                                                       // a newer request owns the screen
      const failed = (r.from_cache && (r.failed || []).length > 0) || !r.articles.length;   // a recent cached copy is not a failure
      if (refresh && failed && news.result?.articles?.length) {
        $('#newsMeta').textContent = `⚠ ${r.problem || "Couldn't reach the news sources"}: the previous stories stay. Pull down or tap Refresh to try again.`;
        return;
      }
      renderNewsCenter(r);
      if (refresh) $('#newsMeta').textContent = failed ? `⚠ ${r.problem || "Couldn't reach the news sources"}.`
        : `Updated just now · ${r.articles.length} stories, ${r.articles.filter((a) => !before.has(a.id)).length} new` + (r.failed?.length ? ` · not reachable: ${r.failed.join(', ')}` : '');
    } catch (e) {
      if (seq !== newsSeq) return;
      if (!news.result) loadNews(refresh);
      else $('#newsMeta').textContent = `⚠ News: ${e.message === 'offline' ? 'no connection to the app' : e.message}. The previous stories stay.`;
    } finally { if (seq === newsSeq) { $('#newsRefresh').disabled = false; news.refreshing = null; } }
  })();
  if (refresh) news.refreshing = run;
  return run;
}
/** 9.3 B.1: this computer's online-search setting (local_only | ask | auto), or null when it can't be read (e.g. a guest device). */
async function searchMode() {
  try { return ((await api('/realtime/status', { timeout: 8000 })).settings || {}).search_consent || 'auto'; } catch { return null; }
}
async function newsSearch(q) {
  q = q.trim(); if (!q) return newsOpen(news.cat);
  // 9.3 B.1 "Ask every time": show the service and the exact words first; Cancel = only stories already saved here are searched
  news.searchOk = (await searchMode()) === 'ask'
    ? confirm(`Search Google News for:\n\n"${q}"\n\nOnly these words are sent (the AI Privacy Firewall keeps private details on this computer).\n\nOK = search online · Cancel = search saved stories only`)
    : false;
  news.query = q; $('#newsMeta').textContent = `Searching for "${q}"…`; $('#newsList').innerHTML = skeleton(3);
  try { renderNewsCenter(await api(`/news/search?q=${encodeURIComponent(q)}${news.searchOk ? '&ok=1' : ''}`, { timeout: 60000 })); } catch (e) { toast(`Search failed: ${e.message}`); }
}
/** 5.6: a story's image is keyed to its own id (data-for) and built only from that story's image_url; a missing and a
 *  broken image get the same placeholder (class "nimg ph"), so no story ever shows another story's picture. */
function newsImg(x, cls) {
  return x.image_url ? `<img class="${cls}" data-for="${esc(x.id)}" src="${esc(x.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer">`   // 10.1 (CSP): no inline handler; see the error listener below
    : `<div class="${cls} ph" data-for="${esc(x.id)}" aria-hidden="true"></div>`;
}
function newsImgFallback(el) {
  const ph = document.createElement('div');
  ph.className = `${String(el.className).split(' ')[0]} ph`; ph.setAttribute('data-for', el.getAttribute('data-for') || ''); ph.setAttribute('aria-hidden', 'true');
  el.replaceWith(ph);
}
// 10.1 (CSP, D1): a broken news picture gets the placeholder through one listener (image errors don't bubble: capture phase)
document.addEventListener('error', (e) => { const t = e.target; if (t instanceof HTMLImageElement && t.hasAttribute('data-for')) newsImgFallback(t); }, true);
function newsCatLabel(id) { return ((news.cats || []).find((c) => c.id === id) || {}).label || ''; }
function newsTime(ms) { return ms ? `${timeAgo(ms)} · ${new Date(ms).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}` : 'date not given'; }
function renderNewsCenter(r) {
  news.result = r;
  const a = r.articles || [];
  $('#newsMeta').textContent = news.query ? `Results for "${news.query}" · last 7 days, newest first (check each date)`
    : !r.retrieved_at ? 'Latest stories from the publishers' : r.from_cache && (r.failed || []).length ? `Saved ${timeAgo(r.retrieved_at)} · offline copy`
    : r.from_cache ? `Updated ${timeAgo(r.retrieved_at)} · saved copy` : `Updated ${timeAgo(r.retrieved_at)}`;
  const acc = (x) => NEWS_ACC[x.category] || 'memory';
  const card = (x, featured) => `<article class="ncard${featured ? ' featured' : ''}" data-acc="${acc(x)}" data-id="${esc(x.id)}">
      ${newsImg(x, 'nimg')}
      <div class="nbody">
        <span class="nmeta"><span class="npub">${esc(x.publisher)}</span><span>· ${newsTime(x.published_at)}</span>${newsCatLabel(x.category) ? `<span class="ncat">· ${esc(newsCatLabel(x.category))}</span>` : ''}${x.provider === 'google-news' ? '<span>· via Google News</span>' : ''}</span>
        <h3>${esc(x.title)}</h3>
        ${x.summary ? `<p>${esc(x.summary)}</p>` : ''}
        <div class="nacts">
          <button class="btn btn-ghost btn-sm" data-nact="read">Read in app</button>
          <button class="act" data-nact="summarize">Summarize</button><button class="act" data-nact="explain">Explain</button>
          <button class="act" data-nact="save">${news.saved.some((s) => s.id === x.id) ? 'Saved' : 'Save'}</button><button class="act" data-nact="share">Share</button>
        </div>
      </div></article>`;
  const feat = a.find((x) => x.image_url);
  $('#newsList').innerHTML = (r.problem && !a.length) ? stateHtml('error', "Couldn't load the news", r.problem)
    : a.length ? (feat ? card(feat, true) : '') + a.filter((x) => x !== feat).map((x) => card(x, false)).join('')
    : stateHtml('empty', 'No stories right now', 'Try another category or search.');
  $('#newsFoot').textContent = (r.failed && r.failed.length ? `Not reachable right now: ${r.failed.join(', ')}. ` : '') + (a.length
    ? 'Headlines and descriptions come from each publisher (or Google News); times are their publication times. Read more opens the original story. News is never added to your memory.' : '');
  $('#newsBrief').classList.toggle('hidden', !a.length);
}
async function newsAi(mode, articleId) {
  const box = $('#newsAi'); box.classList.remove('hidden');
  if (reader.owner === 'news') reader.stop();                          // new content: the old one stops being read
  news.audioText = '';
  box.innerHTML = '<span class="typing"><span></span><span></span><span></span></span> Writing from the headlines and descriptions…';
  $('#newsOrb').dataset.state = 'thinking';
  try {
    const body = { mode, article_id: articleId || null };
    if (news.query) { body.query = news.query; if (news.searchOk) body.search_ok = true; } else body.category = news.cat;
    if (state.chatModel) body.model = state.chatModel;
    const r = await api('/news/ai', { method: 'POST', body, timeout: 240000 });
    const title = mode === 'briefing' ? `Briefing from ${r.articles.length} stories` : mode === 'explain' ? 'Explained simply' : 'Summary';
    news.audioText = `${title}.\n\n${r.text}`;                          // Listen reads this text: no new AI request
    box.innerHTML = `<div class="news-ai-head"><b>${title}</b>
      <button class="mini-btn" data-nact="close-ai" aria-label="Close">✕</button></div>${newsAudioBar()}${md(r.text)}
      <p class="muted small">${esc(r.label)} Model: ${esc(r.model || 'default')}.</p>
      <ol class="news-src">${r.articles.map((x) => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a> <span class="muted small">${esc(x.publisher)} · ${newsTime(x.published_at)}</span></li>`).join('')}</ol>`;
  } catch (e) { box.innerHTML = `<p class="small err">${esc(e.message)}</p>`; }
  finally { $('#newsOrb').dataset.state = 'idle'; renderNewsAudio(); }
}
/* News audio: Listen reads the briefing (or summary) already on screen with the browser's own speech synthesis.
   Nothing is generated again and nothing is downloaded; one item (bullet) at a time, with pause, skip and speed. */
function newsAudioBar() {
  if (!reader.ok) return '<p class="small muted news-audio-off">🔇 Read aloud isn\'t available in this browser.</p>';
  return `<div class="news-audio" role="group" aria-label="Listen to this briefing">
    <button class="btn btn-primary btn-sm" data-naud="toggle"></button>
    <button class="mini-btn" data-naud="prev" aria-label="Previous item" title="Previous item">⏮</button>
    <button class="mini-btn" data-naud="next" aria-label="Next item" title="Next item">⏭</button>
    <button class="mini-btn" data-naud="stop" aria-label="Stop" title="Stop">■</button>
    <select class="select select-sm" data-naud="rate" aria-label="Reading speed">${[0.8, 1, 1.25, 1.5].map((x) => `<option value="${x}" ${x === reader.rate ? 'selected' : ''}>${x}×</option>`).join('')}</select>
    <span class="small news-audio-status" data-naud="status" role="status" aria-live="polite"></span></div>`;
}
function renderNewsAudio() {
  const bar = $('#newsAi .news-audio'); if (!bar) return;
  const mine = reader.owner === 'news', st = mine ? reader.state : 'idle';
  const label = { playing: ['⏸ Pause', 'Pause reading'], paused: ['▶ Resume', 'Resume reading'], ended: ['⟲ Replay', 'Listen again from the start'] }[st] || ['🔊 Listen', 'Listen to this'];
  const t = bar.querySelector('[data-naud=toggle]'); t.textContent = label[0]; t.setAttribute('aria-label', label[1]);
  bar.querySelectorAll('[data-naud=prev],[data-naud=next],[data-naud=stop]').forEach((b) => { b.disabled = !mine || !['playing', 'paused'].includes(st); });
  bar.dataset.state = st;
  bar.querySelector('[data-naud=status]').textContent = !mine ? '' : st === 'error' ? `⚠ ${reader.error}`
    : st === 'ended' ? 'Finished.' : ['playing', 'paused'].includes(st) ? `${st === 'paused' ? 'Paused at' : 'Reading'} item ${reader.item() + 1} of ${reader.items()}` : '';
}
function newsAudio(action, value) {
  if (action === 'toggle') {
    if (reader.owner !== 'news' || !reader.parts.length) {
      const parts = speechChunks(news.audioText);
      if (!parts.length) { toast('There is nothing to read yet.'); return; }
      reader.load(parts, 'news'); reader.play(0); return;
    }
    reader.toggle(); return;
  }
  if (reader.owner !== 'news') return;
  if (action === 'stop') reader.stop();
  if (action === 'prev') reader.skip(-1);
  if (action === 'next') reader.skip(1);
  if (action === 'rate') reader.setRate(+value);
}
/* In-app reading. Each story opens in its own reader (its id, title, URL, summary and Read more stage); the state belongs
   to that story only and resets when another opens. A slow summary for a story you left never replaces the one shown.
   Read more: the 1st tap shows the story's own paragraphs (or says there are none), the 2nd opens the original, exactly
   that story's https link, in a new tab. Opening a story never opens the site, refreshes News or makes a briefing. */
const articleView = { id: null, stage: 0, seq: 0, data: null, pushed: false };
function articleUrlOk(u) { try { const x = new URL(u); return x.protocol === 'https:' && !!x.hostname; } catch { return false; } }
async function openArticle(id, retry = false) {
  const a = news.result?.articles.find((x) => x.id === id);
  if (!a) { toast('That story isn\'t in the list any more. Refresh News and try again.'); return; }
  if (articleView.id !== id) { if (reader.owner === 'news') reader.stop(); Object.assign(articleView, { id, stage: 0, data: null }); }
  const seq = ++articleView.seq;
  openSheet('newsReaderSheet');
  if (!articleView.pushed) { history.pushState({ abhifyReader: id }, ''); articleView.pushed = true; }
  renderArticle(a, null, true);
  try {
    const q = state.chatModel ? `?model=${encodeURIComponent(state.chatModel)}` : '';
    const d = await api(`/news/article/${encodeURIComponent(id)}${q}`, { timeout: 180000 });
    if (seq !== articleView.seq || articleView.id !== id) return;           // you opened another story meanwhile
    articleView.data = d; renderArticle(a, d, false);
  } catch (e) {
    if (seq !== articleView.seq || articleView.id !== id) return;
    renderArticle(a, { summary: null, summary_error: e.message === 'offline' ? 'The summary needs the Abhify.AI app; the description is shown.' : e.message, paragraphs: [], full_text: false }, false);
  }
}
function renderArticle(a, d, loading) {
  const st = articleView.stage, paras = d?.paragraphs || [];
  const summary = d?.summary ? md(d.summary) : `<p>${esc(a.summary || 'No description was given for this story.')}</p>`;
  const more = st >= 1 ? (paras.length ? paras.map((p) => `<p>${esc(p)}</p>`).join('')
    : `<p class="muted">There is no more text for this story here${d?.fetch_note ? `: ${esc(d.fetch_note)}` : '.'} Tap Read more again to open the original article.</p>`) : '';
  $('#newsReader').innerHTML = `<article class="news-read" data-acc="docs" data-article="${esc(a.id)}">
    <div class="task-top"><button class="btn btn-ghost btn-sm" data-rd="back">← News</button>
      ${reader.ok ? '<button class="btn btn-ghost btn-sm" data-rd="listen">🔊 Listen</button>' : ''}</div>
    <span class="nmeta">${esc(a.publisher)} · ${a.published_at ? newsTime(a.published_at) : 'date not given'}${a.provider === 'google-news' ? ' · via Google News' : ''}</span>
    <h2>${esc(a.title)}</h2>
    ${loading ? `<p class="muted"><span class="typing"><span></span><span></span><span></span></span> Reading the story and writing a summary…</p>${summary}` : summary}
    ${d?.summary_error ? `<p class="small err">${esc(d.summary_error)} <button class="act" data-rd="retry">Retry</button></p>` : ''}
    ${!loading && d ? `<p class="small muted">${esc(d.summary ? d.label : 'The publisher\'s own description.')}${d.full_text ? '' : ' Based on limited source content.'}</p>` : ''}
    <div class="read-more">${more}</div>
    <div class="row-tight">
      <button class="btn btn-primary btn-sm" data-rd="more" ${loading ? 'disabled' : ''}>${st === 0 ? 'Read more' : 'Read more on ' + esc(a.publisher) + ' ↗'}</button>
      ${articleUrlOk(a.url) ? `<a class="btn btn-ghost btn-sm" href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">Original article ↗</a>` : '<span class="small err">This story has no valid link.</span>'}
    </div></article>`;
}
function closeArticle(fromHistory = false) {
  if ($('#newsReaderSheet').classList.contains('hidden')) { if (fromHistory) articleView.pushed = false; return; }
  if (reader.owner === 'news') reader.stop();
  closeSheet('newsReaderSheet'); articleView.seq++;                    // late answers are ignored
  if (articleView.pushed && !fromHistory) { articleView.pushed = false; history.back(); } else articleView.pushed = false;
}
function articleAction(act) {
  const a = news.result?.articles.find((x) => x.id === articleView.id);
  if (!a) { toast('This story left the list after a refresh. Open it again from News.'); return closeArticle(); }
  if (act === 'back') return closeArticle();
  if (act === 'retry') return openArticle(a.id, true);
  if (act === 'listen') { reader.load(speechChunks(`${a.title}.\n\n${articleView.data?.summary || a.summary || ''}`), 'news'); reader.play(0); return; }
  if (act === 'more') {
    if (articleView.stage === 0) { articleView.stage = 1; renderArticle(a, articleView.data, false); return; }
    if (!articleUrlOk(a.url)) { toast('This story has no valid https link to open.'); return; }
    window.open(a.url, '_blank', 'noopener,noreferrer');                // the selected story's own link, only now
  }
}
function newsSources() {
  const p = news.prefs || {};
  $('#nsCity').value = p.city || ''; $('#nsRegion').value = p.region || 'IN'; $('#nsLang').value = p.language || 'en';
  $('#nsTopics').value = (p.topics || []).join(', ');
  $('#nsForYou').innerHTML = news.cats.filter((c) => !['foryou', 'local'].includes(c.id)).map((c) =>
    `<button class="chip${(p.for_you || []).includes(c.id) ? ' active' : ''}" data-fy="${esc(c.id)}">${esc(c.label)}</button>`).join('');
  const pubs = [...new Set(news.cats.flatMap((c) => c.publishers))].sort();
  const mark = (x) => (p.prioritized || []).includes(x) ? '★ ' : (p.hidden || []).includes(x) ? '✕ ' : '';
  $('#nsPubs').innerHTML = pubs.map((x) => `<button class="chip${mark(x) ? ' active' : ''}" data-pub="${esc(x)}">${mark(x)}${esc(x)}</button>`).join('');
  openSheet('newsSourcesSheet');
}
async function newsSaveSources() {
  const p = news.prefs || {};
  const body = { city: $('#nsCity').value, region: $('#nsRegion').value, language: $('#nsLang').value,
    for_you: [...$$('#nsForYou .chip.active')].map((b) => b.dataset.fy),
    topics: $('#nsTopics').value.split(',').map((t) => t.trim()).filter(Boolean),
    prioritized: p.prioritized || [], hidden: p.hidden || [] };
  try { news.prefs = await api('/news/prefs', { method: 'PUT', body }); closeSheet('newsSourcesSheet'); newsOpen(news.cat, true); }
  catch (e) { toast(`Not saved: ${e.message}`); }
}
function bindNews() {
  $('#newsCats').addEventListener('click', (e) => { const b = e.target.closest('[data-cat]'); if (b) { $('#newsQ').value = ''; newsOpen(b.dataset.cat); } });
  $('#newsSearchForm').addEventListener('submit', (e) => { e.preventDefault(); newsSearch($('#newsQ').value); });
  $('#newsBriefBtn').addEventListener('click', () => newsAi('briefing'));
  $('#newsAi').addEventListener('click', (e) => { const b = e.target.closest('button[data-naud]'); if (b) newsAudio(b.dataset.naud); });
  $('#newsReader').addEventListener('click', (e) => { const b = e.target.closest('[data-rd]'); if (b) articleAction(b.dataset.rd); });
  window.addEventListener('popstate', () => closeArticle(true));        // browser/phone Back closes the reader
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#newsReaderSheet').classList.contains('hidden')) closeArticle(); });
  $('#newsAi').addEventListener('change', (e) => { if (e.target.dataset.naud === 'rate') newsAudio('rate', e.target.value); });
  reader.onchange = () => { renderNewsAudio(); updateOrb(); onReaderChange(); };
  $('#newsSourcesBtn').addEventListener('click', () => (news.cats.length ? newsSources() : toast('News sources need the Abhify.AI app on your computer')));
  $('#nsCancel').addEventListener('click', () => closeSheet('newsSourcesSheet'));
  $('#nsSave').addEventListener('click', newsSaveSources);
  $('#nsForYou').addEventListener('click', (e) => e.target.closest('.chip')?.classList.toggle('active'));
  $('#nsPubs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-pub]'); if (!b) return; const x = b.dataset.pub, p = news.prefs;
    p.prioritized = p.prioritized || []; p.hidden = p.hidden || [];
    if (p.prioritized.includes(x)) { p.prioritized = p.prioritized.filter((y) => y !== x); p.hidden.push(x); }
    else if (p.hidden.includes(x)) p.hidden = p.hidden.filter((y) => y !== x); else p.prioritized.push(x);
    newsSources();
  });
  $('#tab-news').addEventListener('click', (e) => {
    // a tap on a story (not on one of its buttons or links) opens it in the app: the publisher's site never opens by itself
    const card = e.target.closest('.ncard[data-id]');
    if (card && !e.target.closest('button, a, [data-nact]')) { openArticle(card.dataset.id); return; }
    const b = e.target.closest('[data-nact]'); if (!b) return;
    if (b.dataset.nact === 'read') { openArticle(b.closest('[data-id]').dataset.id); return; }
    if (b.dataset.nact === 'close-ai') { if (reader.owner === 'news') reader.stop(); $('#newsAi').classList.add('hidden'); return; }
    const id = b.closest('[data-id]')?.dataset.id; const x = news.result?.articles.find((a) => a.id === id); if (!x) return;
    if (b.dataset.nact === 'summarize' || b.dataset.nact === 'explain') newsAi(b.dataset.nact, id);
    if (b.dataset.nact === 'save' && !news.saved.some((s) => s.id === id)) {
      news.saved.unshift({ id, title: x.title, url: x.url, publisher: x.publisher, published_at: x.published_at });
      store.setJson('abhify_news_saved', news.saved.slice(0, 200)); b.textContent = 'Saved'; toast('Saved to your reading list (this browser only)');
    }
    if (b.dataset.nact === 'share') { if (navigator.share) navigator.share({ title: x.title, url: x.url }).catch(() => {}); else navigator.clipboard?.writeText(`${x.title}\n${x.url}`).then(() => toast('Link copied')); }
  });
}

/* ---------- 5. INTERVIEW QUESTIONS ---------- */
function renderCategoryChips(containerSel, current, onPick) {
  const box = $(containerSel);
  box.innerHTML = CATEGORIES.map(([k, label]) =>
    `<button class="chip ${k === current ? 'active' : ''}" data-cat="${k}">${label}</button>`).join('');
  box.onclick = (e) => {
    const b = e.target.closest('[data-cat]'); if (!b) return;
    box.querySelectorAll('.chip').forEach((c) => c.classList.toggle('active', c === b));
    onPick(b.dataset.cat);
  };
}

/** The Question Bank: the questions written by the AI (newest first), then the curated ones. Generated questions are
 *  added to the bank, never instead of it. [state.qOrder] is the curated order (a refresh shuffles it). */
function visibleQuestions() {
  const curated = (state.qOrder || window.MOCK?.questions || []).filter((c) => !state.questions.some((g) => g.question === c.question));
  const pool = [...state.questions.map((q) => ({ ...q, ai: true })), ...curated];
  return state.category === 'all' ? pool : pool.filter((q) => q.category === state.category);
}
/** Refresh: the curated questions in a new order and the list re-drawn; category, difficulty and generated questions stay. */
let qRefreshing = false;
function refreshQuestions() {
  if (qRefreshing) return Promise.resolve();
  qRefreshing = true; $('#qRefresh').disabled = true;
  state.qOrder = [...(window.MOCK?.questions || [])].sort(() => Math.random() - 0.5);
  renderQuestions();
  $('#qStatus').textContent = `Refreshed · ${visibleQuestions().length} questions${state.category === 'all' ? '' : ' in this category'}.`;
  return new Promise((r) => setTimeout(() => { qRefreshing = false; $('#qRefresh').disabled = false; r(); }, 300));
}

function renderQuestions() {
  const qs = visibleQuestions();
  $('#questionList').innerHTML = qs.length ? qs.map((q, i) => `
    <article class="card">
      <div class="q-head">
        <span class="q-cat">${esc((CATEGORIES.find(([k]) => k === q.category) || [0, q.category])[1]).toUpperCase()}</span>
        <span class="stars" title="${esc(q.difficulty)}">${stars(q.difficulty)}</span>${q.ai ? ' <span class="q-ai" title="Written by the AI: check the answer">AI</span>' : ''}
      </div>
      <p class="q-text">${esc(q.question)}</p>
      <button class="btn btn-primary btn-block" data-action="answer" data-i="${i}">Show answer</button>
      <div class="answer" id="ans-${i}">
        ${esc(q.answer)}
        ${q.keyPoints?.length ? `<ul>${q.keyPoints.map((k) => `<li>${esc(k)}</li>`).join('')}</ul>` : ''}
      </div>
    </article>`).join('')
    : `<p class="empty">No questions in this category yet.<br>Tap <b>✨ Generate</b> to create some with AI.</p>`;
}

async function generateQuestions() {
  if (state.busy.questions) return;
  if (!state.online) { toast('📴 Offline: showing saved questions'); renderQuestions(); return; }
  state.busy.questions = true;
  const btn = $('#genQuestions'); btn.disabled = true; btn.textContent = '⏳ Thinking…';
  $('#questionList').insertAdjacentHTML('afterbegin', skeleton(1));
  try {
    const data = await api('/generate-question', {
      method: 'POST', timeout: 240000,
      body: {
        category: state.category, difficulty: $('#difficulty').value || null, count: 3,
        user_id: state.userId, exclude: state.questions.slice(0, 20).map((q) => q.question),
      },
    });
    state.questions = [...data.questions, ...state.questions].slice(0, 40);   // newest first
    store.setJson(LS.questions, state.questions);
  } catch (e) {
    toast(`Couldn't generate questions: ${e.message}`);
  } finally {
    state.busy.questions = false; btn.disabled = false; btn.textContent = '✨ Generate';
    renderQuestions();
  }
}

/* ---------- 5b. PULL TO REFRESH (career milestone) ----------
   On touch screens, pulling down at the top of News, the Question Bank or MCQs refreshes only that section. The browser's
   own pull-to-reload is switched off in CSS (overscroll-behavior), so the page, navigation, filters and progress stay.
   Not started from text fields, horizontal chip rows or a scrolled inner list; never while text is selected; one at a time. */
const PTR_TARGETS = {
  news: () => (news.query ? newsSearch(news.query) : newsOpen(news.cat, true)),
  interview: () => refreshQuestions(),
  mcq: () => startQuiz('refresh'),
};
const PTR_DISTANCE = 90;
/** True when nothing between [el] and the page is scrolled down (a pull inside a scrolled list scrolls the list). */
function ptrAtTop(el) {
  for (let n = el; n && n !== document.body; n = n.parentElement) if (n.scrollTop > 0) return false;
  return (document.scrollingElement?.scrollTop || 0) <= 0;
}
function bindPullToRefresh() {
  const ind = $('#ptr'), txt = $('#ptrText');
  let y0 = null, dy = 0, busy = false;
  const reset = () => { y0 = null; dy = 0; if (!busy) { ind.classList.add('hidden'); ind.style.transform = ''; } };
  document.addEventListener('touchstart', (e) => {
    const ok = PTR_TARGETS[current] && !busy && e.touches.length === 1 && !document.querySelector('.sheet-backdrop:not(.hidden)')
      && !e.target.closest('input, textarea, select, [contenteditable], .scroll-x, .chips, .launcher') && ptrAtTop(e.target);
    y0 = ok ? e.touches[0].clientY : null; dy = 0;
  }, { passive: true });
  document.addEventListener('touchmove', (e) => {
    if (y0 == null) return;
    dy = e.touches[0].clientY - y0;
    if (dy <= 0 || String(window.getSelection?.() || '')) { reset(); return; }
    // pulling down at the very top: nothing to scroll, so the gesture is ours. Without this the browser takes it over
    // (its own pull-to-reload, or a touchcancel that ended our pull: found in the live test). Scrolling up is untouched.
    if (e.cancelable) e.preventDefault();
    ind.classList.remove('hidden');
    ind.style.transform = `translateY(${Math.min(dy / 2, 60)}px)`;
    txt.textContent = dy > PTR_DISTANCE ? 'Release to refresh' : 'Pull to refresh';
  }, { passive: false });
  document.addEventListener('touchend', async () => {
    if (y0 == null) return;
    const go = dy > PTR_DISTANCE, target = PTR_TARGETS[current];
    y0 = null;
    if (!go || !target) { reset(); return; }
    busy = true; ind.classList.add('busy'); txt.textContent = 'Refreshing…';
    try { await target(); txt.textContent = 'Updated'; } catch { txt.textContent = "Couldn't refresh: pull again to retry"; }
    setTimeout(() => { busy = false; ind.classList.remove('busy'); reset(); }, 700);
  });
  document.addEventListener('touchcancel', reset);
}

/* ---------- 6. MCQ PRACTICE (career milestone) ----------
   Learning topics (built-in categories, /generate-mcq) or personalised practice (/career/mcq: your resume or a document
   from the knowledge folder, any topic, or both). Batches on demand: "Generate more" adds one, "Refresh" replaces the
   questions not answered yet; answers and progress always stay. A tap on an option is the answer: feedback right away.
   Every AI question says its answer is AI-generated, not independently verified. */
const MCQ_AI = 'AI-generated answer · not independently verified: check it if it matters';
function mcqSettings() {
  const mode = $('#mcqMode').value;
  return { mode, document: $('#mcqDoc').value || null, topic: $('#mcqTopic').value.trim(), level: $('#mcqLevel').value,
    difficulty: $('#mcqDiff').value, count: +$('#mcqCount').value };
}
async function mcqSources() {
  if (!state.online) return;
  try {
    const { documents } = await api('/tasks/sources');
    const keep = $('#mcqDoc').value;
    $('#mcqDoc').innerHTML = documents.length ? documents.map((d) => `<option ${d === keep ? 'selected' : ''}>${esc(d)}</option>`).join('')
      : '<option value="">Add your resume to the knowledge folder first</option>';
  } catch { /* phone or offline: learning topics still work */ }
}
function mcqModeChanged() {
  const m = $('#mcqMode').value, personal = m !== 'category';
  $('#mcqDoc').classList.toggle('hidden', !['document', 'mixed'].includes(m));
  $('#mcqTopic').classList.toggle('hidden', !['topic', 'mixed'].includes(m));
  ['#mcqLevel', '#mcqDiff', '#mcqCount'].forEach((id) => $(id).classList.toggle('hidden', !personal));
  $('#mcqChips').classList.toggle('hidden', personal);
  if (personal) mcqSources();
}
/** One batch from the right source. [avoid]: questions already shown (never repeated). */
async function mcqBatch(avoid) {
  const s = mcqSettings();
  if (s.mode === 'category') {
    const data = await api('/generate-mcq', { method: 'POST', timeout: 240000, body: { category: state.mcqCategory, count: 5, user_id: state.userId, exclude: avoid } });
    return { items: data.mcqs.map((m) => ({ ...m, ai: true, verification: MCQ_AI })), dropped: {} };
  }
  const body = { ...s, avoid, model: state.chatModel || null };
  const r = await api('/career/mcq', { method: 'POST', timeout: 240000, body });
  state.quiz.scope = r.scope;
  return { items: r.questions.map((q) => ({ key: q.key, question: q.q, options: q.options, correctAnswer: q.answer, explanation: q.explanation,
    category: q.topic, topic: q.topic, difficulty: q.difficulty, quote: q.quote, verification: q.verification, ai: true, career: true })), dropped: r.dropped };
}
/** [how]: 'new' (start), 'more' (add a batch), 'refresh' (replace unanswered). One request at a time; a failure keeps what's there. */
async function startQuiz(how = 'new') {
  if (state.busy.mcq) return;
  const q = state.quiz;
  if (how !== 'new' && !q.items?.length) how = 'new';
  state.busy.mcq = true; $('#mcqStart').disabled = $('#mcqRefresh').disabled = true;
  $('#mcqStatus').textContent = how === 'refresh' ? 'Refreshing the questions you haven\'t answered…' : 'Writing questions with AI…';
  if (how === 'new') $('#mcqBox').innerHTML = skeleton(1);
  let batch = null, err = null;
  if (state.online) {
    try { batch = await mcqBatch(how === 'new' ? [] : q.items.map((m) => m.question)); } catch (e) { err = e.message; }
  } else err = 'offline';
  if (batch && !batch.items.length) { err = 'No usable question in this batch' + mcqDropped(batch.dropped) + '. Try again, or choose another model.'; batch = null; }
  if (batch) {
    if (how === 'new') state.quiz = { items: batch.items, index: 0, answers: {}, selected: null, scope: state.quiz.scope };
    else {
      const keep = q.items.filter((_, i) => i in q.answers), answers = {};
      keep.forEach((m) => { answers[keep.indexOf(m)] = q.answers[q.items.indexOf(m)]; });
      const base = how === 'refresh' ? keep : q.items;
      state.quiz = { ...q, items: [...base, ...batch.items], answers: how === 'refresh' ? answers : q.answers,
        index: how === 'refresh' ? keep.length : (q.index in q.answers ? q.items.length : q.index), selected: null };
    }
    $('#mcqStatus').textContent = `${batch.items.length} new question${batch.items.length === 1 ? '' : 's'}${mcqDropped(batch.dropped, true)}. Your progress is kept.`
      + (batch.items.length < Math.ceil(mcqSettings().count / 2) && mcqSettings().mode === 'document'
        ? ' This document has been practised a lot: try "Resume + topic" or "Any topic" for more variety.' : '');
  } else if (how === 'new' && $('#mcqMode').value === 'category') {              // offline or AI down: saved or built-in questions
    const saved = store.json(LS.mcqs, []);
    state.quiz = { items: saved.length ? saved : (window.MOCK?.mcqs || []), index: 0, answers: {}, selected: null };
    $('#mcqStatus').textContent = `Using saved questions (${err === 'offline' ? 'offline' : err}).`;
  } else $('#mcqStatus').textContent = `⚠ ${err === 'offline' ? 'Personalised questions need the Abhify.AI app on this computer.' : err} Your questions and progress are unchanged.`;
  if (batch && $('#mcqMode').value === 'category') store.setJson(LS.mcqs, state.quiz.items.slice(-20));
  state.busy.mcq = false; $('#mcqStart').disabled = $('#mcqRefresh').disabled = false;
  renderMCQ();
}
function mcqDropped(d, short = false) {
  const n = Object.values(d || {}).reduce((a, b) => a + b, 0);
  return n ? (short ? ` (${n} failed the checks and were left out)` : ` (${Object.entries(d).map(([k, v]) => `${v} ${k}`).join(', ')})`) : '';
}

function renderMCQ() {
  const { items = [], index = 0, answers = {} } = state.quiz;
  const box = $('#mcqBox');
  if (!items.length) { box.innerHTML = '<p class="empty">Choose what to practise and press <b>Start</b>.</p>'; return; }
  if (index >= items.length) {                                   // end of the questions so far
    const right = items.filter((m, i) => answers[i] === m.correctAnswer).length;
    box.innerHTML = `
      <div class="card done">
        <div class="big">${right}/${items.length}</div>
        <p>${right === items.length ? `Perfect score${displayName() ? `, ${esc(displayName())}` : ''}! 🎉` : `Nice work${displayName() ? `, ${esc(displayName())}` : ''}! Keep going 💪`}</p>
        <div class="mcq-controls"><button class="btn btn-primary" data-action="more-quiz">✨ Generate more</button><button class="btn btn-ghost" data-action="new-quiz">Start over</button></div>
      </div>`;
    return;
  }
  const m = items[index], answered = index in answers, sel = answered ? answers[index] : null, shown = answered || $('#mcqReview').checked;
  box.innerHTML = `
    <div class="card">
      <div class="mcq-stats"><span>Question ${index + 1} of ${items.length}${m.topic ? ` · ${esc(m.topic)}` : ''}</span><span>Score: ${state.progress.mcq_correct}/${state.progress.mcq_total}</span></div>
      <div class="bar"><span style="width:${((index + (answered ? 1 : 0)) / items.length) * 100}%"></span></div>
      <p class="mcq-q">${esc(m.question)}</p>
      <div class="options">
        ${m.options.map((o, i) => {
          let cls = 'option';
          if (shown) cls += i === m.correctAnswer ? ' correct' : i === sel ? ' wrong' : '';
          return `<button class="${cls}" data-action="pick" data-i="${i}" ${answered ? 'disabled' : ''} aria-label="Answer ${'ABCD'[i]}: ${esc(o)}">
                    <span class="letter">${'ABCD'[i]}</span><span>${esc(o)}</span></button>`;
        }).join('')}
      </div>
      ${shown ? `<div class="feedback ${!answered ? '' : sel === m.correctAnswer ? 'ok' : 'bad'}" role="status">
          <strong>${!answered ? `Answer: ${'ABCD'[m.correctAnswer]}` : sel === m.correctAnswer ? '✅ Correct!' : `❌ Incorrect: you chose ${'ABCD'[sel]}. The answer is ${'ABCD'[m.correctAnswer]}) ${esc(m.options[m.correctAnswer])}.`}</strong>
          ${esc(m.explanation)}
          ${m.quote ? `<blockquote>From your document: “${esc(m.quote)}”</blockquote>` : ''}
          ${m.ai ? `<small class="mcq-ai">${esc(m.verification || MCQ_AI)}</small>` : '<small class="muted">Built-in question.</small>'}</div>` : ''}
      <div class="mcq-controls">
        <button class="btn btn-ghost" data-action="prev" ${index === 0 ? 'disabled' : ''}>← Prev</button>
        ${answered ? `<button class="btn btn-primary" data-action="next">${index === items.length - 1 ? 'Next batch →' : 'Next →'}</button>`
          : '<span class="muted small">Tap an option to answer</span>'}
      </div>
    </div>`;
}

/** A tap on an option: recorded once, feedback shown immediately. */
function answerMCQ(i) {
  const q = state.quiz, m = q.items[q.index];
  if (!m || q.index in q.answers) return;                       // count each question once
  q.answers[q.index] = i;
  const correct = i === m.correctAnswer;
  recordProgress({ kind: 'mcq', category: m.category, correct, item: m.question });
  if (m.career) api('/career/mcq/answer', { method: 'POST', body: { key: m.key, topic: m.topic || '', difficulty: m.difficulty || 'medium', scope: q.scope || '', correct } }).catch(() => {});
  renderMCQ();
}
function submitMCQ() { if (state.quiz.selected != null) answerMCQ(state.quiz.selected); }

/* ---------- 7. CHAT + KNOWLEDGE BASE ---------- */
function addMsg(role, html) {
  const log = $('#chatLog');
  const el = document.createElement('div');
  el.className = `msg ${role}`;
  el.innerHTML = `<div class="bubble">${html}</div>`;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  return el;
}

/** 6.1: an error or a stopped answer offers Retry (the same question again, in the same place). */
function chatRetryHtml(text, regenerate = false) {
  return `<button type="button" class="tool-btn chat-retry" data-retry="${esc(text)}"${regenerate ? ' data-regen="1"' : ''}>↻ Retry</button>`;
}

async function sendChat(text, { speakAnswer = false, regenerate = false, reuse = null, refreshLive = false, summary = false, interrupt = false, routed = false } = {}) {
  if (!store.get('abhify_has_chatted')) { store.set('abhify_has_chatted', '1'); $('#homeHero')?.classList.add('compact'); }   // 8.10: compact Home after the first chat
  text = String(text || '').trim();
  if (text && state.busy.chat && interrupt && state.chatCtrl) {           // 8.13 two-way voice: you spoke again, so the running answer stops
    state.chatCtrl.interrupted = true; state.chatCtrl.abort();
    for (let k = 0; k < 60 && state.busy.chat; k++) await new Promise((r) => setTimeout(r, 50));
  }
  if (!text || state.busy.chat) return;
  // 10.4.0-dev.2 (H3): text from your transcripts and images (Ask in chat) is private. It never goes online: with an online
  // model chosen, say so and ask first; the model on this computer answers instead, and nothing is looked up online.
  const media = mediaKindOf(text);
  if (media && state.engine !== 'device' && isOnlineModel(state.chatModel)) {
    const what = media === 'image' ? 'text read from your image' : 'your transcript';
    const ok = confirm(`This message contains ${what}.\n\nThe AI Privacy Firewall keeps it on this computer, so ${modelName(state.chatModel)} will not see it. `
      + `The model on this computer answers instead, and nothing is looked up online.\n\nOK = answer on this computer · Cancel = don't send`);
    if (!ok) { const box = $('#chatText'); if (box && !box.value) { box.value = text; box.dispatchEvent(new Event('input')); } return; }
  }
  if (speakAnswer && shouldSpeak(speakAnswer)) prepareBargeMic();        // 8.13: listening for an interruption starts at once
  switchTab('chat');
  const fileIds = state.engine === 'device' ? [] : chatFileIds();        // 8.11: files attached to this chat
  if (!reuse) addMsg('user', esc(text));
  if (!reuse && summary) [...$$('#chatLog .msg.user .bubble')].pop().innerHTML = `📎 ${esc(state.chatFiles.filter((f) => f.status === 'ready').map((f) => f.name).join(', '))}: summarise`;   // 8.11: short label
  // 10.3 (P5–P7): typed and spoken requests are understood the same way first: a question when unsure, delete = find and open
  // (Abhi deletes nothing), honest "can't", web vs your own things, follow-ups for online models shown to you before sending
  const routeTo = !reuse && !regenerate && !routed && !summary ? await assistRoute(text, speakAnswer) : null;
  if (routeTo === 'handled') return;
  const direct = routed || routeTo === 'chat';
  if (!reuse && !regenerate && !direct && await commandCenter(text, speakAnswer)) return;   // 10.0 dev.3: open a page, search, or a proposal
  if (!reuse && !regenerate && !direct && await abhiAction(text)) return;          // 7.8: Abhi actions (off unless you turned them on)
  if (!reuse && !regenerate && !direct && await agentOffer(text, speakAnswer)) return;   // 9.7: "ask the research agent to …" offers a workflow
  if (state.engine === 'device') return deviceChat(text, { speakAnswer });
  $$('#chatLog .msg-regen').forEach((b) => b.remove());                 // 6.1: only the newest answer offers Regenerate
  if (!state.online) {
    const el = reuse || addMsg('bot', '');
    el.querySelector('.bubble').innerHTML = '<p>📴 I\'m offline right now. Chat needs the AI backend. News, interview questions and quizzes still work from saved content.</p>'
      + chatRetryHtml(text, regenerate);
    return;
  }
  state.busy.chat = true; updateOrb();
  const typing = reuse || addMsg('bot', '');
  if (reuse) $('#chatLog').scrollTop = $('#chatLog').scrollHeight;
  const bubble = typing.querySelector('.bubble');
  bubble.innerHTML = '<span class="typing" role="status" aria-label="Abhi is thinking"><span></span><span></span><span></span></span> <button type="button" class="mini-btn chat-stop" aria-label="Stop the answer">■</button>';
  const ctrl = new AbortController(); state.chatCtrl = ctrl;
  const feed = shouldSpeak(speakAnswer) && reader.ok ? speechFeed(reader, speakAnswer ? 'voice' : 'answer') : null;   // 8.13
  const stopBtn = () => '<button type="button" class="mini-btn chat-stop" aria-label="Stop the answer" title="Stop">■</button>';
  bubble.onclick = (e) => { if (e.target.closest('.chat-stop')) ctrl.abort(); };   // one handler per bubble, also while streaming
  let data = null, acc = '', paint = 0, liveTop = '';
  try {
    const body = { message: text, thread_id: state.threadId };
    if (refreshLive) body.refresh_live = true;                             // Refresh on an answer: fetch live sources again
    if (state.chatModel) body.model = state.chatModel;                     // dev.8: checked by the backend, never swapped
    if (state.project) body.project_id = state.project.id;                 // a project chat: its instructions and documents only
    const focusSel = $('#focusSel'); if (focusSel && focusSel.value !== 'auto') body.focus = focusSel.value;   // 5.2: same focuses as Android (6.1: + modes)
    // 9.0 Ask before sending online: when Auto routing would send this message to a cloud model, ask first (provider, why, what
    // is sent). No = answered on this computer. The backend never routes online without this OK while "Ask" is on.
    if (!state.chatModel && !regenerate && !media && prov.data?.router?.auto) {
      try {
        const chk = await api('/router/check', { method: 'POST', body: { message: text, focus: body.focus || 'auto', thread_id: state.threadId }, timeout: 8000 });
        if (chk.route && chk.ask) {
          const lim = chk.usage?.limit ? `${chk.usage.count} of ${chk.usage.limit}` : `${chk.usage?.count ?? 0} (no limit)`;
          const ok = confirm(`Send this question online?\n\n${chk.label}: ${chk.why}.\nSent: ${chk.sent}. The AI Privacy Firewall found nothing personal in it.\nOnline requests today: ${lim}.\n\nOK = send online · Cancel = answer on this computer`);
          if (ok) body.online_ok = true; else body.local_only = true;
        }
      } catch { body.local_only = true; }                                // can't check: stays on this computer
    }
    // 9.3 B.1 Search "Ask every time": before anything is looked up online, show where it goes and the exact words or values.
    // No = answered on this computer. The server never looks anything up in this mode without this OK.
    try {
      const sc = await api('/search/check', { method: 'POST', body: { message: text, focus: body.focus || 'auto' }, timeout: 8000 });
      if (sc.ask && sc.external && sc.external.length) {
        const what = { web: 'Web search', news: 'News', weather: 'Weather', fx: 'Exchange rate' };
        const lines = sc.external.map((x) => `• ${what[x.category] || x.category}: ${x.to}\n   Sent: "${x.sent}"`).join('\n');
        const ok = confirm(`Look this up online?\n\n${lines}\n\nThe AI Privacy Firewall found nothing personal in it; nothing else from this computer is sent.\n\nOK = look it up · Cancel = answer on this computer`);
        if (ok) body.search_ok = true; else body.search_local = true;
      }
    } catch { /* can't check (e.g. a guest device): with "Ask every time" the server then looks nothing up */ }
    if (regenerate && state.threadId) body.regenerate = true;              // 6.1: the new answer replaces the last one in history
    if (fileIds.length) body.files = fileIds;                              // 8.11: read on this computer only
    if (media) {                                                            // 10.4.0-dev.2 (H3): see the start of sendChat
      body.media_kind = media; body.local_only = true;
      if (isOnlineModel(state.chatModel)) delete body.model;           // the model on this computer answers (asked above)
    }
    // The answer is shown while it is written (/chat/stream); a server that can't stream (guest device, older app) answers in one piece.
    try {
      await apiStream('/chat/stream', body, (ev) => {
        if (ev.type === 'live') {                                         // real-time: shown before the answer is written
          liveTop = liveIndicatorHtml(ev);
          if (!acc) bubble.innerHTML = liveTop + '<span class="typing"><span></span><span></span><span></span></span> ' + stopBtn();
        } else if (ev.type === 'token') {
          acc += ev.text;
          feed?.feed(acc);                                                // 8.13: the first sentence is read while the rest is written
          if (!paint) paint = requestAnimationFrame(() => {
            paint = 0;
            const open = ((acc.match(/```/g) || []).length % 2) ? '\n```' : '';        // an unfinished code block renders as one
            bubble.innerHTML = liveTop + md(acc + open) + '<span class="caret" aria-hidden="true"></span>' + stopBtn();
            $('#chatLog').scrollTop = $('#chatLog').scrollHeight;
          });
        } else if (ev.type === 'model_command') applyModelCommand(ev);   // 8.11: "switch to Groq and …": switched first, then answered
        else if (ev.type === 'done') data = ev;
        else if (ev.type === 'error') throw Object.assign(new Error(ev.message), { useModel: ev.use_model || null });   // 9.6 dev.4 (D4)
      }, ctrl.signal);
    } catch (e) {
      if ([403, 404, 405].includes(e.status)) data = await api('/chat', { method: 'POST', timeout: 240000, body });
      else throw e;
    }
    cancelAnimationFrame(paint);
    if (!data) throw new Error(acc ? 'The answer was interrupted before it finished.' : 'No answer was received.');
    const sp = data.stats;                                            // 10.2 (P5): Ollama's own numbers for this answer (numbers only)
    if (sp && Number.isFinite(sp.tokens_per_second)) perfMark('model', sp.tokens_per_second, { model: sp.model || data.served_by || data.model || '',
      ttft_s: Math.round(((sp.load_seconds || 0) + (sp.prompt_seconds || 0)) * 100) / 100, total_s: sp.total_seconds, load_s: sp.load_seconds });
    state.threadId = data.thread_id; store.set(LS.thread, data.thread_id);
    if (data.model_command) applyModelCommand(data.model_command); else if (data.model_switch) applyModelCommand(data.model_switch); else rememberThreadModel();   // 7.0; 8.11
    if (data.model_notice) toast(data.model_notice, 7000);
    if (data.online_search) toast(`🌐 ${data.online_search}`, 6000, 'info');   // 9.0
    // 7.0: the tag shows the model Ollama reports in its own response (served_by); the app's own replies carry no model tag
    bubble.innerHTML = data.model_command
      ? `<div class="app-reply" role="status">${md(data.answer)}</div>`             // 7.0: the app's own reply (no model, no answer tools)
      : botHtml(data.answer, data.tools_used, data.sources, data.served_by || data.model, data.stats, data.focus, data.context, data.live, text)
        + (data.adaptive?.reason ? `<p class="muted small adaptive-note" title="Settings → Adaptive AI">⚡ ${esc(data.adaptive.reason)}</p>` : '')   // 8.8
        + (data.cloud_disclosure ? `<p class="muted small cloud-note" role="note">☁ ${esc(data.cloud_disclosure)}</p>` : '')   // 9.3 B.1
        + msgTools(data.answer, { text, regen: !data.guest }) + followUps(data.answer, data.focus) + actionBar(data.answer);
    if (feed) feed.finish(data.answer, acc); else if (shouldSpeak(speakAnswer)) speak(data.answer);
    lastTurn = { q: text, a: String(data.answer || '') };              // 10.3 (P7): for "which one is faster?" 
  } catch (e) {
    cancelAnimationFrame(paint); paint = 0;                              // a pending paint must not overwrite the message below
    if (!ctrl.interrupted) feed?.cancel();
    bubble.innerHTML = (ctrl.interrupted ? '<p>↪ Interrupted: you asked something new. Nothing from this answer was saved.</p>'
      : e.name === 'AbortError'
      ? `<p>■ Stopped. Nothing from this answer was saved${regenerate ? '; the previous answer is still in your history' : ''}.</p>`
      : `<p>⚠️ ${esc(e.message === 'offline' ? 'Lost connection to the backend.' : e.message)}</p>`
        + (e.useModel ? `<p><button type="button" class="btn btn-sm btn-primary" data-use-model="${esc(e.useModel)}">Use ${esc(e.useModel)} (worked last time)</button></p>` : ''))
      + chatRetryHtml(text, regenerate);
  } finally {
    state.busy.chat = false; updateOrb(); if (state.chatCtrl === ctrl) state.chatCtrl = null;
    $('#chatLog').scrollTop = $('#chatLog').scrollHeight;
  }
}

/* 8.13 (owner: "while the opening shows, load the model and the rest, so Home is ready"): when this computer's backend is found,
   the chat's model is warmed once (the same /chat/warm the microphone uses) and the opening is told it may end. Only with the
   computer's own AI (not the Web app, not on-device, not a guest device); the opening never waits more than 4.5 s. */
function startupReady(why) {
  if (window.abhifyReady) return;
  window.abhifyReady = true; document.documentElement.classList.add('ready-now');
  const s = document.getElementById('launchStatus'); if (s) s.textContent = why === 'timeout' ? 'Almost ready…' : 'Ready';
}
function warmAtStartup() {
  const s = document.getElementById('launchStatus');
  const showing = Boolean(document.getElementById('launch')) && document.documentElement.classList.contains('intro');
  if (PLATFORM === 'web' || state.engine === 'device' || state.remote || !state.models.list.length) { startupReady('nothing'); return; }
  if (s && showing) s.textContent = 'Loading your AI model…';
  lastWarm = Date.now();
  const warm = api('/chat/warm', { method: 'POST', body: { model: state.chatModel || null, whisper: false }, timeout: 120000 }).catch(() => { lastWarm = 0; });
  if (!showing) { startupReady('late'); return; }
  Promise.race([warm, new Promise((r) => setTimeout(r, 2500))]).then(() => startupReady('warm'));   // ready, or the model keeps loading behind Home
}

/* 8.13 (owner: "when the application is open it loads the model, otherwise free up the memory"):
   - Windows app: this window tells this computer's Abhify.AI it is open (every minute, and when it closes). While a window is
     visible the chat model is kept ready; when none is left, the backend releases the models it loaded (memory_saver.py).
   - On-device AI (Web app, or "on this device"): after 5 minutes in a hidden tab the model's memory is freed; it loads again
     when the tab is shown (the files stay downloaded). */
const PRESENCE_ID = newId().slice(0, 16);
const DEVICE_RELEASE_MS = 5 * 60 * 1000;
let deviceReleaseTimer = 0;
function presence(st) {
  if (PLATFORM === 'web' || state.apiBase === null || state.remote) return;
  const body = JSON.stringify({ id: PRESENCE_ID, state: st, model: state.chatModel || null });
  try { fetch(state.apiBase + '/system/presence', { method: 'POST', keepalive: true, headers: authHeaders({ 'Content-Type': 'application/json' }), body }).catch(() => {}); } catch { /* offline */ }
}
function initMemorySaver() {
  presence(document.hidden ? 'hidden' : 'visible');
  setInterval(() => presence(document.hidden ? 'hidden' : 'visible'), 60000);
  document.addEventListener('visibilitychange', () => {
    presence(document.hidden ? 'hidden' : 'visible');
    clearTimeout(deviceReleaseTimer);
    const d = state.device;
    if (document.hidden && d?.ready && !state.busy.chat) {
      deviceReleaseTimer = setTimeout(async () => {
        if (!document.hidden || state.busy.chat) return;
        try { (await onDevice()).release(); d.ready = false; renderDevice(); } catch { /* still loaded: nothing lost */ }
      }, DEVICE_RELEASE_MS);
    } else if (!document.hidden && state.engine === 'device' && d?.downloaded && !d.ready && !d.loading) setupDevice().catch(() => {});   // back: load again
  });
  window.addEventListener('pagehide', () => presence('closed'));
}

/* Voice warm-up: when the microphone starts, the model that will answer (the chat's own choice, never another) and, in
   Private voice mode, Whisper are loaded while you speak, so the answer doesn't wait for a cold load. At most once a minute. */
let lastWarm = 0;
function warmForVoice(whisper) {
  if (state.engine === 'device' || state.apiBase === null || Date.now() - lastWarm < 60000) return;
  lastWarm = Date.now();
  api('/chat/warm', { method: 'POST', body: { model: state.chatModel || null, whisper }, timeout: 120000 }).catch(() => { lastWarm = 0; });
}

/* Project chat: the chat uses one project's instructions and documents (shown as a chip; ✕ leaves the project). */
function setChatProject(p) {
  state.project = p ? { id: p.id, name: p.name } : null;
  store.set('abhify_project', p ? JSON.stringify(state.project) : '');
  $('#projectChip').classList.toggle('hidden', !p);
  $('#projectLabel').textContent = p ? p.name : '';
}

async function uploadKnowledge(file) {
  if (!file) return;
  if (!state.online) { toast('📴 Uploading needs the backend'); return; }
  toast(`Uploading ${file.name}…`, 60000);
  const form = new FormData(); form.append('file', file);
  try {
    const r = await api('/knowledge/upload?background=true', { method: 'POST', form, timeout: 300000 });
    if (r.id && r.state) { watchUpload(r); return; }                    // 8.13: indexed in the background, with progress
    toast(`✅ Added ${r.filename} (${r.chunks} chunks)`);                // an older backend answers when it's done
    if (r.total_chunks != null) $('#kbInfo').textContent = `📚 ${r.total_chunks} chunks`;
    addMsg('bot', `📚 I've learned <b>${esc(r.filename)}</b>. Ask me anything about it!`);
  } catch (e) { toast(`Upload failed: ${e.message}`, 9000, 'err'); }
}
/* 8.13 (owner): large documents take minutes to index; the progress is shown (here, and in Knowledge) while you keep working. */
const uploadJobs = new Map();
function uploadLine(j) { return `Indexing ${j.filename}: ${j.total ? `${j.percent}% (${j.done.toLocaleString()} of ${j.total.toLocaleString()} parts)` : 'reading…'} · you can keep working`; }
function watchUpload(job) {
  uploadJobs.set(job.id, job); renderUploadJobs();
  const tick = async () => {
    let j; try { j = await api(`/knowledge/upload/jobs/${job.id}`, { timeout: 10000 }); } catch { setTimeout(tick, 3000); return; }
    uploadJobs.set(j.id, j); renderUploadJobs();
    if (j.state === 'indexing') { toast(uploadLine(j), 2500, 'info'); setTimeout(tick, 1500); return; }
    uploadJobs.delete(j.id); renderUploadJobs();
    if (j.state === 'done') {
      toast(j.duplicate ? `${j.filename} was already in Knowledge` : `✅ Added ${j.filename} (${j.chunks.toLocaleString()} parts)`, 6000, 'ok');
      if (!j.duplicate) addMsg('bot', `📚 I've learned <b>${esc(j.filename)}</b>. Ask me anything about it!`);
      if (!$('#knowledgeSheet')?.classList.contains('hidden')) refreshKnowledge(true);
    } else toast(`Couldn't add ${j.filename}: ${j.error || 'indexing failed'}`, 12000, 'err');
  };
  setTimeout(tick, 800);
}
function renderUploadJobs() {
  const box = $('#kUploadJobs'); if (!box) return;
  const jobs = [...uploadJobs.values()].filter((j) => j.state === 'indexing');
  box.innerHTML = jobs.map((j) => `<div class="upload-job" role="status"><div class="small">${esc(uploadLine(j))}</div>
    <div class="progress"><span style="width:${j.percent || 2}%"></span></div></div>`).join('');
}

/* ---------- 8.11 Files in Chat: attach PDF, DOCX, TXT, MD, CSV, XLSX or PPTX; Abhi summarises them and answers from them ----------
   The file is read by the backend on this computer and kept for 24 hours (or until removed, or the chat is deleted). It is not
   added to Knowledge or memory and never goes online (an online model is refused with an explanation). Each chip shows
   reading → ready (or the reason it failed) with Cancel / Retry / Remove. */
const CHAT_FILE_EXT = /\.(pdf|docx|txt|md|markdown|csv|xlsx|pptx)$/i;
state.chatFiles = [];
let chatFileKey = 0;
function renderChatFiles() {
  const box = $('#chatFiles'); if (!box) return;
  box.classList.toggle('hidden', !state.chatFiles.length);
  box.innerHTML = state.chatFiles.map((f) => {
    const icon = f.status === 'ready' ? '📄' : f.status === 'error' ? '⚠️' : '<span class="spin" aria-hidden="true"></span>';
    const info = f.status === 'ready' ? `${esc(f.kind)} · ${f.parts} part${f.parts === 1 ? '' : 's'}` : f.status === 'error' ? esc(f.error) : 'Reading…';
    return `<span class="file-chip ${f.status}" data-fkey="${f.key}" title="${esc(f.name)}${f.warnings?.length ? ' · ' + esc(f.warnings.join(' ')) : ''}">${icon}
      <span class="file-name">${esc(f.name)}</span><span class="muted small">${info}</span>
      ${f.status === 'error' && f.file ? `<button type="button" class="mini-btn" data-fretry="${f.key}" aria-label="Retry ${esc(f.name)}">↻</button>` : ''}
      <button type="button" class="mini-btn" data-fremove="${f.key}" aria-label="${f.status === 'reading' ? 'Cancel' : 'Remove'} ${esc(f.name)}">✕</button></span>`;
  }).join('');
}
async function uploadChatFile(f) {
  f.status = 'reading'; f.error = ''; f.ctrl = new AbortController(); renderChatFiles();
  const form = new FormData(); form.append('file', f.file); if (state.threadId) form.append('thread_id', state.threadId);
  try {
    const res = await fetch(state.apiBase + '/chat/files', { method: 'POST', body: form, signal: f.ctrl.signal, headers: authHeaders({}) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    Object.assign(f, { status: 'ready', id: data.id, kind: data.kind, parts: data.parts, warnings: data.warnings || [] });
  } catch (e) {
    if (e.name === 'AbortError') { state.chatFiles = state.chatFiles.filter((x) => x !== f); renderChatFiles(); return false; }
    Object.assign(f, { status: 'error', error: e instanceof TypeError ? 'Lost connection to the backend.' : e.message });
  }
  renderChatFiles();
  return f.status === 'ready';
}
async function attachChatFiles(list) {
  if (state.engine === 'device' || state.apiBase === null || !state.online) { toast('Files in Chat need the Abhify app on this computer (the backend).'); return; }
  const files = [...list].filter((file) => {
    if (CHAT_FILE_EXT.test(file.name)) return true;
    toast(/\.doc$/i.test(file.name) ? 'Old Word (.doc) files aren\'t supported: save it as .docx and attach that.' : `${file.name}: attach a PDF, Word, text, CSV, Excel or PowerPoint file.`, 6000);
    return false;
  });
  if (!files.length) return;
  const items = files.map((file) => ({ key: ++chatFileKey, name: file.name, file, status: 'reading' }));
  state.chatFiles.push(...items);
  const ok = await Promise.all(items.map(uploadChatFile));
  if (ok.some(Boolean) && !state.busy.chat) sendChat(CHAT_FILE_SUMMARY, { summary: true });    // automatic summary of what was read
}
const CHAT_FILE_SUMMARY = 'Summarise the attached file(s): a short overview; the main points; key findings; important names, dates and figures; '
  + 'action items; conclusions; and any warnings or missing information. Cite references like [file · p. 3].';
function chatFileIds() { return state.chatFiles.filter((f) => f.status === 'ready').map((f) => f.id); }
function clearChatFiles() { state.chatFiles.forEach((f) => f.ctrl?.abort()); state.chatFiles = []; renderChatFiles(); }
async function loadChatFiles(threadId) {                    // reopening a conversation brings back its files (while kept)
  clearChatFiles();
  if (!threadId || state.engine === 'device' || state.apiBase === null) return;
  try {
    const r = await api(`/chat/files?thread_id=${encodeURIComponent(threadId)}`);
    state.chatFiles = (r.files || []).map((d) => ({ key: ++chatFileKey, name: d.name, id: d.id, kind: d.kind, parts: d.parts, warnings: d.warnings, status: 'ready' }));
    renderChatFiles();
  } catch { /* an older backend has no files in Chat */ }
}
function bindChatFiles() {
  const input = $('#chatFileInput');
  $('#chatAttach')?.addEventListener('click', () => input?.click());
  input?.addEventListener('change', () => { attachChatFiles(input.files); input.value = ''; });
  $('#chatFiles')?.addEventListener('click', (e) => {
    const r = e.target.closest('[data-fretry]'), x = e.target.closest('[data-fremove]');
    const f = state.chatFiles.find((i) => String(i.key) === (r || x)?.dataset[r ? 'fretry' : 'fremove']);
    if (!f) return;
    if (r) { uploadChatFile(f); return; }
    if (f.status === 'reading') { f.ctrl?.abort(); return; }
    if (f.id) api(`/chat/files/${f.id}`, { method: 'DELETE' }).catch(() => {});
    state.chatFiles = state.chatFiles.filter((i) => i !== f); renderChatFiles();
  });
  const log = $('#chatLog');                                // drop files on the conversation
  log?.addEventListener('dragover', (e) => { if ([...(e.dataTransfer?.types || [])].includes('Files')) { e.preventDefault(); log.classList.add('drop'); } });
  log?.addEventListener('dragleave', () => log.classList.remove('drop'));
  log?.addEventListener('drop', (e) => { if (!e.dataTransfer?.files?.length) return; e.preventDefault(); log.classList.remove('drop'); attachChatFiles(e.dataTransfer.files); });
}

/* ---------- 7b. ON-DEVICE AI (Abhify Lite): the AI runs in this browser, no computer needed ----------
   ondevice.js (and the WebLLM engine it vendors) is loaded only when this mode is chosen. News,
   interview questions and quizzes use saved content in this mode; chats and memories stay in this
   browser's storage on this device. */
let ondeviceModule = null;
async function onDevice() { ondeviceModule ??= await import('./ondevice.js'); return ondeviceModule; }

/** Pure: [status text, dot class, banner html] for on-device mode, from state.device. */
function deviceStatus(d) {
  const s = d.support;
  if (!s) return ['Checking this device…', 'warn', ''];
  if (!s.ok) return ['On-device AI not supported here', 'off', `📵 <strong>This device can't run the AI itself.</strong> ${esc(s.reason)}`];
  if (d.loading) {
    const pct = Math.round((d.progress?.progress || 0) * 100);
    return [d.downloaded ? 'Starting the on-device AI…' : `Downloading the AI model · ${pct}%`, 'warn',
      `⏳ <strong>${d.downloaded ? 'Loading the AI model into memory' : `Downloading ${esc(s.label)} (one time)`}…</strong> ${esc(d.progress?.text || '')}`];
  }
  if (d.error) return ['On-device AI failed to start', 'off',
    `⚠️ <strong>The on-device AI couldn't start:</strong> ${esc(d.error)} <button class="btn btn-sm btn-primary" data-device-setup="1">Try again</button>`];
  if (d.ready) return ['AI ready · runs on this device', 'on', ''];
  if (d.downloaded) return ['AI on this device · starts when you chat', 'on', ''];
  return ['On-device AI not set up', 'off',
    `📲 <strong>Run the AI on this device, no computer needed.</strong> One-time download of ${esc(s.label)}, about ${s.downloadMB} MB (Wi-Fi recommended); after that it works offline. <button class="btn btn-sm btn-primary" data-device-setup="1">Set up…</button>`];
}

function renderDevice() {
  state.online = false;                               // the computer's API isn't used in this mode
  state.health = null;
  const [text, dot, banner] = deviceStatus(state.device);
  document.body.classList.remove('guest');
  $('#statusDot').className = 'dot ' + dot;
  $('#statusText').textContent = text;
  $('#offlineText').innerHTML = banner;
  $('#offlineBanner').classList.toggle('hidden', !banner);
  renderSideModel();
}

async function checkDevice() {
  const d = state.device;
  try {
    const od = await onDevice();
    d.support ??= await od.support(store.get('abhify_device_model'));
    if (d.support.ok && !d.ready && !d.loading) d.downloaded = await od.isDownloaded(d.support.modelId);
  } catch (e) { d.support ??= { ok: false, reason: `The on-device engine couldn't load (${e.message}).` }; }
  renderDevice();
  return false;
}

/** Download (only after the user confirms, with the exact size) and/or load the model. Shared promise,
 *  so the banner button and a chat message never start two loads. */
async function setupDevice() {
  const d = state.device, s = d.support;
  if (d.loading) return d.loading;
  if (!s?.ok) return false;
  if (!d.downloaded) {
    const est = await navigator.storage?.estimate?.().catch(() => null);
    const freeMB = est?.quota ? Math.floor((est.quota - (est.usage || 0)) / 1e6) : null;
    if (freeMB !== null && freeMB < s.downloadMB * 1.1) {
      toast(`Not enough storage for the AI model: needs about ${s.downloadMB} MB, this browser can use ${freeMB} MB. Free some space and try again.`, 8000);
      return false;
    }
    if (!confirm(`Download the on-device AI model?\n\n${s.label}: about ${s.downloadMB} MB, one time. Wi-Fi recommended.\n`
      + `It uses about ${s.memoryMB} MB of graphics memory while running.\nSource: huggingface.co/mlc-ai (the model publisher), over HTTPS.\n\n`
      + 'After this the AI works offline. Your chats stay in this browser on this device and are not sent anywhere. '
      + 'You can remove the model any time in Settings.')) return false;
    await navigator.storage?.persist?.().catch(() => false);   // ask the browser not to evict the model
  }
  d.error = null; d.progress = { progress: 0, text: '' };
  d.loading = (async () => {
    try {
      const od = await onDevice();
      await od.load(s.modelId, (p) => { d.progress = p; renderDevice(); });
      d.downloaded = true;
      const test = await od.selfTest();                                    // 7.0.2: ready only after a real answer
      if (!test.ok) throw new Error('The model loaded but did not answer the test. Try again, or remove it in Settings.');
      d.ready = true; d.selfTest = test;
    } catch (e) { d.error = e.message || String(e); }
    d.loading = null; renderDevice();
    return d.ready;
  })();
  renderDevice();
  return d.loading;
}

// 8.1.1: "change the model" with no model named is answered by the app (opens the model menu); same rule as
// backend/model_switch.py PICK and Android ModelSwitchIntent. Questions about models are not matched.
const MODEL_PICK_LEAD = String.raw`(?:(?:hi|hii|hai|hey|hello|ok|okay)[\s,!]+)?(?:\p{L}{2,24}[\s,!]+)?(?:(?:can|could|would|will)\s+you\s+|please\s+|pls\s+|i\s+(?:want|would\s+like|need)\s+to\s+|let\s+me\s+|let's\s+|how\s+(?:do|can)\s+i\s+)?`;
const MODEL_PICK = [new RegExp(String.raw`^\W*` + MODEL_PICK_LEAD + String.raw`(?:change|switch|swap|select|choose|pick|use)\s+(?:to\s+)?(?:the\s+|my\s+|your\s+|a\s+|another\s+|other\s+|different\s+)*(?:ai\s+|llm\s+|language\s+)?models?(?:\s+(?:please|pls|now))?\s*[?.!]*$`, 'iu'),
  new RegExp(String.raw`^\W*` + MODEL_PICK_LEAD + String.raw`(?:open|show)\s+(?:me\s+)?(?:the\s+)?(?:ai\s+)?model\s+(?:picker|list|choices|settings)\s*[?.!]*$`, 'iu')];
function isModelPick(text) { const t = String(text || '').trim(); return t.length >= 6 && t.length <= 120 && MODEL_PICK.some((rx) => rx.test(t)); }
window.isModelPick = isModelPick;

/** 8.9 app guide for the on-device AI (Web app): app-guide.md + app-guide.js, loaded once; '' when unavailable. */
let appGuide = null;
async function appGuideBlock(text) {
  try {
    appGuide ??= Promise.all([import('./app-guide.js'), fetch('app-guide.md').then((r) => (r.ok ? r.text() : ''))]).then(([m, md]) => ({ m, s: m.parse(md) }));
    const g = await appGuide; return g.m.block(text, g.s);
  } catch { return ''; }
}
async function deviceChat(text, { speakAnswer = false } = {}) {
  const d = state.device;
  if (isModelPick(text)) {                                                   // 8.1.1: no model needed to open the model menu
    addMsg('bot', 'Opening the model menu: pick the AI that answers your next message.');
    try { openModelPop(); } catch (e) { /* the chip above the message box opens it too */ }
    return;
  }
  if (!d.support?.ok) { addMsg('bot', `📵 ${esc(d.support?.reason || 'The on-device AI isn\'t available on this device.')}`); return; }
  if (!d.ready && !d.downloaded && !d.loading) {
    addMsg('bot', '📲 The on-device AI isn\'t set up yet. Tap <b>Set up…</b> in the banner above (a one-time download), or switch to your computer in Settings.');
    return;
  }
  state.busy.chat = true; updateOrb();
  const typing = addMsg('bot', '<span class="typing"><span></span><span></span><span></span></span>');
  try {
    if (!d.ready && !(await setupDevice())) throw new Error(d.error || 'The on-device AI couldn\'t start.');
    const od = await onDevice();
    let cid = store.get(LS.deviceThread);
    if (!cid) { cid = newId(); store.set(LS.deviceThread, cid); }
    let fact = od.memoryCommand(text), memNote = null;
    const mk = await import('./memory-checks.js').catch(() => null);        // 9.6 dev.3: the Memory page's checks, also in chat
    if (fact) {
      const block = mk ? mk.rememberBlock(fact, (await od.local.memories()) || []) : null;
      if (block) { memNote = block; fact = null; } else { const nid = await od.local.addMemory(fact); localMemEvent('created', nid, 'assistant'); }
    }
    const cm = await consentMod();                                          // 7.3 M1: read for this answer (a revoke applies now)
    const useMem = cm.allows('assistant.memories.local'), useName = cm.allows('assistant.preferences.local');
    const [history, allMemories] = await Promise.all([od.local.history(cid), useMem ? od.local.memories() : Promise.resolve([])]);
    const live = (allMemories || []).filter((m) => !(m.expires_at && m.expires_at < Date.now()));   // 7.3.3
    const memories = mk ? mk.relevantMemories(text, live) : live.slice(-8);       // 10.4.0-dev.2 (B7): only the relevant ones
    memories.forEach((m) => { od.local.updateMemory(m.id, { last_used_at: Date.now(), use_count: (m.use_count || 0) + 1 }).catch(() => {}); localMemEvent('used', m.id, 'assistant'); });
    const msgs = od.buildMessages(text, history, memories, useName ? displayName() : '', state.assistantName);
    msgs[0].content += await appGuideBlock(text);                          // 8.9: questions about the app get the matching guide sections
    // 9.6 dev.2: personal context (Home topics, other chats in this browser) and the reply-language rule; in-browser model only
    const pcm = await import('./personal-context.js').catch(() => null);
    const pcx = pcm ? await pcm.gather(text, cid, { messages: () => od.local.allMessages(),
      sections: async () => (await (await import('./hub-ui.js')).webBriefing()).sections, earlierChats: store.get(LS.earlierChats) !== '0', homeTopics: useMem })
      : { text: '', labels: [] };
    msgs[0].content += pcx.text + (pcm?.languageNote(text) ? '\n\n' + pcm.languageNote(text) : '');
    if (mk?.correctionNote(text)) {                                         // 9.6 dev.3: "no, I meant …" is used at once; memory only offered
      msgs[0].content += '\n\n' + mk.correctionNote(text);
      const prev = [...(history || [])].reverse().find((m) => m.role === 'user')?.content || '';
      const hit = useMem ? mk.correctionOffer(text, prev, memories) : null;
      if (hit && !memNote) memNote = mk.offerNote(hit);
    }
    let answer = identityAnswer(text, state.assistantName)                  // 7.1.0-dev.2: "what is your name?"
      || await od.chat(msgs);
    try { osCoreModule ??= await import('./os-core.js'); answer = osCoreModule.honestAnswer(answer, [])[0]; } catch { /* the answer as written */ }   // 8.0
    await od.local.addMessage(cid, 'user', text);
    await od.local.addMessage(cid, 'assistant', answer);
    const ctx = { used: memories.map((m) => 'Memory: ' + String(m.content || '').slice(0, 48)).concat(pcx.labels), consent: cm.load() ? 'ok' : 'unavailable',
      undecided: cm.view().undecided, history: history.length, ...(memNote ? { memory_note: memNote } : {}) };
    typing.querySelector('.bubble').innerHTML = botHtml(answer, [], [], null, null, null, ctx)
      + (fact ? '<div class="sources">🧠 Saved to memory on this device</div>' : '');
    if (shouldSpeak(speakAnswer)) speak(answer);
  } catch (e) {
    typing.querySelector('.bubble').innerHTML = `⚠️ ${esc(e.message)}`;
  } finally {
    state.busy.chat = false; updateOrb();
    $('#chatLog').scrollTop = $('#chatLog').scrollHeight;
  }
}

async function loadDeviceHistory() {
  const cid = store.get(LS.deviceThread);
  if (!cid) return;
  try {
    const od = await onDevice();
    for (const m of (await od.local.history(cid)).slice(-50)) addMsg(m.role === 'user' ? 'user' : 'bot', m.role === 'user' ? esc(m.content) : botHtml(m.content));
  } catch { /* storage unavailable: keep the welcome message only */ }
}

function renderDeviceSettings() {
  const device = $('#setEngine').value === 'device', s = state.device.support;
  $('#deviceInfo').textContent = device
    ? 'Runs a small AI model on this device\'s graphics chip: a one-time download of about 700 to 870 MB, then it works offline. '
      + 'Chat and memories only; no document search, fresh news or new quiz generation. Your chats stay in this browser.'
      + (s && !s.ok ? ` ⚠️ ${s.reason}` : s?.ok ? ` Recommended for this device: ${s.label} (about ${s.downloadMB} MB).` : '')
    : 'The full app runs on your computer; this device connects to it.';
  // 7.0.2: what the browser reports (verified / estimate / not reported); browsers can't see the real CPU, RAM or GPU model
  const box = $('#deviceFacts');
  if (box) box.innerHTML = device && s?.facts ? `<ul class="facts">${s.facts.map((f) => `<li><span class="muted">${esc(f.label)}:</span> ${esc(String(f.value))} <span class="fact-src ${esc(f.source)}">${esc({ verified: 'verified', estimate: 'estimate', unavailable: 'not reported' }[f.source] || f.source)}</span></li>`).join('')}</ul>` : '';
  $('#deviceRow').classList.toggle('hidden', !(device && (state.device.downloaded || state.device.ready)));
  // 9.0 (owner's 9.4 list): choose the in-browser model; only models that fit this device can be chosen
  let pickBox = $('#deviceModelPick');
  if (!pickBox && box) { pickBox = document.createElement('div'); pickBox.id = 'deviceModelPick'; box.after(pickBox); }
  if (pickBox) pickBox.innerHTML = device && s?.choices ? `<label class="field small">AI model in this browser
      <select id="deviceModelSel">${s.choices.map((m) => `<option value="${esc(m.modelId)}" ${m.modelId === s.modelId ? 'selected' : ''} ${m.fits ? '' : 'disabled'}>${esc(m.label)} · ${m.downloadMB} MB${m.fits ? '' : ` (${esc(m.why)})`}</option>`).join('')}</select>
      <small class="muted">${esc((s.choices.find((m) => m.modelId === s.modelId) || {}).note || '')} Downloads only after you confirm; the files come from huggingface.co/mlc-ai.</small></label>` : '';
  $('#deviceModelSel')?.addEventListener('change', async (e) => {
    store.set('abhify_device_model', e.target.value);
    try { state.device.support = await (await onDevice()).support(e.target.value); state.device.downloaded = await (await onDevice()).isDownloaded(state.device.support.modelId); state.device.ready = false; } catch { /* stays */ }
    renderDeviceSettings(); renderDevice();
  });
}

async function removeDeviceModel() {
  const s = state.device.support;
  if (!s?.ok || !confirm(`Remove the on-device AI model (${s.label}, about ${s.downloadMB} MB) from this device?\n\nYour on-device chats and memories are kept. You can download the model again later.`)) return;
  try {
    await (await onDevice()).remove(s.modelId);
    Object.assign(state.device, { downloaded: false, ready: false, error: null });
    renderDeviceSettings(); renderDevice(); toast('On-device AI model removed');
  } catch (e) { toast(`Couldn't remove the model: ${e.message}`); }
}

async function clearDeviceChats() {
  if (!confirm('Delete all on-device chats and memories from this browser? This cannot be undone.')) return;
  try { await (await onDevice()).local.clearAll(); newChat(); toast('On-device chats and memories deleted'); }
  catch (e) { toast(`Couldn't delete: ${e.message}`); }
}

/* ---------- 8. VOICE ---------- */
/* 7.1 voice pipeline. Speech recognition runs on this computer by default (Whisper, private); the browser's built-in
   recognition (audio goes to Google or Microsoft) is used only when the user chooses it. Listening is always started by a
   click, always visible (overlay, level meter, red mic), stops on Stop, on silence after speech, after 60 s, when the window
   is hidden, or when the microphone disappears. The transcript is put in the message box to check, edit, send or discard;
   only Hands-free conversation (off by default) sends it directly and listens again after the answer has been read. */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const CACHE_HINT = 'v10.5.0-dev.1';                                      // 7.1.0: one reload per update
const voice = { rec: null, mediaRec: null, chunks: [], listening: false, starting: false, mode: 'command', stream: null, ctx: null, meter: 0, maxTimer: 0,
  status: null, statusAt: 0, poll: 0, conversation: false, pendingSpeak: false, discard: false };
const VOICE_LS = { engine: 'abhify_voice_engine', mic: 'abhify_mic', speak: 'abhify_speak', ttsVoice: 'abhify_tts_voice', handsFree: 'abhify_handsfree',
  srOk: 'abhify_sr_consent', speechLang: 'abhify_speech_lang', ptt: 'abhify_ptt_key' };
/** 9.9 dev.3: the language you speak (Settings → Voice): 'auto' (the browser's language; this computer's Whisper detects it),
 *  'en' or 'hi'. Used by the microphone in Chat, Voice-first mode and Study's mock interview, on Windows and the Web. */
function speechLang() {
  const c = store.get(VOICE_LS.speechLang) || 'auto', nav = navigator.language || 'en-US';
  if (c === 'hi') return { choice: 'hi', browser: 'hi-IN', whisper: 'hi' };
  if (c === 'hinglish') return { choice: 'hinglish', browser: 'en-IN', whisper: 'hinglish' };   // 10.3 (P3): mixed, never translated
  if (c === 'en') return { choice: 'en', browser: /^en\b/i.test(nav) ? nav : 'en-IN', whisper: 'en' };
  return { choice: 'auto', browser: nav, whisper: null };
}
/** 7.1.1: the browser's own recognition sends audio to its maker's service; it is used only after the user agreed once here. */
const srConsented = () => store.get(VOICE_LS.srOk) === '1';
/** 8.13: the one wording used wherever the browser's recognition can be turned on. */
const SR_CONSENT_TEXT = `Use the browser's speech recognition?

What you say is sent to the browser maker's online speech service (Google for Chrome, Microsoft for Edge, Apple for Safari) and returned as text. Abhify.AI doesn't record or upload your voice itself.

"On this computer" (Whisper) keeps your voice on this computer and works offline.`;
/** 7.1.1: is this computer's Abhify.AI (local Whisper) reachable? Independent of which AI answers (on-device AI still uses it). */
const transcriberReachable = () => PLATFORM !== 'web' && state.apiBase !== null && state.online === true;
state.voiceEngine = store.get(VOICE_LS.engine) === 'browser' ? 'browser' : 'local';
state.speakMode = ['always', 'off'].includes(store.get(VOICE_LS.speak)) ? store.get(VOICE_LS.speak) : 'voice';
state.handsFree = store.get(VOICE_LS.handsFree) === '1';

/** Markdown into what is read aloud: one item per bullet/paragraph, each split at sentence ends into parts of at most
 *  [max] characters (long utterances stall in some browsers). Citations like [1], links and code are not read. */
function speechChunks(markdown, max = 220) {
  const items = String(markdown || '').replace(/```[\s\S]*?```/g, ' (code example) ').split(/\n\s*\n|\n(?=\s*(?:[-*•]|\d+[.)])\s)/)
    .map((s) => s.replace(/\s*https?:\/\/\S+/g, '').replace(/\s*\bwww\.\S+/gi, '').replace(/\s*\[(\d+(?:\s*[,–-]\s*\d+)*)\]/g, '')
      .replace(/\s*\[\s*[WL]\d+(?:\s*[,;–-]\s*[WL]?\d+)*\s*\]/gi, '').replace(/\s*\[unsupported\]/gi, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
      .replace(/^\s*(?:[-*•]|\d+[.)]|#{1,6})\s*/gm, '').replace(/[*_`#>|]/g, '').replace(/\s+/g, ' ').trim())
    .filter((s) => /[\p{L}\p{N}]/u.test(s));
  const out = [];
  items.forEach((text, item) => {
    let rest = text;
    while (rest.length > max) {
      const win = rest.slice(0, max);
      let cut = Math.max(win.lastIndexOf('. '), win.lastIndexOf('! '), win.lastIndexOf('? '), win.lastIndexOf('; '));
      cut = cut > max / 3 ? cut + 1 : (win.lastIndexOf(' ') > max / 3 ? win.lastIndexOf(' ') : max);
      out.push({ text: rest.slice(0, cut).trim(), item }); rest = rest.slice(cut).trim();
    }
    if (rest) out.push({ text: rest, item });
  });
  return out;
}

/** A read-aloud player over the browser's speech synthesis (injected so tests can use a fake engine).
 *  Plays parts in order; Pause remembers the part (browsers can't pause mid-sentence reliably), Resume restarts it.
 *  Every start cancels what was playing and bumps a generation number, so a late event from older speech can't
 *  advance or duplicate the new one. onchange(reader) after every state change. 7.1: [voice] = the chosen system voice. */
function makeReader(synth, Utterance) {
  const r = { ok: Boolean(synth && Utterance), parts: [], i: 0, state: 'idle', rate: 1, lang: 'en-US', voice: null, error: null, gen: 0, onchange: null, owner: null,
    streaming: false, waiting: false, sid: 0 };
  const emit = () => r.onchange?.(r);
  const next = (g) => {
    if (g !== r.gen) return;
    if (r.i >= r.parts.length && r.streaming) { r.waiting = true; emit(); return; }   // 8.13: the answer is still being written
    r.waiting = false;
    if (r.i >= r.parts.length) { r.state = 'ended'; r.i = 0; emit(); return; }
    const u = new Utterance(r.parts[r.i].text); u.rate = r.rate; u.pitch = r.pitch ?? 1; u.volume = r.volume ?? 1; u.lang = r.voice?.lang || r.lang;
    if (r.voice) u.voice = r.voice;
    u.onend = () => { if (g === r.gen) { r.i++; next(g); } };
    u.onerror = (e) => {
      if (g !== r.gen || ['interrupted', 'canceled'].includes(e?.error)) return;
      const why = { 'not-allowed': 'The browser blocked read-aloud. Click Listen again.', 'synthesis-unavailable': 'No speech voice is available in this browser.',
        'audio-busy': 'The audio output is busy. Try again.', 'network': 'This voice needs the internet. Choose another voice in Settings → Voice.',
        'synthesis-failed': 'The speech engine couldn’t read this. Try again, or choose another voice.', 'audio-hardware': 'No audio output device is available.',
        'voice-unavailable': 'The chosen voice isn’t available any more. Choose another voice in Settings → AI personalization.' };
      r.gen++; r.state = 'error'; r.error = why[e?.error] || e?.error || 'speech failed'; emit();
    };
    synth.speak(u); emit();
  };
  r.load = (parts, owner = null) => { r.stop(); r.parts = parts; r.i = 0; r.error = null; r.owner = owner; emit(); };
  /* 8.13 speak while the answer is written: stream(owner) starts an empty "playing" queue, push(parts, sid) adds the sentences
     that are complete (reading starts with the first one), end(sid) says nothing more will come. A stopped or replaced stream
     ignores late pushes, so an interrupted answer is never read on. */
  r.stream = (owner = null) => {
    if (!r.ok) return 0;
    r.stop(); r.parts = []; r.i = 0; r.error = null; r.owner = owner; r.streaming = true; r.waiting = true; r.state = 'playing'; r.gen++;
    emit(); return ++r.sid;
  };
  r.push = (parts, sid) => {
    if (!r.streaming || sid !== r.sid || !parts?.length) return;
    const base = r.parts.length ? r.parts[r.parts.length - 1].item + 1 : 0;
    parts.forEach((x) => r.parts.push({ text: x.text, item: x.item + base }));
    if (r.state === 'playing' && r.waiting) { r.waiting = false; synth.cancel(); next(r.gen); }
  };
  r.end = (sid) => {
    if (!r.streaming || sid !== r.sid) return;
    r.streaming = false;
    if (r.state === 'playing' && r.waiting) { r.waiting = false; r.state = r.parts.length ? 'ended' : 'idle'; r.i = 0; emit(); }
  };
  r.play = (from = r.i) => {
    if (!r.ok || !r.parts.length) { r.state = 'error'; r.error = r.ok ? 'Nothing to read.' : 'Read aloud is not available in this browser.'; emit(); return; }
    const g = ++r.gen; synth.cancel(); r.i = Math.min(Math.max(0, from), r.parts.length - 1); r.state = 'playing'; r.error = null; next(g);
  };
  r.pause = () => { if (r.state !== 'playing' || r.waiting) return; r.gen++; synth.cancel(); r.state = 'paused'; emit(); };
  r.resume = () => { if (r.state === 'paused') r.play(r.i); };
  r.stop = () => { r.streaming = false; r.waiting = false; if (r.state === 'idle') return; r.gen++; if (r.ok) synth.cancel(); r.state = 'idle'; r.i = 0; emit(); };
  r.toggle = () => (r.state === 'playing' ? r.pause() : r.state === 'paused' ? r.resume() : r.play(0));
  r.item = () => r.parts[r.i]?.item ?? 0;
  r.items = () => (r.parts.length ? r.parts[r.parts.length - 1].item + 1 : 0);
  r.skip = (delta) => {                                          // to the first part of the previous/next item
    const want = Math.min(Math.max(0, r.item() + delta), r.items() - 1), at = r.parts.findIndex((p) => p.item === want);
    if (at >= 0) r.play(at);
  };
  r.setRate = (x) => { r.rate = x; if (r.state === 'playing') r.play(r.i); else emit(); };
  return r;
}

/* 8.9 natural voice (Windows app): a speaker with the browser's speak/cancel shape, so the shared reader (pause, resume,
   skip, speed) works unchanged. It asks the local backend for each part (Piper, on this computer) and plays the audio;
   when the natural voice is off, not downloaded or fails, that part is read by the browser voice exactly as before. */
const NV_KEY = 'abhify.naturalVoice.v1';
const nvSettings = () => ({ on: false, gender: 'female', lang: 'auto', ...(store.json(NV_KEY, {}) || {}) });
const naturalSynth = (() => {
  let audio = null, ctrl = null, url = null;
  const browser = window.speechSynthesis;
  const stop = () => { ctrl?.abort(); ctrl = null; if (audio) { audio.onended = audio.onerror = null; audio.pause(); audio = null; } if (url) { URL.revokeObjectURL(url); url = null; } };
  return {
    speak(u) {
      const s = nvSettings();
      if (!s.on || PLATFORM === 'web' || !state.online) { browser?.speak(u); return; }
      stop(); ctrl = new AbortController(); const mine = ctrl;
      fetch(state.apiBase + '/voice/natural/speak', { method: 'POST', signal: mine.signal, headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ text: u.text, gender: s.gender === 'jarvis' ? 'male' : s.gender, lang: s.lang, rate: u.rate || 1, ...(s.gender === 'jarvis' ? { voice: 'en-gb-male' } : {}) }) })
        .then((res) => { if (!res.ok) throw new Error(`HTTP ${res.status}`); return res.blob(); }).then((blob) => {
          if (mine !== ctrl) return;
          url = URL.createObjectURL(blob); audio = new Audio(url); audio.volume = u.volume ?? 1;
          audio.onended = () => { stop(); u.onend?.(); };
          audio.onerror = () => { stop(); browser?.speak(u); };
          audio.play().catch(() => { stop(); browser?.speak(u); });
        })
        .catch((e) => { if (e?.name === 'AbortError' || mine !== ctrl) return; ctrl = null; browser?.speak(u); });   // fall back to the browser voice
    },
    cancel() { stop(); browser?.cancel(); },
  };
})();
const reader = makeReader(window.speechSynthesis ? naturalSynth : null, window.SpeechSynthesisUtterance);

/** 7.1: the voice used for reading aloud. The saved choice if it still exists; otherwise a voice installed on this device
 *  (localService: the text stays here) in the page's language, then any local voice, then the browser's default. */
function pickVoice(voices, savedUri, lang = 'en') {
  const list = Array.from(voices || []);
  if (!list.length) return null;
  const saved = savedUri && list.find((v) => v.voiceURI === savedUri);
  if (saved) return saved;
  const base = String(lang || 'en').toLowerCase().split('-')[0];
  const local = list.filter((v) => v.localService);
  return local.find((v) => v.lang?.toLowerCase().startsWith(base) && v.default) || local.find((v) => v.lang?.toLowerCase().startsWith(base))
    || local[0] || list.find((v) => v.default) || list[0];
}
function applyTtsVoice() {
  if (!reader.ok) return;
  if (typeof state.voiceProfile !== 'undefined') return applyVoiceProfile();     // 7.1.0-dev.2: the voice profile decides
  reader.voice = pickVoice(window.speechSynthesis.getVoices(), store.get(VOICE_LS.ttsVoice), navigator.language);
}
if (reader.ok) { applyTtsVoice(); window.speechSynthesis.addEventListener?.('voiceschanged', applyTtsVoice); }

/** 8.13 (owner: "slow in answering"): a spoken answer starts with its first sentence instead of waiting for the whole answer.
 *  feed(text so far) hands complete sentences to the reader (never inside an unfinished code block); finish(final answer)
 *  reads the rest. Pure apart from the reader it is given (tested with a fake). */
function speechFeed(rd, owner, minFirst = 24) {
  const sid = rd.stream(owner);
  let done = 0, said = false;
  const cut = (t) => {
    let at = -1;
    const re = /[.!?;:](?=\s)|\n/g; let m;
    while ((m = re.exec(t))) if (m.index + 1 >= (said ? 1 : minFirst)) at = m.index + 1;
    return at;
  };
  return {
    sid,
    feed(acc) {
      if (!sid || ((acc.match(/```/g) || []).length % 2)) return;
      const rest = acc.slice(done), at = cut(rest);
      if (at <= 0) return;
      const parts = speechChunks(rest.slice(0, at));
      done += at;
      if (parts.length) { said = true; rd.push(parts, sid); }
    },
    finish(final, acc) {
      if (!sid) return;
      const tail = said && acc && String(final || '').startsWith(acc.slice(0, done)) ? String(final).slice(done) : (said ? String(acc || '').slice(done) : final);
      rd.push(speechChunks(tail), sid); rd.end(sid);
    },
    cancel() { if (sid && rd.sid === sid && rd.streaming) rd.stop(); },
  };
}

/** Reads text aloud (voice answers, voice commands): the whole text, in parts, through the shared reader. */
function speak(text, owner = 'voice') {
  if (!reader.ok) return;
  reader.load(speechChunks(text), owner); reader.play(0);
}

/** 7.1: a microphone error → one sentence that says what to do (getUserMedia DOMException names). */
function micErrorMessage(e) {
  const n = e?.name || '';
  if (typeof PLATFORM !== 'undefined' && PLATFORM === 'web') {          // 7.1.1: the Web app runs on any device: no Windows-specific advice
    if (n === 'NotAllowedError' || n === 'SecurityError' || n === 'PermissionDeniedError')
      return 'Microphone access is blocked. Allow the microphone for this site (the icon next to the address), and for the browser in your device\'s settings.';
    if (n === 'NotFoundError' || n === 'DevicesNotFoundError' || n === 'OverconstrainedError') return 'No microphone was found on this device. Connect or enable one, then try again.';
    if (n === 'NotReadableError' || n === 'TrackStartError' || n === 'AbortError') return 'The microphone is busy or turned off (another app may be using it). Close the other app and try again.';
    if (n === 'insecure') return 'The microphone only works on a secure page (https).';
  }
  if (n === 'NotAllowedError' || n === 'SecurityError' || n === 'PermissionDeniedError')
    return 'Microphone access is blocked. Allow it for this page (the icon at the left of the address bar), and in Windows Settings → Privacy & security → Microphone (“Let desktop apps access your microphone”).';
  if (n === 'NotFoundError' || n === 'DevicesNotFoundError' || n === 'OverconstrainedError')
    return 'No microphone was found. Connect one (or check that it is enabled in Windows Sound settings), then try again.';
  if (n === 'NotReadableError' || n === 'TrackStartError' || n === 'AbortError')
    return 'The microphone could not be started: another app may be using it, or it is disabled. Close the other app and try again.';
  if (n === 'insecure') return 'The microphone only works on a secure page: open Abhify.AI at http://127.0.0.1 on this computer, or over https.';
  return `The microphone could not be started (${n || 'unknown error'}).`;
}
/** 7.1: the browser recognition's error codes → what to do. */
function srErrorMessage(code) {
  return ({
    'not-allowed': micErrorMessage({ name: 'NotAllowedError' }), 'service-not-allowed': 'This browser doesn\'t allow its speech service here. Choose “On this computer” in Settings → Voice.',
    'audio-capture': micErrorMessage({ name: 'NotFoundError' }), 'network': 'The browser\'s speech service needs the internet and couldn\'t be reached. Choose “On this computer” in Settings → Voice to work offline.',
    'language-not-supported': 'The browser\'s speech service doesn\'t support this language. Choose “On this computer” in Settings → Voice.',
    'no-speech': 'No speech was heard. Check the microphone in Settings → Voice, or speak a little closer.',
  })[code] || `Speech recognition failed (${code}).`;
}

/** 7.1: decides how this click can listen. engine 'local' | 'browser'; st = GET /voice/status (null = unknown, e.g. a phone
 *  that may not read it); hasSR = the browser has built-in recognition; backend = the Abhify.AI app is reachable. */
function voicePlan(engine, st, hasSR, backend, platform = 'desktop') {
  if (platform === 'web') {                                            // 7.1.1: the standalone Web app has no computer to transcribe on
    if (hasSR) return { use: 'browser' };
    return { error: 'This browser has no speech recognition (Firefox and some others don\'t offer it). Type your question instead, or open the Web app in Chrome, Edge or Safari.' };
  }
  if (engine === 'browser') {
    if (hasSR) return { use: 'browser' };
    if (backend && (!st || st.ready)) return { use: 'local', note: 'This browser has no built-in speech recognition, so your computer transcribes instead.' };
    return { error: 'This browser has no built-in speech recognition. Choose “On this computer” in Settings → Voice.' };
  }
  if (!backend) return hasSR ? { setup: 'nobackend' } : { error: 'Voice needs the Abhify.AI app on your computer (it isn\'t reachable now).' };
  if (!st) return { use: 'local' };
  if (!st.available) return { setup: 'unavailable' };
  if (!st.ready) return { setup: 'download', mb: st.download_mb, downloading: st.download?.state === 'downloading', error: st.download?.state === 'error' ? st.download.error : null };
  return { use: 'local' };
}

/** 7.1: voice-activity detection over microphone levels (0..1). Stops after [silenceMs] of quiet once speech was heard, after
 *  [noSpeechMs] without any speech, or at [maxMs]. The quiet level is learnt in the first 400 ms (background noise). */
/** 7.2.1: microphone levels (RMS of a 100 ms window). Below MIC_SILENT nothing reached the app at all (muted, blocked or the
 *  wrong device); below MIC_QUIET it's real but very quiet sound (e.g. laptop microphone arrays with noise suppression), which
 *  Whisper can still understand, so it is sent, never discarded. */
const MIC_SILENT = 0.0005;
const VOICE_END_MS = 1200;                                             // 8.13: pause that ends a spoken turn
const MIC_QUIET = 0.004;
/** Pure: 'unknown' (the level meter never ran) | 'silent' | 'very-quiet' | 'quiet' | 'ok'. */
function micVerdict(peak, meterRan = true) {
  if (!meterRan) return 'unknown';
  if (!(peak > MIC_SILENT)) return 'silent';
  if (peak < MIC_QUIET) return 'very-quiet';
  return peak < 0.04 ? 'quiet' : 'ok';
}
function micSilentMessage(label, noneWorked = typeof voice !== 'undefined' && Boolean(voice.micDead)) {
  const bt = /bluetooth|hands-?free|buds|airpods|headset/i.test(label || '');
  return `No sound reached Abhify.AI from the microphone${label ? ` (“${label}”)` : ''}${noneWorked ? ', and no other microphone sent sound either' : ''}. Check: it isn't muted (some laptops have a microphone mute key); `
    + 'Windows Settings → Privacy & security → Microphone → “Microphone access” and “Let desktop apps access your microphone” are on'
    + (bt ? '; for Bluetooth earbuds: close other apps that use them (Teams, Zoom, Phone Link), turn Bluetooth off and on, and in Windows Settings → System → Sound → Input pick the earbuds’ “Headset” or “Hands-Free” microphone (or use the laptop’s own microphone)' : '')
    + '; or choose another microphone in Settings → Voice → Test microphone.';
}

function makeVad({ threshold = MIC_QUIET, silenceMs = 1600, noSpeechMs = 8000, maxMs = 60000 } = {}) {
  let start = null, lastVoice = 0, noise = null, heard = false;
  return {
    feed(level, now) {
      if (start === null) { start = now; lastVoice = now; }
      if (!heard && now - start < 400) noise = noise === null ? level : noise * 0.8 + level * 0.2;
      // the learnt floor is capped: someone who starts talking at once must not be learnt as "background noise"
      const thr = Math.max(threshold, Math.min(noise || 0, 0.03) * 2.5);
      if ((now - start >= 400 && level > thr) || level > 0.06) { heard = true; lastVoice = now; }
      if (now - start >= maxMs) return 'stop:max';
      if (heard && now - lastVoice >= silenceMs) return 'stop:silence';
      if (!heard && now - start >= noSpeechMs) return 'stop:nospeech';
      return heard ? 'speech' : 'waiting';
    },
    get heard() { return heard; },
  };
}

async function voiceStatus(force = false) {
  if (!force && voice.status && Date.now() - voice.statusAt < 20000) return voice.status;
  try { voice.status = await api('/voice/status', { timeout: 8000 }); } catch { voice.status = null; }
  voice.statusAt = Date.now();
  return voice.status;
}

/** mode: 'command' (floating button) or 'dictate' (chat mic) */
async function startListening(mode) {
  if (voice.listening) { stopListening(); return; }
  vocabReady();                                                      // 10.3 (P1): your words are ready when the text arrives
  if (voice.starting) return;                                        // 7.1.1: a second click while the first is still starting
  stopBargeIn(); voskStop(); releaseKeptMic();                        // 8.11: the watchers hand the microphone over
  if (reader.state === 'playing' && reader.owner !== 'news') reader.stop();          // talking over an answer interrupts it
  voice.mode = mode;
  voice.starting = true;
  let plan;
  try {
    const backend = transcriberReachable();
    const st = state.voiceEngine === 'local' && backend ? await voiceStatus() : null;
    plan = voicePlan(state.voiceEngine, st, Boolean(SR), backend, PLATFORM);
  } finally { voice.starting = false; }
  if (plan.error) { voice.conversation = false; toast(plan.error, 9000); return; }
  if (plan.setup) { showVoiceSetup(plan); return; }
  if (plan.use === 'browser' && !srConsented()) { showVoiceSetup({ setup: 'consent' }); return; }
  if (plan.note) toast(plan.note, 6000);
  if (state.handsFree || voice.first) voice.conversation = true;
  warmForVoice(plan.use === 'local');                                // the model loads while you speak
  showVoiceUI(true, 'Listening…');
  if (plan.use === 'browser') return startWebSpeech();
  return startRecorder();
}

function startWebSpeech() {
  voice.rec = new SR();
  voice.rec.lang = speechLang().browser; voice.rec.interimResults = true; voice.rec.maxAlternatives = 1;
  let finalText = '', failed = '';
  voice.rec.onresult = (e) => {
    const t = Array.from(e.results).map((r) => r[0].transcript).join('');
    $('#voiceText').textContent = t || 'Listening…';
    if (e.results[e.results.length - 1].isFinal) finalText = t;
  };
  voice.rec.onerror = (e) => { if (e.error !== 'aborted') failed = e.error; };
  voice.rec.onend = () => {
    voice.rec = null; showVoiceUI(false);
    if (voice.discard) { voice.discard = false; return; }
    if (finalText) return deliverTranscript(finalText);
    voice.conversation = false;
    toast(srErrorMessage(failed || 'no-speech'), 8000);
  };
  voice.rec.onstart = () => { $('#voiceText').textContent = 'Listening… speak now · browser speech service (online: Google/Microsoft)'; };   // 8.13: always says where the audio goes
  voice.listening = true;
  clearTimeout(voice.maxTimer);
  voice.maxTimer = setTimeout(stopListening, 60000);                   // same safety limit as the local recorder
  try { voice.rec.start(); } catch (e) { voice.rec = null; voice.listening = false; showVoiceUI(false); voice.conversation = false; toast(srErrorMessage(e?.name === 'NotAllowedError' ? 'not-allowed' : 'audio-capture'), 8000); }
}

async function openMic() {
  if (!navigator.mediaDevices?.getUserMedia) throw Object.assign(new Error('insecure'), { name: window.isSecureContext ? 'NotFoundError' : 'insecure' });
  const id = voice.micOverride || store.get(VOICE_LS.mic) || '';           // 8.11.1: a microphone that worked this session
  const audio = voice.micRaw ? { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 }
    : { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 };
  if (!id) return navigator.mediaDevices.getUserMedia({ audio });
  try { return await navigator.mediaDevices.getUserMedia({ audio: { ...audio, deviceId: { exact: id } } }); }
  catch (e) {
    if (!['OverconstrainedError', 'NotFoundError'].includes(e?.name)) throw e;
    toast('The selected microphone isn\'t connected; using the default microphone.', 6000);
    return navigator.mediaDevices.getUserMedia({ audio });
  }
}

/* 8.11.1: some microphones (seen with Bluetooth earbuds on a Windows laptop) give the app a stream of digital silence: every
   sample exactly 0. A working microphone always has a little noise, even in a quiet room, so this is detected in a second or
   three without anyone speaking (Bluetooth needs a moment to switch to its hands-free mode, hence the wait). Then the same
   microphone is tried without the browser's voice processing (some Bluetooth hands-free inputs go silent with it), then the
   other microphones; the one that works is used for this session and the user is told. Nothing is recorded while checking. */
const MIC_DEAD = 0.00002;
async function probeStream(stream, maxMs = 3000) {
  const Ctx = window.AudioContext || window.webkitAudioContext; if (!Ctx) return { peak: 1, ran: false };
  const ctx = new Ctx(); try { await ctx.resume?.(); } catch { /* judged below */ }
  let peak = 0, ran = false;
  try {
    const an = ctx.createAnalyser(); an.fftSize = 1024; ctx.createMediaStreamSource(stream).connect(an);
    const buf = new Float32Array(an.fftSize), t0 = performance.now();
    while (performance.now() - t0 < maxMs) {
      await new Promise((r) => setTimeout(r, 60));
      if (ctx.state !== 'running') continue;
      ran = true; an.getFloatTimeDomainData(buf);
      for (let i = 0; i < buf.length; i++) { const a = Math.abs(buf[i]); if (a > peak) peak = a; }
      if (peak > MIC_DEAD) break;
    }
  } catch { ran = false; } finally { try { ctx.close(); } catch { /* closed */ } }
  return { peak, ran };
}
const micName = (label) => String(label || '').replace(/^(Default|Communications)\s*-\s*/i, '').trim();
async function openWorkingMic(onStatus = () => {}) {
  voice.micDead = null;
  const first = await openMic();
  const p = await probeStream(first);
  if (!p.ran || p.peak > MIC_DEAD) return first;                       // sound arrives (or it can't be judged): use it
  const track = first.getAudioTracks()[0], label = micName(track?.label) || 'the microphone', id = track?.getSettings?.().deviceId || '';
  first.getTracks().forEach((t) => t.stop());
  const gum = (audio) => navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, ...audio } });
  onStatus(`No sound from “${label}”: trying it without voice processing…`);
  try {                                                                  // 1. the same microphone, raw
    const raw = await gum({ ...(id && !['default', 'communications'].includes(id) ? { deviceId: { exact: id } } : {}), echoCancellation: false, noiseSuppression: false, autoGainControl: false });
    if ((await probeStream(raw, 2500)).peak > MIC_DEAD) {
      voice.micRaw = true;
      toast(`“${label}” works without the browser's echo cancellation, so it's used that way for now. (Interrupting by speaking works best with headphones.)`, 9000);
      return raw;
    }
    raw.getTracks().forEach((t) => t.stop());
  } catch { /* next */ }
  let devs = [];
  try { devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'audioinput' && d.deviceId && !['default', 'communications'].includes(d.deviceId) && d.deviceId !== id && micName(d.label) !== label); } catch { /* none */ }
  for (const d of devs) {                                                // 2. another microphone (e.g. the laptop's own)
    onStatus(`No sound from “${label}”: trying “${micName(d.label) || 'another microphone'}”…`);
    try {
      const s2 = await gum({ deviceId: { exact: d.deviceId }, echoCancellation: true, noiseSuppression: true, autoGainControl: true });
      if ((await probeStream(s2, 2500)).peak > MIC_DEAD) {
        voice.micOverride = d.deviceId; voice.micRaw = false;
        toast(`No sound came from “${label}”, so Abhify is using “${micName(d.label)}” for now. Choose the microphone in Settings → Voice.`, 10000);
        return s2;
      }
      s2.getTracks().forEach((t) => t.stop());
    } catch { /* next */ }
  }
  voice.micDead = label;                                                 // nothing worked: the caller reports it (with Bluetooth advice)
  return openMic();
}

function stopMeter() {
  clearInterval(voice.meter); voice.meter = 0;
  try { voice.ctx?.close(); } catch { /* already closed */ }
  voice.ctx = null; $('#voiceOverlay').style.removeProperty('--lvl');
}

async function startRecorder() {
  let stream;
  try { stream = await openWorkingMic((m) => { $('#voiceText').textContent = m; }); } catch (e) { showVoiceUI(false); voice.conversation = false; toast(micErrorMessage(e), 9000); return; }   // 8.11.1
  if (!$('#voiceOverlay') || $('#voiceOverlay').classList.contains('hidden')) { stream.getTracks().forEach((t) => t.stop()); return; }   // cancelled meanwhile
  voice.stream = stream; voice.chunks = []; voice.discard = false; voice.peak = 0;
  voice.micLabel = stream.getAudioTracks()[0]?.label || '';
  const type = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/webm'].find((t) => window.MediaRecorder?.isTypeSupported?.(t)) || '';
  voice.mediaRec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
  voice.mediaRec.ondataavailable = (e) => e.data.size && voice.chunks.push(e.data);
  const vad = makeVad({ silenceMs: VOICE_END_MS });                       // 8.13: 1.2 s of quiet ends your turn (was 1.6 s)
  stream.getAudioTracks().forEach((t) => { t.onended = () => { if (voice.listening) { toast('The microphone was disconnected.', 6000); stopListening(); } }; });
  try {                                                                    // level meter + silence detection (best effort)
    const Ctx = window.AudioContext || window.webkitAudioContext;
    voice.ctx = new Ctx(); const an = voice.ctx.createAnalyser(); an.fftSize = 1024;
    voice.ctx.resume?.().catch(() => {});                                 // 7.2.1: a suspended context would only read silence
    voice.meterRan = false;
    voice.ctx.createMediaStreamSource(stream).connect(an);
    const buf = new Float32Array(an.fftSize);
    voice.meter = setInterval(() => {
      if (voice.ctx?.state !== 'running') return;                        // no level yet: never judge silence from a stopped meter
      voice.meterRan = true;
      an.getFloatTimeDomainData(buf);
      let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      const level = Math.sqrt(sum / buf.length);
      voice.peak = Math.max(voice.peak || 0, level);
      $('#voiceOverlay').style.setProperty('--lvl', Math.min(1, level * 12).toFixed(2));
      const v = vad.feed(level, performance.now());
      if (v === 'speech') $('#voiceText').textContent = 'Listening… (stops when you pause)';
      if (v.startsWith('stop:')) {
        // 7.2.1: only true silence is discarded; any real sound (even very quiet) goes to Whisper, which decides if it's speech
        if (v === 'stop:nospeech' && micVerdict(voice.peak, voice.meterRan) === 'silent') {
          voice.discard = true; voice.conversation = false; toast(micSilentMessage(voice.micLabel), 12000);
        }
        stopListening();
      }
    }, 100);
  } catch { /* no Web Audio: Stop button and the 60 s limit still end it */ }
  voice.mediaRec.onstop = async () => {
    // 8.13 (owner: "mic stays open after a question"): in a voice conversation the microphone is handed to the interruption
    // watcher of the answer (no new start-up delay, so even an instant interruption keeps every word); released after 20 s unused
    if (voice.conversation && bargeOn() && !voice.discard) keepMic(stream); else stream.getTracks().forEach((t) => t.stop());
    voice.stream = null; stopMeter();
    if (voice.discard) { voice.discard = false; showVoiceUI(false); return; }
    $('#voiceText').textContent = 'Turning your words into text on this computer…';   // 8.13 (Whisper works after you stop talking)
    const blob = new Blob(voice.chunks, { type: voice.mediaRec?.mimeType || 'audio/webm' });
    const form = new FormData(); form.append('file', blob, 'speech.webm');
    if (speechLang().whisper) form.append('language', speechLang().whisper);   // 9.9: the language you chose
    else if (voice.lastLang) form.append('hint', voice.lastLang);             // 8.7: short clips stay in the language of earlier turns
    try {
      const r = await api('/transcribe', { method: 'POST', form, timeout: 120000 });
      if (r.text && r.language && !r.hinted && (r.language_probability ?? 0) >= 0.8) voice.lastLang = r.language;   // a hinted result never confirms itself
      maybeSuggestAccurate(r);                                           // 8.13
      showVoiceUI(false);
      if (r.text) deliverTranscript(r.text);
      else {
        voice.conversation = false; releaseKeptMic();
        // 7.2.1: say what happened: nothing reached the app, very quiet sound, or sound without recognisable speech
        const verdict = micVerdict(voice.peak, voice.meterRan);
        toast(verdict === 'silent' ? micSilentMessage(voice.micLabel)
          : verdict === 'very-quiet' ? 'Your microphone is very quiet, so no speech was recognised. Speak closer, or raise its input level in Windows Settings → System → Sound → Input.'
            : 'No speech was recognised. Speak a little closer to the microphone and try again.', 10000);
      }
    } catch (e) {
      showVoiceUI(false); voice.conversation = false;
      if (e.status === 409) { voice.status = null; showVoiceSetup(voicePlan('local', await voiceStatus(true), Boolean(SR), true)); return; }
      toast(`Transcription failed: ${e.message}`, 8000);
    }
  };
  voice.listening = true;
  voice.mediaRec.start(250);
  $('#voiceText').textContent = 'Listening… speak now';
  clearTimeout(voice.maxTimer);
  voice.maxTimer = setTimeout(stopListening, 60000);             // safety limit (the VAD usually stops much earlier)
}

/** 7.1.0: Settings → Voice → Test microphone: 5 s of live level from the chosen microphone, which device it is, and a plain
 *  verdict. Nothing is recorded or sent anywhere; the microphone is released at the end. */
async function testMicrophone() {
  const out = $('#micTestOut'), bar = $('#micTestBar'), btn = $('#micTest');
  if (voice.listening) { out.textContent = 'Stop listening first.'; return; }
  let stream;
  voice.micOverride = null; voice.micRaw = false; voice.micDead = null;   // 8.11.1: the test starts from the chosen microphone
  try { stream = await openWorkingMic((m) => { out.textContent = m; }); } catch (e) { out.textContent = micErrorMessage(e); return; }
  const label = stream.getAudioTracks()[0]?.label || 'the default microphone';
  btn.disabled = true; out.textContent = `Listening to “${label}” for 5 seconds: say something…`;
  let peak = 0, ctx, ran = false;                                   // 7.2.1: ran = the level meter really sampled
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext; ctx = new Ctx();
    await ctx.resume?.().catch(() => {});
    const an = ctx.createAnalyser(); an.fftSize = 1024; ctx.createMediaStreamSource(stream).connect(an);
    const buf = new Float32Array(an.fftSize), t0 = performance.now();
    await new Promise((done) => {
      const tick = () => {
        if (ctx.state === 'running') ran = true;
        an.getFloatTimeDomainData(buf); let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
        const lvl = Math.sqrt(sum / buf.length); peak = Math.max(peak, lvl);
        bar.style.width = `${Math.min(100, Math.round(lvl * 1200))}%`;
        if (performance.now() - t0 < 5000) requestAnimationFrame(tick); else done();
      };
      tick();
    });
  } finally { stream.getTracks().forEach((t) => t.stop()); try { ctx?.close(); } catch { /* closed */ } bar.style.width = '0'; btn.disabled = false; }
  const verdict = micVerdict(peak, ran || peak > 0), level = ` (level ${peak.toFixed(4)})`;
  out.textContent = verdict === 'silent' ? micSilentMessage(label) + level
    : verdict === 'unknown' ? `The level of “${label}” couldn't be measured in this browser; try speaking to Abhify to check it.`
      : verdict === 'very-quiet' ? `“${label}” picks up sound, but very quietly${level}. Abhify will still try to understand you; for best results raise its input level in Windows Settings → System → Sound → Input.`
        : verdict === 'quiet' ? `“${label}” works, but it's quiet${level}. Speak closer or raise its input volume in Windows sound settings.`
          : `✓ “${label}” works and picks up your voice${level}.`;
  renderVoiceSettings();                                               // device names appear once the microphone was allowed
}

/** Stop listening. The audio heard so far is transcribed (unless [discard]); the microphone is released immediately. */
function stopListening(discard = false) {
  if (voice.bargeRec) { finishBargeCapture(discard); return; }        // 8.13: an interruption captured on the watching microphone
  clearTimeout(voice.maxTimer);
  voice.listening = false;
  if (discard) voice.discard = true;
  if (voice.rec) { try { voice.rec.stop(); } catch { /* already stopped */ } }
  if (voice.mediaRec && voice.mediaRec.state === 'recording') voice.mediaRec.stop();
  else { voice.stream?.getTracks().forEach((t) => t.stop()); voice.stream = null; stopMeter(); if (!voice.rec) showVoiceUI(false); }
}

function showVoiceUI(on, text) {
  $('#voiceOverlay').classList.toggle('hidden', !on);
  $('#voiceSetup')?.classList.add('hidden'); $('#voiceLive')?.classList.remove('hidden');
  $('#voiceFab').classList.toggle('rec', on);
  $('#chatMic').classList.toggle('rec', on);
  $('#voiceHandsFree')?.classList.toggle('hidden', !(on && voice.conversation));
  if (text) $('#voiceText').textContent = text;
  if (on) setVoicePhase('listening'); else if (voice.phase === 'listening') setVoicePhase('idle');   // 8.11
  if (!on) voice.listening = false;
  updateOrb();
}

/** 7.1: the overlay explains what local voice needs (and offers the browser's recognition, with its privacy note). */
function showVoiceSetup(plan) {
  if (!plan || plan.use) { if (plan?.use) startListening(voice.mode); return; }
  const msg = {
    download: plan.downloading ? `Downloading the speech model (about ${plan.mb || '?'} MB)… You can keep using Abhify.AI meanwhile.`
      : `Voice input runs on this computer with the Whisper speech model, which isn't installed yet. It is a one-time download of about ${plan.mb || '?'} MB from Hugging Face; after that, voice works offline and your audio never leaves this computer.` + (plan.error ? ` Last attempt: ${plan.error}` : ''),
    unavailable: 'This copy of Abhify.AI has no local speech engine.',
    nobackend: 'The Abhify.AI app on your computer isn\'t reachable, so private (local) voice input isn\'t available now.',
    consent: 'Speech recognition in this browser is done by the browser\'s maker: what you say is sent to their speech service (Google for Chrome, Microsoft for Edge, Apple for Safari) and returned as text. Abhify.AI itself doesn\'t record or upload your voice. Allow it for this browser?',
  }[plan.setup];
  $('#voiceSetupText').textContent = msg;
  $('#voiceDl').classList.toggle('hidden', plan.setup !== 'download' || plan.downloading);
  $('#voiceDl').textContent = `Download (${plan.mb || '?'} MB)`;
  $('#voiceUseBrowser').classList.toggle('hidden', !SR);
  $('#voiceUseBrowser').textContent = plan.setup === 'consent' ? 'Allow and listen' : 'Use the browser\'s recognition instead';
  $('#voiceOverlay').classList.remove('hidden'); $('#voiceLive').classList.add('hidden'); $('#voiceSetup').classList.remove('hidden');
  if (plan.downloading) pollVoiceDownload();
}

async function downloadVoiceModel() {
  try { voice.status = await api('/voice/model/download', { method: 'POST', body: { confirm: true }, timeout: 15000 }); voice.statusAt = Date.now(); }
  catch (e) { toast(`Download not started: ${e.message}`, 7000); return; }
  showVoiceSetup(voicePlan('local', voice.status, Boolean(SR), true)); renderVoiceSettings();
}
function pollVoiceDownload() {
  clearTimeout(voice.poll);
  voice.poll = setTimeout(async () => {
    const st = await voiceStatus(true); renderVoiceSettings();
    const plan = voicePlan('local', st, Boolean(SR), true);
    const open = !$('#voiceSetup').classList.contains('hidden') && !$('#voiceOverlay').classList.contains('hidden');
    if (plan.use) { if (open) { closeVoiceOverlay(); toast('✅ The speech model is installed. Press the microphone to talk.'); } return; }
    if (plan.downloading) { if (open) showVoiceSetup(plan); else pollVoiceDownload(); return; }
    if (open) showVoiceSetup(plan); else if (plan.error) toast(plan.error, 7000);
  }, 2000);
}
function closeVoiceOverlay() { $('#voiceOverlay').classList.add('hidden'); $('#voiceSetup').classList.add('hidden'); $('#voiceLive').classList.remove('hidden'); }

/** 7.1: the browser's recognition only after the user chose it here (the note says where the audio goes). */
function useBrowserVoice() {
  store.set(VOICE_LS.srOk, '1');                                     // the user just read where the audio goes and agreed
  if (PLATFORM !== 'web') { state.voiceEngine = 'browser'; store.set(VOICE_LS.engine, 'browser'); }
  closeVoiceOverlay(); if (PLATFORM !== 'web') toast('Using the browser\'s speech recognition (audio is sent to its speech service). Change it in Settings → Voice.', 7000);
  startListening(voice.mode);
}

/** Short voice commands (navigation, progress); true when [raw] was one. */
function voiceCommand(raw) {
  const t = raw.toLowerCase().trim();
  const has = (...w) => w.some((x) => new RegExp(`\\b${x}\\b`).test(t));
  if (t.split(/\s+/).length > 4) return false;
  if (!/^(?:open|go to|show|start|read|what(?:'s| is) my|my|next|previous|back|refresh|help)\b/.test(t)) return false;   // 7.1.0: commands start with a command word; anything else is a question
  if (has('news', 'headlines')) { switchTab('news'); speak('Here are the latest AI headlines'); return true; }
  if (has('interview')) { switchTab('interview'); speak('Opening interview questions'); return true; }
  if (has('quiz', 'mcq', 'test')) { switchTab('mcq'); speak('Starting the quiz'); return true; }
  if (/^(?:open|go to|show)(?: the)? (?:chat|assistant)$/.test(t)) { switchTab('chat'); return true; }   // 7.1.0: only an explicit command, and no spoken "How can I help?"
  if (has('next')) { if (current === 'mcq') { state.quiz.index++; state.quiz.selected = null; renderMCQ(); } return true; }
  if (has('previous', 'back')) { if (current === 'mcq' && state.quiz.index > 0) { state.quiz.index--; renderMCQ(); } return true; }
  if (has('progress', 'score')) {
    const p = state.progress;
    speak(`You've answered ${p.mcq_correct} out of ${p.mcq_total} questions correctly, with a ${p.streak_days || 0} day streak.`); return true;
  }
  if (has('help', 'commands')) { speak('Say news, interview, quiz, chat, next, previous, or my progress. Or just ask me any AI question.'); return true; }
  if (has('refresh')) { loadNews(true); speak('Refreshing the news'); return true; }
  return false;
}

/** 7.1: where a transcript goes. Hands-free conversation: sent at once. Otherwise: a command runs; anything else is put in the
 *  message box to check, edit and send (or discard), and its answer is read aloud. */
function deliverTranscript(raw) {
  const fix = vocabApply(String(raw || '').trim());                   // 10.3 (P1): corrected with your words; the heard text is kept
  const text = fix.text.trim();
  voice.lastHeard = fix.heard;
  if (fix.note && (voice.first || voice.conversation || voice.mode === 'command')) toast(fix.note, 8000, 'info');   // every change is shown
  if (voice.first) { voiceFirstTurn(text); return; }                  // 8.0 Voice-first mode (stop phrases, silence limit)
  if (!text) return;
  if (voice.mode === 'command' && voiceCommand(text)) { voice.conversation = false; return; }
  if (voice.conversation) { setVoicePhase('processing'); return sendChat(text, { speakAnswer: true, interrupt: true }); }   // 8.11: phase shown; 8.13: replaces a running answer
  switchTab('chat');
  const ta = $('#chatText');
  const before = ta.value.trim();
  ta.value = before ? `${before} ${text}` : text;
  ta.dispatchEvent(new Event('input')); ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
  voice.pendingSpeak = true;
  $('#voiceReview').classList.remove('hidden');
  const note = $('#vocabNote'), useHeard = $('#vocabUseHeard');      // 10.3 (P1): what was corrected, and a way back
  if (note) { note.textContent = fix.note; note.classList.toggle('hidden', !fix.note); }
  if (useHeard) {
    useHeard.classList.toggle('hidden', !fix.note);
    useHeard.onclick = () => {
      ta.value = before ? `${before} ${fix.heard}` : fix.heard; ta.dispatchEvent(new Event('input')); ta.focus();
      note?.classList.add('hidden'); useHeard.classList.add('hidden');
    };
  }
}
/* ---------- 10.3 (P1) personal vocabulary: see vocab-ui.js ---------- */
let vocabModule = null;
function vocabReady() {
  if (!vocabModule) import('./vocab-ui.js').then((m) => { vocabModule = m; return m.load(); }).catch(() => {});
}
function vocabApply(text) {
  try { return vocabModule ? vocabModule.apply(text) : { text, heard: text, note: '' }; } catch { return { text, heard: text, note: '' }; }
}
/* ---------- 10.3 (P2) push-to-talk ----------
   A shortcut you hold while you speak (Settings → Voice; Ctrl+Shift+Space by default, Ctrl+Alt+Space, or Off; neither is used by
   Abhify.AI or the browser), and press-and-hold on the Chat microphone. Listening starts only on the key press or the press of
   the button, and stops when you let go. Nothing listens in the background because of it. */
const ptt = { active: false, timer: 0, held: false, suppressClick: false };
const pttKey = () => { const v = store.get(VOICE_LS.ptt); return v === null || v === undefined ? 'ctrl+shift+space' : v; };
/** Pure: does a key event match the chosen shortcut ('' = off)? */
function pttMatch(e, key) {
  if (!key || e.code !== 'Space') return false;
  const want = { ctrl: key.includes('ctrl'), shift: key.includes('shift'), alt: key.includes('alt') };
  return e.ctrlKey === want.ctrl && e.shiftKey === want.shift && e.altKey === want.alt && !e.metaKey;
}
function pttStart(mode) {
  if (ptt.active || voice.listening || voice.starting) return;
  ptt.active = true; voice.conversation = false;
  startListening(mode);
}
function pttStop() {
  if (!ptt.active) return;
  ptt.active = false;
  const until = Date.now() + 4000;                                   // the microphone may still be opening: stop as soon as it listens
  (function stopWhenListening() {
    if (voice.listening) { stopListening(); return; }
    if (voice.starting && Date.now() < until) setTimeout(stopWhenListening, 100);
  })();
}
function wirePushToTalk() {
  document.addEventListener('keydown', (e) => {
    if (!pttMatch(e, pttKey())) return;
    e.preventDefault();
    if (!e.repeat) pttStart('command');
  });
  document.addEventListener('keyup', (e) => {
    if (!ptt.active || ptt.held) return;
    if (e.code === 'Space' || e.key === 'Control' || e.key === 'Shift' || e.key === 'Alt') { e.preventDefault(); pttStop(); }
  });
  window.addEventListener('blur', () => { if (ptt.active && !ptt.held) pttStop(); });   // focus lost while holding: stop
  const mic = $('#chatMic');
  mic.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 || voice.listening || voice.starting) return;
    clearTimeout(ptt.timer);
    ptt.timer = setTimeout(() => { ptt.held = true; ptt.suppressClick = true; mic.setAttribute('aria-pressed', 'true'); pttStart('dictate'); }, 350);
  });
  const release = () => {
    clearTimeout(ptt.timer);
    if (!ptt.held) return;
    ptt.held = false; mic.setAttribute('aria-pressed', 'false'); pttStop();
  };
  mic.addEventListener('pointerup', release); mic.addEventListener('pointercancel', release); mic.addEventListener('pointerleave', release);
}
function clearVoiceReview(discard = false) {
  voice.pendingSpeak = false; $('#voiceReview')?.classList.add('hidden');
  if (discard) { const ta = $('#chatText'); ta.value = ''; ta.dispatchEvent(new Event('input')); ta.focus(); }
}
/** Kept for older callers: a transcript from anywhere. */
function handleTranscript(raw) { deliverTranscript(raw); }

/* ---------- 8.11 Voice interruption (barge-in) ----------
   In a voice conversation, while Abhi reads its answer aloud, the microphone listens with the browser's echo cancellation
   and voice-core.js's rule (learnt room/echo level, 3x above it for 300 ms). When you start talking: the voice stops at once,
   whatever was still to be read is cancelled, the conversation (same chat) stays, and Abhi listens to your new request.
   Nothing is recorded while it watches: only the level is measured, in this page. Settings → Voice → Interrupt by speaking. */
const BARGE_LS = 'abhify_barge_in';
const bargeOn = () => store.get(BARGE_LS) !== '0';
let voiceCoreMod = null;
async function voiceCore() { voiceCoreMod ??= await import('./voice-core.js'); return voiceCoreMod; }
voice.metrics = voice.metrics || {};
function setVoicePhase(phase) {                              // idle | listening | processing | speaking | interrupted
  voice.phase = phase; document.body.dataset.voice = phase;
  const label = $('#speakChip span');
  if (label) label.textContent = reader.waiting && !reader.i ? (voice.barge ? '💭 Thinking · talk to interrupt' : '💭 Thinking')   // 8.13
    : phase === 'speaking' && voice.barge ? '🔊 Speaking · talk to interrupt' : '🔊 Reading aloud';
}
async function startBargeIn() {
  if (!bargeOn() || voice.barge || voice.bargeStarting || voice.listening || !navigator.mediaDevices?.getUserMedia) return;
  voice.bargeStarting = true;
  let stream;
  if (voice.keptPending) await voice.keptPending;                         // 8.13: a microphone being opened for this answer
  let kept = takeKeptMic();                                                // 8.13: the question's microphone, already listening
  try { stream = kept ? kept.stream : await openMic(); } catch { voice.bargeStarting = false; return; }   // no microphone: Stop still works
  voice.bargeStarting = false;
  if (reader.state !== 'playing' || reader.owner !== 'voice' || voice.listening) { stream.getTracks().forEach((t) => t.stop()); try { kept?.ctx?.close(); } catch { /* closed */ } return; }
  const { makeBargeIn, BARGE } = await voiceCore();
  // 8.13: while Abhi is still thinking nothing plays, so there is no echo to learn: listen at once (no 300 ms calibration that
  // could learn your own voice as "background"); once the voice is audible the echo level is learnt, unless you are already talking
  let audible = false, last = 'quiet', lastLoud = -1e9, learn = null;          // already speaking: the echo is learnt on the first tick
  // the echo learnt while Abhi speaks is capped lower here (0.04, so the trigger is at most 0.12): if you start talking exactly
  // when its voice starts, your voice can't be learnt as "echo" (seen in testing); echo after the browser's canceller is < 0.02
  const ECHO = { ...BARGE, floorCap: 0.04 };
  let det = makeBargeIn({ ...BARGE, calibMs: 0 });
  let ctx;
  try {
    // 8.13 (owner: "the new question must not be lost"): the last PREROLL_S of sound is kept in memory only (never saved or
    // sent) so the words said before the interruption was recognised (300 ms + the hand-over) start the new question.
    const g = kept?.ctx ? kept : micTap(stream); kept = null;
    ctx = g.ctx; const { src, ring, tap } = g;
    const an = ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
    const buf = new Float32Array(an.fftSize);
    voice.barge = { stream, ctx, tap, src, ring, timer: setInterval(() => {
      if (ctx.state !== 'running') return;
      an.getFloatTimeDomainData(buf); let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      const level = Math.sqrt(sum / buf.length), now = performance.now();
      if (voice.bargeRec) { bargeCaptureTick(level); return; }           // capturing your new question
      if (audible !== !reader.waiting) {
        audible = !reader.waiting;
        // relearn the echo once Abhi's voice is audible, but never while you are talking (before it speaks, loud = you): the
        // levels of the next 300 ms are collected and their quietest fifth is the echo (speech has pauses, echo doesn't); meanwhile
        // the previous detector keeps listening with a raised minimum, so a sentence that starts right now is not missed
        if (audible && last !== 'rising' && now - lastLoud > 400) learn = { until: now + BARGE.calibMs, levels: [], keep: makeBargeIn({ ...BARGE, calibMs: 0, minLevel: 0.05 }) };
      }
      if (!audible && level >= BARGE.minLevel) lastLoud = now;
      if (learn) {
        learn.levels.push(level);
        if (learn.keep.feed(level, now) === 'barge') { learn = null; last = 'barge'; }
        else if (now >= learn.until) {
          const q = learn.levels.slice().sort((a, b) => a - b)[Math.floor(learn.levels.length * 0.2)] ?? 0;
          det = makeBargeIn({ ...ECHO, calibMs: 0, initFloor: Math.min(q, ECHO.floorCap) }); learn = null;
        }
        if (last !== 'barge') return;
      }
      if (last !== 'barge') last = det.feed(level, now);
      if (voice.barge) { voice.barge.level = level; voice.barge.state = last; }   // shown in diagnostics only
      if (last !== 'barge') return;
      const t0 = performance.now();
      if (tap) startBargeCapture(ring.take(), ctx.sampleRate);          // 8.13: first, so this microphone keeps listening (nothing lost)
      reader.stop();                                                     // the voice stops and nothing queued is read
      naturalSynth.cancel?.();                                           // 8.13: also a natural-voice clip that is playing or loading
      voice.metrics.ttsCancelMs = Math.round(performance.now() - t0);
      setVoicePhase('interrupted');
      voice.conversation = true;                                          // 8.13: what you say now is sent at once and answered aloud
      if (tap) { setVoicePhase('listening'); return; }
      stopBargeIn();
      startListening(voice.mode);                                         // same conversation: your new request is heard
    }, 50) };
    setVoicePhase('speaking');
  } catch { stream.getTracks().forEach((t) => t.stop()); try { ctx?.close(); } catch { /* closed */ } }
}
/* 8.13 (owner): Standard (base) doesn't understand Hindi well (measured: wrong script or translated into English). When it hears
   Hindi, Urdu-script or another Indian language, Abhi offers once to switch to More accurate; nothing downloads unless you agree. */
/* 10.2 (owner: "desktop doesn't hear my voice as accurately as the phone"): the same one-time offer also comes after
   UNSURE_LIMIT clips in a row that Whisper itself was unsure about (confidence below UNSURE_BELOW) on Standard. */
const SUGGEST_LS = 'abhify_suggest_accurate_v1';
const UNSURE_BELOW = -0.75, UNSURE_LIMIT = 3;
function suggestAccurate(status, r, asked, unsure = 0, limit = 3) {       // pure (tested); limit = UNSURE_LIMIT
  if (!(status && status.model === 'base' && !asked && r && r.text)) return false;
  return ['hi', 'ur', 'mr', 'pa', 'bn', 'gu'].includes(r.language) || unsure >= limit;
}
function maybeSuggestAccurate(r) {
  if (r && r.text) voice.unsure = (typeof r.confidence === 'number' && r.confidence < UNSURE_BELOW) ? (voice.unsure || 0) + 1 : 0;
  if (!suggestAccurate(voice.status, r, store.get(SUGGEST_LS), voice.unsure || 0, UNSURE_LIMIT)) return;
  store.set(SUGGEST_LS, '1');
  const small = (voice.status.choices || []).find((c) => c.model === 'small');
  const hindi = ['hi', 'ur', 'mr', 'pa', 'bn', 'gu'].includes(r.language);
  const el = addMsg('bot', '');
  el.querySelector('.bubble').innerHTML = `<div class="app-reply" role="status"><p>🎙 ${hindi ? 'I heard Hindi. The <b>More accurate</b> speech model understands Hindi and Hinglish much better than Standard'
    : "I wasn't sure what I heard a few times. The <b>More accurate</b> speech model understands accents, names and fast speech much better than Standard"} and still works offline${small && !small.installed ? ` (one-time download, about ${small.mb} MB)` : ''}.${hindi ? '' : ' Setting the language you speak in Settings → Voice also helps.'}</p>
    <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-stt-accurate="yes">Switch to More accurate</button><button type="button" class="btn btn-ghost btn-sm" data-stt-accurate="no">Not now</button></div></div>`;
}
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-stt-accurate]'); if (!b) return;
  const row = b.closest('.row-tight'); row?.remove();
  if (b.dataset.sttAccurate !== 'yes') return;
  await chooseWhisper('small');
  if (voice.status && !voice.status.ready) downloadVoiceModel();          // the user just agreed (size shown above)
});

/* 8.13: the microphone of a spoken question, kept for the answer's interruption watcher (nothing is recorded meanwhile). */
const KEEP_MIC_MS = 20000;
/** A microphone stream with its audio graph and the in-memory pre-roll ring (started at once, so words said while Abhi
 *  transcribes or starts thinking are already kept when an interruption is recognised). */
function micTap(stream) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const ctx = new Ctx(); ctx.resume?.().catch(() => {});
  const src = ctx.createMediaStreamSource(stream), ring = makePcmRing(ctx.sampleRate, PREROLL_S);
  let tap = null;
  if (canCaptureHere()) {
    try {
      tap = ctx.createScriptProcessor(4096, 1, 1); const mute = ctx.createGain(); mute.gain.value = 0;
      tap.onaudioprocess = (e) => { const x = new Float32Array(e.inputBuffer.getChannelData(0)); if (voice.bargeRec) voice.bargeRec.pcm.push(x); else ring.push(x); };
      src.connect(tap); tap.connect(mute); mute.connect(ctx.destination);
    } catch { tap = null; }
  }
  return { stream, ctx, src, ring, tap };
}
function keepMic(stream) {
  releaseKeptMic();
  try { voice.keptMic = micTap(stream); } catch { voice.keptMic = { stream }; }
  voice.keptTimer = setTimeout(releaseKeptMic, KEEP_MIC_MS);
}
function takeKeptMic() {
  const k = voice.keptMic; clearTimeout(voice.keptTimer); voice.keptMic = null;
  if (k && k.stream.getAudioTracks().some((t) => t.readyState === 'live')) return k;
  if (k) { k.stream.getTracks().forEach((t) => t.stop()); try { k.ctx?.close(); } catch { /* closed */ } }
  return null;
}
/** 8.13: for a spoken answer, the microphone (and its in-memory pre-roll) is opened when the question is sent, so words said
 *  the very moment Abhi starts thinking are kept. Only when interrupting by speaking is on and this computer transcribes. */
function prepareBargeMic() {
  if (voice.keptMic || voice.keptPending || !bargeOn() || !canCaptureHere() || !navigator.mediaDevices?.getUserMedia) return;
  if (voice.barge && !voice.bargeRec) {                                   // the previous answer's watcher hands over its microphone
    const b = voice.barge; voice.barge = null; clearInterval(b.timer);
    voice.keptMic = { stream: b.stream, ctx: b.ctx, src: b.src, ring: b.ring, tap: b.tap };
    voice.keptTimer = setTimeout(releaseKeptMic, KEEP_MIC_MS);
    return;
  }
  if (voice.barge) return;
  voice.keptPending = openMic().then((st) => keepMic(st)).catch(() => {}).finally(() => { voice.keptPending = null; });
}
function releaseKeptMic() {
  clearTimeout(voice.keptTimer); const k = voice.keptMic; voice.keptMic = null; if (!k) return;
  k.stream.getTracks().forEach((t) => t.stop()); try { k.tap?.disconnect(); k.ctx?.close(); } catch { /* closed */ }
}

/* 8.13 interruption without losing words: a small in-memory ring of the latest microphone samples (pure, tested). */
const PREROLL_S = 1.2;
function makePcmRing(rate, seconds) {
  const max = Math.round(rate * seconds); let parts = [], n = 0;
  return {
    push(x) { parts.push(x); n += x.length; while (parts.length > 1 && n - parts[0].length >= max) n -= parts.shift().length; },
    take() { const out = parts; parts = []; n = 0; return out; },
    get length() { return n; },
  };
}
/** 16-bit mono WAV at 16 kHz from Float32 chunks at [rate] (pure, tested). */
function pcmToWav(chunks, rate, outRate = 16000) {
  const total = chunks.reduce((a, c) => a + c.length, 0), all = new Float32Array(total);
  let o = 0; for (const c of chunks) { all.set(c, o); o += c.length; }
  const step = rate / outRate, n = Math.floor(total / step), pcm = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * step), b = Math.min(total, Math.floor((i + 1) * step)); let sum = 0;
    for (let k = a; k < b; k++) sum += all[k];
    const v = Math.max(-1, Math.min(1, b > a ? sum / (b - a) : 0)); pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  const buf = new ArrayBuffer(44 + pcm.length * 2), d = new DataView(buf);
  const str = (off, t) => { for (let i = 0; i < t.length; i++) d.setUint8(off + i, t.charCodeAt(i)); };
  str(0, 'RIFF'); d.setUint32(4, 36 + pcm.length * 2, true); str(8, 'WAVE'); str(12, 'fmt '); d.setUint32(16, 16, true); d.setUint16(20, 1, true);
  d.setUint16(22, 1, true); d.setUint32(24, outRate, true); d.setUint32(28, outRate * 2, true); d.setUint16(32, 2, true); d.setUint16(34, 16, true);
  str(36, 'data'); d.setUint32(40, pcm.length * 2, true); new Int16Array(buf, 44).set(pcm);
  return new Blob([buf], { type: 'audio/wav' });
}
/** The interruption is captured here only with this computer's Whisper ready; otherwise the normal listening start is used. */
function canCaptureHere() {
  return PLATFORM !== 'web' && state.voiceEngine === 'local' && transcriberReachable() && Boolean(voice.status?.ready) && Boolean(window.AudioContext || window.webkitAudioContext);
}
function startBargeCapture(preroll, rate) {
  voice.bargeRec = { pcm: preroll, rate, vad: makeVad({ silenceMs: VOICE_END_MS }), t0: performance.now(), peak: 0 };
  voice.listening = true; voice.discard = false;
  showVoiceUI(true, 'Listening… (stops when you pause)');
  clearTimeout(voice.maxTimer); voice.maxTimer = setTimeout(() => stopListening(), 60000);
}
function bargeCaptureTick(level) {
  const r = voice.bargeRec; if (!r) return;
  r.peak = Math.max(r.peak, level);
  $('#voiceOverlay')?.style.setProperty('--lvl', Math.min(1, level * 12).toFixed(2));
  const v = r.vad.feed(level, performance.now());
  if (v.startsWith('stop:')) stopListening();
}
async function finishBargeCapture(discard) {
  const r = voice.bargeRec; voice.bargeRec = null; stopBargeIn(); clearTimeout(voice.maxTimer); voice.listening = false;
  if (!r || discard) { showVoiceUI(false); return; }
  $('#voiceText').textContent = 'Turning your words into text on this computer…';
  const form = new FormData(); form.append('file', pcmToWav(r.pcm, r.rate), 'speech.wav');
  if (speechLang().whisper) form.append('language', speechLang().whisper);
  else if (voice.lastLang) form.append('hint', voice.lastLang);
  try {
    const res = await api('/transcribe', { method: 'POST', form, timeout: 120000 });
    if (res.text && res.language && !res.hinted && (res.language_probability ?? 0) >= 0.8) voice.lastLang = res.language;
    maybeSuggestAccurate(res);                                           // 8.13
    showVoiceUI(false);
    if (res.text) deliverTranscript(res.text);
    else { voice.conversation = false; toast('No speech was recognised. Speak a little closer to the microphone and try again.', 8000); }
  } catch (e) { showVoiceUI(false); voice.conversation = false; toast(`Transcription failed: ${e.message}`, 8000); }
}

function stopBargeIn() {
  const b = voice.barge; if (!b) return;
  voice.barge = null; clearInterval(b.timer);
  try { b.tap?.disconnect(); } catch { /* gone */ }
  b.stream.getTracks().forEach((t) => t.stop());
  try { b.ctx.close(); } catch { /* closed */ }
}

/** 7.1: after the reader changes: the "Reading aloud · Stop" chip, and Hands-free conversation listens again when a spoken
 *  answer has been read to the end. */
function onReaderChange() {
  const chip = $('#speakChip');
  if (chip) chip.classList.toggle('hidden', !(reader.state === 'playing' && reader.owner !== 'news'));
  $$('[data-listen]').forEach((b) => {
    const on = reader.state === 'playing' && reader.owner === `msg:${b.closest('.msg-tools')?.dataset.ans}`;
    b.classList.toggle('active', on); const l = b.querySelector('span'); if (l) l.textContent = on ? 'Stop' : 'Listen';
  });
  if (reader.state === 'error' && reader.owner !== 'news' && reader.error) toast(reader.error, 6000);
  if (reader.state === 'playing' && reader.owner === 'voice') startBargeIn(); else if (!voice.bargeRec) stopBargeIn();   // 8.11; 8.13: every spoken answer; kept while capturing
  if (reader.state === 'playing' && reader.owner === 'voice') setVoicePhase(voice.barge ? 'speaking' : voice.phase);         // 8.13: Thinking/Speaking label
  if (reader.state !== 'playing' && voice.phase === 'speaking') setVoicePhase('idle');
  if (reader.state === 'ended' && reader.owner === 'voice' && voice.conversation && (state.handsFree || voice.first) && !voice.listening)
    setTimeout(() => { if (voice.conversation && !voice.listening && reader.state !== 'playing') startListening(voice.mode); }, 350);
}

/** Settings → Voice: engine, model status/download, microphone, read-aloud mode and voice, Hands-free. */
async function renderNaturalVoice() {
  const box = $('#naturalVoice'); if (!box) return;
  if (PLATFORM === 'web') { box.remove(); return; }
  const s = nvSettings();
  $('#nvOn').checked = s.on; $('#nvGender').value = s.gender; $('#nvLang').value = s.lang;
  let st; try { st = await api('/voice/natural', { timeout: 8000 }); } catch (e) { $('#nvList').innerHTML = `<p class="small muted">${esc(e.message === 'offline' ? 'Needs the Abhify.AI app on this computer.' : e.message)}</p>`; return; }
  const mb = (b) => `${Math.round(b / 1048576)} MB`;
  $('#nvList').innerHTML = st.voices.map((v) => { const d = v.download || {};
    const busy = d.state === 'downloading', pct = busy && d.total ? Math.round(100 * (d.done || 0) / d.total) : 0;
    return `<div class="list-item" data-nv="${esc(v.id)}"><div class="text"><b>${esc(v.label)}</b> <span class="muted">${esc(v.name)}</span>
      <div class="meta">${v.installed ? 'Downloaded' : `${mb(v.bytes)}${st.engine.installed ? '' : ` + engine ${mb(st.engine.bytes)}`}`} · licence ${esc(v.license)}${d.state === 'error' ? ` · <span class="err">${esc(d.error)}</span>` : ''}${busy ? ` · downloading ${pct}%` : ''}</div>
      ${d.state === 'error' && !v.installed ? `<div class="meta nv-manual">Download in your browser, then press Import below:${(v.urls || []).map((u, i) => (v.have?.[i ? 'json' : 'onnx'] ? ` ✓ ${i ? 'settings file' : 'voice file'}` : ` <a href="${esc(u)}" target="_blank" rel="noopener">${i ? 'settings file (.onnx.json)' : `voice file (.onnx, ${mb(v.bytes)})`}</a>`)).join(' ·')}${st.engine.installed ? '' : ` · <a href="${esc(st.engine.url)}" target="_blank" rel="noopener">engine (.whl, ${mb(st.engine.bytes)})</a>`}</div>` : ''}</div>
      <span class="actions">${v.installed ? `<button type="button" class="btn btn-ghost btn-sm" data-nvact="del">Remove</button>` : `<button type="button" class="btn btn-primary btn-sm" data-nvact="get" ${busy ? 'disabled' : ''}>${busy ? 'Downloading…' : 'Download'}</button>`}</span></div>`; }).join('')
    + `<p class="muted small">Engine: Piper 1.3 (${esc(st.engine.license)}), from ${esc(st.engine.source)}; voices from huggingface.co/rhasspy/piper-voices. Every file is checked against its published SHA-256 before use. Non-commercial (NC) voices are for your personal use.</p>`
    + '<div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" id="nvImport">Import downloaded files…</button><span class="small muted">If downloads fail on this network: files you downloaded in a browser are checked (SHA-256) and installed.</span></div>';
  if (st.voices.some((v) => v.download?.state === 'downloading')) setTimeout(() => { if (!$('#naturalVoice')?.offsetParent) return; renderNaturalVoice(); }, 1500);
}
function bindNaturalVoice() {
  const box = $('#naturalVoice'); if (!box || PLATFORM === 'web') return;
  const save = () => { store.setJson(NV_KEY, { on: $('#nvOn').checked, gender: $('#nvGender').value, lang: $('#nvLang').value }); };
  ['#nvOn', '#nvGender', '#nvLang'].forEach((id) => $(id).addEventListener('change', save));
  const imp = Object.assign(document.createElement('input'), { type: 'file', multiple: true, accept: '.onnx,.json,.whl', hidden: true });   // 8.11.1
  box.appendChild(imp);
  imp.addEventListener('change', async () => {
    for (const f of [...imp.files]) {
      const form = new FormData(); form.append('file', f);
      try { const r = await api('/voice/natural/import', { method: 'POST', form, timeout: 300000 }); toast(`✓ Imported ${r.matched}`, 5000); }
      catch (err) { toast(`${f.name}: ${err.message}`, 9000); }
    }
    imp.value = ''; renderNaturalVoice();
  });
  $('#nvList').addEventListener('click', async (e) => {
    if (e.target.closest('#nvImport')) { imp.click(); return; }
    const b = e.target.closest('[data-nvact]'), row = e.target.closest('[data-nv]'); if (!b || !row) return;
    const id = row.dataset.nv;
    try {
      if (b.dataset.nvact === 'get') {
        const v = (await api('/voice/natural')).voices.find((x) => x.id === id);
        if (!confirm(`Download the ${v.label} voice (${Math.round(v.bytes / 1048576)} MB${(await api('/voice/natural')).engine.installed ? '' : ' plus the Piper engine, 13 MB'})?\nLicence: ${v.license}. It runs on this computer; the text you hear never leaves it.`)) return;
        await api(`/voice/natural/download/${id}`, { method: 'POST' });
      } else if (confirm('Remove this voice from this computer? You can download it again later.')) await api(`/voice/natural/${id}`, { method: 'DELETE' });
    } catch (err) { toast(err.message); }
    renderNaturalVoice();
  });
  $('#nvTest').addEventListener('click', () => {
    const s = nvSettings();
    const text = s.lang === 'hi' ? 'नमस्ते! मैं अभि हूँ। आज आपका दिन कैसा रहा?' : s.lang === 'en' ? "Hello! I'm Abhi. How was your day?" : 'Hello! नमस्ते! I\'m Abhi, your companion.';
    if (!s.on) $('#nvMsg').textContent = 'Turn on "Use the natural voice" first; the browser voice is used until then.';
    speak(text, 'test');
  });
}

async function renderVoiceSettings() {
  const box = $('#voiceSettings'); if (!box || $('#settingsSheet').classList.contains('hidden')) return;
  $('#setVoiceEngine').value = state.voiceEngine; $('#setSpeak').value = state.speakMode; $('#setHandsFree').checked = state.handsFree; if ($('#setSpeechLang')) $('#setSpeechLang').value = speechLang().choice; if ($('#setPttKey')) $('#setPttKey').value = pttKey(); if ($('#setBargeIn')) $('#setBargeIn').checked = bargeOn();
  const backend = transcriberReachable();
  const st = backend ? await voiceStatus() : null;
  const line = $('#voiceEngineStatus'), dl = $('#voiceSetDl');
  dl.classList.add('hidden');
  $('#setVoiceEngine').disabled = PLATFORM === 'web';
  if (PLATFORM === 'web') { $('#setVoiceEngine').value = 'browser';
    line.textContent = SR ? `Voice input uses this browser's speech recognition (online, by the browser's maker)${srConsented() ? '' : '; you\'ll be asked once before it is used'}. The Web app never sends audio to a computer of yours.`
      : 'This browser has no speech recognition. Type your questions, or use Chrome, Edge or Safari for voice input.'; }
  else if (!backend) line.textContent = 'The Abhify.AI app on your computer isn\'t reachable: local voice is unavailable.';
  else if (!st) line.textContent = 'Local speech status unavailable from this device.';
  else if (!st.available) line.textContent = 'This copy of Abhify.AI has no local speech engine.';
  else if (st.ready) line.textContent = `✓ Whisper ${st.model} is installed${st.loaded ? ` (loaded on ${st.device === 'cuda' ? 'the GPU' : 'the CPU'})` : ''}. Works offline.`;
  else if (st.download?.state === 'downloading') { line.textContent = `Downloading Whisper ${st.model} (about ${st.download_mb} MB)…`; pollVoiceDownload(); }
  else { line.textContent = `Whisper ${st.model} isn't installed (one-time download, about ${st.download_mb} MB from Hugging Face).` + (st.download?.error ? ` ${st.download.error}` : ''); dl.classList.remove('hidden'); dl.textContent = `Download (${st.download_mb} MB)`; }
  $('#voiceBrowserNote').classList.toggle('hidden', state.voiceEngine !== 'browser');
  renderWhisperChoice(st);                                               // 8.13
  const mic = $('#setMic'), saved = store.get(VOICE_LS.mic) || '';
  try {
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'audioinput' && d.deviceId !== 'default' && d.deviceId !== 'communications');
    mic.innerHTML = '<option value="">System default microphone</option>' + devs.map((d, i) => `<option value="${esc(d.deviceId)}">${esc(d.label || `Microphone ${i + 1}`)}</option>`).join('');
    mic.value = devs.some((d) => d.deviceId === saved) ? saved : '';
    $('#micHint').textContent = devs.length ? (devs.some((d) => d.label) ? '' : 'Names appear after you allow the microphone once.') : 'No microphone found.';
  } catch { mic.innerHTML = '<option value="">System default microphone</option>'; $('#micHint').textContent = 'The microphone list isn\'t available on this page.'; }
  renderVoiceProfile();                                             // 7.1.0-dev.2: voices, styles, speed, pitch
}
/* 9.0 AI Privacy Firewall (owner: "personal data must never reach an online provider or search service"). The rule is in
   privacy-core.js (same as the backend and Android). The page's network gateway is installed at start-up: every request goes
   only to approved destinations (this site, your own Abhify computer, the model files), and an external request may never carry
   text. The Windows app enforces the firewall again in its backend before anything goes online. */
let privacyMod = null;
async function privacyCore() { privacyMod ??= await import('./privacy-core.js'); return privacyMod; }
privacyCore().then((m) => m.installGateway(window, { ownServer: () => (state.apiBase ? state.apiBase : null) })).catch(() => { /* module missing: nothing external is called by the page */ });
const PF_REASON = { EMAIL: 'email address', PHONE: 'phone number', ADDRESS: 'address', SECRET: 'password or key', CARD_NUMBER: 'card number', ID_NUMBER: 'ID number',
  ACCOUNT_NUMBER: 'account number', LOCAL_PATH: 'file path', PERSONAL_IDENTIFIER: 'your name, contact or project', SENSITIVE_PERSONAL: 'personal health or money',
  PERSONAL_REFERENCE: 'something personal', PRIVATE_CONTEXT_REFERENCE: 'your earlier or private context', DESTINATION_NOT_ALLOWED: 'destination not approved',
  NO_VALID_PASS: 'not inspected', INSPECTION_FAILED: 'inspection failed', EXTERNAL_BODY: 'text to an outside site' };
function pfReasons(list) { return [...new Set((list || []).map((r) => r.split('@')[0].split(':')[0]).map((r) => PF_REASON[r] || (r.startsWith('PRIVATE_SOURCE') ? 'private context' : r.toLowerCase().replace(/_/g, ' '))))].join(', '); }
async function renderPrivacyFirewall() {
  const box = $('#privacyFirewall'); if (!box) return;
  let rows = [], online = null;
  if (PLATFORM === 'web') {
    $('#pfOnline').textContent = 'Not available in the Web app';
    $('#pfNote').textContent = 'The Web app has no online AI providers: a browser can\'t keep an API key secret (anything on this page could read it), so keys are never stored here and no prompt is sent to an AI service. The AI runs in this browser. Every request this page makes goes only to approved destinations (this site and the model files); an outside request may never carry text. A compromised browser or a malicious extension can\'t be protected against by any web page.';
    rows = (await privacyCore()).activity();
  } else {
    try { const r = await api('/privacy/firewall', { timeout: 8000 }); rows = r.activity || []; online = r.online_ai; } catch { rows = []; }
    $('#pfOnline').textContent = online === null ? 'Unknown (backend not reachable)' : online ? 'On (public requests only, after the check)' : 'Off (Privacy Center)';
    try { rows = rows.concat((await privacyCore()).activity()); } catch { /* none */ }
  }
  $('#pfActivity').innerHTML = rows.length ? `<table class="pf-table"><thead><tr><th>Time</th><th>Destination</th><th>Decision</th><th>Why</th></tr></thead><tbody>${rows.slice(0, 20).map((r) =>
    `<tr><td>${esc(new Date(r.ts * 1000).toLocaleString())}</td><td>${esc(r.destination)}</td><td class="${r.decision === 'ALLOWED' ? 'ok' : 'err'}">${esc(r.decision === 'ALLOWED' ? 'Allowed' : 'Blocked')}</td><td>${esc(r.decision === 'ALLOWED' ? 'no personal context found' : pfReasons(r.reasons) || r.classification)}</td></tr>`).join('')}</tbody></table>`
    : '<p class="small muted">No online requests yet. Only the time, destination, decision and reason are kept here, on this device; never what you wrote.</p>';
}
async function testPrivacyFirewall() {
  const out = $('#pfTestOut'); out.textContent = 'Running synthetic checks (fabricated data, no network)…';
  try {
    let r;
    if (PLATFORM === 'web') {
      const m = await privacyCore(); const cases = (await (await fetch('privacy-cases.json')).json()).cases;
      const failed = cases.filter((c) => { const d = m.decide(c.items.map((i) => ({ source: i.source, text: i.text, approved: i.approved })), c.terms); return d.allowed !== c.allowed || d.classification !== c.classification; }).map((c) => c.name);
      r = { passed: cases.length - failed.length, failed, total: cases.length };
    } else r = await api('/privacy/firewall/selftest', { method: 'POST', timeout: 15000 });
    out.textContent = r.failed.length ? `⚠️ ${r.failed.length} of ${r.total} checks failed: ${r.failed.join(', ')}` : `✓ All ${r.total} privacy checks passed on this device.`;
  } catch (e) { out.textContent = `The test couldn't run: ${e.message}`; }
}

/* 8.13 "What's new": once after an update (a browser that already held Abhify.AI data), never on a new install.
   9.2 (owner): this version's features, shown once for every new build (rev = the build). */
const WHATS_NEW = { version: '10.5', rev: CACHE_HINT, key: 'abhify_whatsnew_seen' };
function whatsNewDue(seen, hadData, version = WHATS_NEW.version) { return seen !== version && (Boolean(seen) || hadData); }   // pure (tested)
function initWhatsNew() {
  const card = $('#whatsNew'); if (!card) return;
  const seen = store.get(WHATS_NEW.key);
  if (!whatsNewDue(seen, PRE_EXISTING_DATA, WHATS_NEW.rev)) { if (!seen) store.set(WHATS_NEW.key, WHATS_NEW.rev); return; }
  if (PLATFORM === 'web') card.querySelectorAll('[data-desktop]').forEach((x) => x.remove());   // the Web app has no computer speech model
  $('#whatsNewVer').textContent = WHATS_NEW.version; card.classList.remove('hidden');
  const done = () => { store.set(WHATS_NEW.key, WHATS_NEW.rev); card.classList.add('hidden'); };
  $('#whatsNewOk').addEventListener('click', done);
  $('#whatsNewVoice').addEventListener('click', () => { done(); store.set('abhify_set_cat', 'personal'); openSettings(); });   // 10.4: Settings → Personalization → Appearance (Reduce animations)
}

/** 8.13: Settings → Voice → Speech model (Standard / More accurate / Most accurate). Choosing saves; Download fetches it. */
function renderWhisperChoice(st) {
  const f = $('#whisperModelField'), sel = $('#setWhisperModel'); if (!f || !sel) return;
  const show = PLATFORM !== 'web' && state.voiceEngine === 'local' && Boolean(st?.choices?.length);
  f.classList.toggle('hidden', !show); if (!show) return;
  sel.innerHTML = st.choices.map((c) => `<option value="${esc(c.model)}">${esc(c.label)} · ${c.mb >= 1000 ? (c.mb / 1024).toFixed(1) + ' GB' : c.mb + ' MB'}${c.installed ? ' · installed' : ''}</option>`).join('');
  sel.value = st.model;
}
async function chooseWhisper(model) {
  try { voice.status = await api('/voice/model', { method: 'PUT', body: { model }, timeout: 15000 }); voice.statusAt = Date.now(); }
  catch (e) { toast(`Not changed: ${e.message}`, 7000, 'err'); return; }
  toast(voice.status.ready ? `Speech model: ${model}. Used from your next voice request.` : `Speech model: ${model}. Press Download (${voice.status.download_mb} MB) to install it.`, 7000, voice.status.ready ? 'ok' : 'info');
  renderVoiceSettings();
}

function bindVoice() {
  try { initWhatsNew(); } catch { /* never blocks the app */ }        // 8.13
  $('#pfTest')?.addEventListener('click', testPrivacyFirewall);         // 9.0
  $('#pfRefresh')?.addEventListener('click', renderPrivacyFirewall);
  bindNaturalVoice();
  $('#setWhisperModel')?.addEventListener('change', (e) => chooseWhisper(e.target.value));   // 8.13                                                   // 8.9 natural voice (Piper) settings
  $('#voiceFab').addEventListener('click', () => startListening('command'));
  $('#chatMic').addEventListener('click', () => { if (ptt.suppressClick) { ptt.suppressClick = false; return; } startListening('dictate'); });   // 10.3: a hold is not also a click
  wirePushToTalk();
  $('#voiceStop').addEventListener('click', () => { voice.conversation = false; stopListening(); });
  $('#voiceCancelRec')?.addEventListener('click', () => { voice.conversation = false; stopListening(true); });
  $('#voiceDl').addEventListener('click', downloadVoiceModel);
  $('#voiceUseBrowser').addEventListener('click', useBrowserVoice);
  $('#voiceSetupClose').addEventListener('click', closeVoiceOverlay);
  $('#voiceReviewDiscard').addEventListener('click', () => clearVoiceReview(true));
  $('#speakStop').addEventListener('click', () => { voice.conversation = false; reader.stop(); releaseKeptMic(); });
  $('#chatText').addEventListener('input', (e) => { if (!e.target.value.trim()) clearVoiceReview(); });
  $('#voiceSetDl').addEventListener('click', downloadVoiceModel);
  $('#setVoiceEngine').addEventListener('change', (e) => {
    // 8.13 (owner: "never enable it silently"): the browser's recognition is turned on only after this explicit question
    if (e.target.value === 'browser' && !srConsented() && !confirm(SR_CONSENT_TEXT)) { e.target.value = 'local'; return; }
    state.voiceEngine = e.target.value === 'browser' ? 'browser' : 'local'; store.set(VOICE_LS.engine, state.voiceEngine);
    if (state.voiceEngine === 'browser') store.set(VOICE_LS.srOk, '1');                  // agreed in the question above
    renderVoiceSettings(); });
  // 7.1.1: the big orb in the middle of Home and the Assistant is a real "tap to talk" button (it looked like one before, but did nothing)
  [['#chatOrb', 'dictate'], ['#homeOrb', 'command']].forEach(([sel, mode]) => {
    const o = $(sel); if (!o) return;
    o.setAttribute('role', 'button'); o.tabIndex = 0; o.classList.add('orb-talk');
    o.addEventListener('click', () => startListening(mode));
    o.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); startListening(mode); } });
  });
  $('#setMic').addEventListener('change', (e) => { store.set(VOICE_LS.mic, e.target.value); voice.micOverride = null; voice.micRaw = false; voice.micDead = null; });   // 8.11.1
  $('#micTest')?.addEventListener('click', testMicrophone);
  $('#setSpeak').addEventListener('change', (e) => { state.speakMode = e.target.value; store.set(VOICE_LS.speak, state.speakMode); });
  $('#setTtsVoice').addEventListener('change', (e) => { saveVoiceProfile({ voiceURI: e.target.value }); renderVoiceProfile(); });
  $('#setBargeIn')?.addEventListener('change', (e) => { store.set(BARGE_LS, e.target.checked ? '1' : '0'); if (!e.target.checked) stopBargeIn(); });   // 8.11
  $('#setSpeechLang')?.addEventListener('change', (e) => { store.set(VOICE_LS.speechLang, e.target.value); voice.lastLang = null; });   // 9.9
  $('#setPttKey')?.addEventListener('change', (e) => store.set(VOICE_LS.ptt, e.target.value));   // 10.3 (P2)
  $('#benchDetails')?.addEventListener('toggle', (e) => { if (e.target.open) import('./bench-ui.js').then((m) => m.render()).catch(() => {}); });   // 10.3 (P4)
  if (PLATFORM === 'web') $('#benchDetails')?.classList.add('hidden');
  $('#vocabDetails')?.addEventListener('toggle', (e) => { if (e.target.open) import('./vocab-ui.js').then((m) => { vocabModule = m; return m.render(); }).catch(() => {}); });   // 10.3 (P1)
  $('#setHandsFree').addEventListener('change', (e) => { state.handsFree = e.target.checked; store.set(VOICE_LS.handsFree, state.handsFree ? '1' : '0'); if (!state.handsFree) voice.conversation = false; });
  $('#voiceTestTts').addEventListener('click', () => speak(previewText(), 'test'));
  navigator.mediaDevices?.addEventListener?.('devicechange', () => renderVoiceSettings());
  document.addEventListener('visibilitychange', () => {                // privacy: no listening in a hidden or minimised window
    if (document.hidden && voice.listening) { voice.conversation = false; stopListening(); toast('Stopped listening because the window was hidden or minimised.', 6000); }
  });
}

/* ---------- 7.1 AI PROVIDERS (cloud, optional) ----------
   Gemini, Groq, OpenRouter and a custom OpenAI-compatible endpoint, configured on this computer (More → AI & System → AI
   providers, Settings, Model Library, and an optional, skippable setup step). A key is tested with the provider before it is
   saved (the backend encrypts it with Windows DPAPI); the page only ever sees a mask. Cloud is used only for a model picked in
   the chat (after a one-time consent per provider) or by the opt-in Auto router. */
const prov = { data: null, busy: '', err: {} };
const PROV_STATE = { connected: ['ok', 'Connected'], error: ['bad', 'Last check failed'], off: ['muted', 'Turned off'], unchecked: ['warn', 'Not checked'],
  not_configured: ['muted', 'Not connected'] };

/** Pure: "@groq:llama-3.3-70b-versatile" → { cloud: true, provider: 'groq', model: 'llama-3.3-70b-versatile' }. */
function cloudModel(id) {
  const s = String(id || '');
  if (!s.startsWith('@') || !s.includes(':')) return { cloud: false, model: s };
  const i = s.indexOf(':');
  return { cloud: true, provider: s.slice(1, i), model: s.slice(i + 1) };
}
const PROV_TITLE = { gemini: 'Google Gemini', groq: 'Groq', openrouter: 'OpenRouter', custom: 'Custom endpoint' };
/** Pure: how a model id is shown (tags, chip, picker). */
function modelDisplay(id) {
  const c = cloudModel(id);
  return c.cloud ? `${PROV_TITLE[c.provider] || c.provider} · ${c.model} · cloud` : String(id || '');
}

/** Pure: one provider card (compact = the setup step). */
function providerCardHtml(p, { compact = false, busy = '', err = '' } = {}) {
  const [dot, label] = PROV_STATE[p.state] || ['muted', p.state];
  const head = `<div class="prov-head"><b>${esc(p.title)}</b><span class="badge">Cloud</span><span class="prov-state ${dot}">${esc(label)}</span></div>`;
  const error = err || (p.state === 'error' && p.last_error) ? `<p class="small err" role="alert">${esc(err || p.last_error)}</p>` : '';
  const isBusy = busy === p.id;
  if (p.id === 'custom' && p.state === 'not_configured') {
    return `<div class="prov-card" data-prov="custom">${head}
      <p class="muted small">Any OpenAI-compatible server: https:// addresses, or one on this computer (for example LM Studio at http://127.0.0.1:1234/v1).</p>
      <label class="field small">Base URL<input class="input" data-prov-in="url" placeholder="https://api.example.com/v1" autocomplete="off" inputmode="url"></label>
      <label class="field small">Name (optional)<input class="input" data-prov-in="name" maxlength="40" placeholder="My server"></label>
      <label class="field small">API key (optional)<input class="input" type="password" data-prov-in="key" autocomplete="off"></label>
      ${error}<div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-prov-act="custom" ${isBusy ? 'disabled' : ''}>${isBusy ? 'Testing…' : 'Test and save'}</button></div></div>`;
  }
  if (p.state === 'not_configured') {
    return `<div class="prov-card" data-prov="${esc(p.id)}">${head}
      <p class="small">${esc(p.cost_note || '')}</p><p class="muted small">${esc(p.privacy_note || '')}</p>
      <label class="field small">API key<input class="input" type="password" data-prov-in="key" placeholder="${esc(p.key_hint || '')}" autocomplete="off" spellcheck="false"></label>
      ${error}<div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-prov-act="connect" ${isBusy ? 'disabled' : ''}>${isBusy ? 'Testing the key…' : 'Test and save'}</button>
      ${p.get_key_url ? `<a class="small link-target" href="${esc(p.get_key_url)}" target="_blank" rel="noopener noreferrer">Get a key</a>` : ''}</div></div>`;
  }
  const opts = (p.models || []).slice(0, 300).map((m) => `<option value="${esc(m.id)}" ${m.id === p.model ? 'selected' : ''}>${esc(m.id)}${m.note ? ` (${esc(m.note)})` : ''}</option>`).join('');
  const when = p.last_check || p.last_ok;
  return `<div class="prov-card" data-prov="${esc(p.id)}">${head}
    <p class="muted small">${p.masked ? `Key ${esc(p.masked)} · ` : ''}${p.base_url ? `${esc(p.base_url)} · ` : ''}${when ? `checked ${esc(agoText(new Date(when * 1000).toISOString()))}` : ''}</p>
    ${compact ? '' : `<label class="field small">Model<select data-prov-in="model">${opts}</select></label>
    ${['gemini', 'openrouter'].includes(p.id) ? `<label class="field check small"><input type="checkbox" data-prov-in="charged" ${p.allow_charged ? 'checked' : ''}><span>Allow models that may be charged</span></label>` : ''}
    <label class="field check small"><input type="checkbox" data-prov-in="enabled" ${p.enabled !== false ? 'checked' : ''}><span>Available in the chat's model picker</span></label>`}
    ${error}<div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-prov-act="test" ${isBusy ? 'disabled' : ''}>${isBusy ? 'Testing…' : 'Test connection'}</button>
    <button type="button" class="btn btn-ghost btn-sm danger" data-prov-act="remove">Remove</button></div></div>`;
}

function routerHtml(d) {
  const r = d.router || {};
  const targets = d.providers.filter((p) => p.state === 'connected' && p.enabled !== false)
    .flatMap((p) => (p.models || []).slice(0, 60).map((m) => ({ id: `@${p.id}:${m.id}`, label: `${p.title} · ${m.id}` })));
  const sel = (key) => `<select data-router="${key}"><option value="">None (stays local)</option>${targets.map((t) => `<option value="${esc(t.id)}" ${r[key] === t.id ? 'selected' : ''}>${esc(t.label)}</option>`).join('')}</select>`;
  return `<div class="prov-card"><div class="prov-head"><b>Auto routing</b><span class="badge">${r.auto ? 'On' : 'Off'}</span></div>
    <p class="muted small">Off by default. When on, new chats without a chosen model send coding questions or long/complex questions to the cloud model you pick here; everything else stays on your local model. Each routed answer says so. If the chosen cloud model can't be used, your local model answers.</p>
    <label class="field small">Coding questions → ${sel('coding')}</label>
    <label class="field small">Complex questions → ${sel('complex')}</label>
    <label class="field check small"><input type="checkbox" data-router="auto" ${r.auto ? 'checked' : ''} ${targets.length ? '' : 'disabled'}><span>Turn Auto routing on</span></label>
    ${targets.length ? '' : '<p class="muted small">Connect a cloud provider first.</p>'}</div>
    <div class="prov-card"><div class="prov-head"><b>Hybrid router</b><span class="badge">Local first</span></div>
    <p class="muted small">Every online request first passes the AI Privacy Firewall: only your current message can go, and only when nothing personal or unclear is in it.</p>
    <label class="field check small"><input type="checkbox" data-router="ask" ${r.ask !== false ? 'checked' : ''}><span>Ask before sending online (recommended): Auto routing and the online fallback show the provider and why, and send only after you agree</span></label>
    <label class="field check small"><input type="checkbox" data-router="failover" ${r.failover !== false ? 'checked' : ''}><span>Switch to another online provider when one doesn't answer (OpenRouter, Groq, Gemini…); if none answers, your model on this computer answers</span></label>
    <label class="field small">Daily limit of online AI requests <input type="number" class="input" min="0" max="10000" step="1" data-router="daily_limit" value="${Number(r.daily_limit ?? 0)}" style="max-width:110px">
      <small class="muted">0 = no limit · today: ${Number(d.usage?.count || 0)}${d.usage?.limit ? ` of ${d.usage.limit}` : ''}</small></label>
    <label class="field check small"><input type="checkbox" data-router="or_search" ${r.or_search ? 'checked' : ''} ${d.providers.some((p) => p.id === 'openrouter' && p.state === 'connected') ? '' : 'disabled'}><span>OpenRouter online search for questions that need current information (OpenRouter charges for search, even with free models)</span></label>
    </div>`;
}

const PROV_RULES = 'Cloud chats send only your current message (and public live sources found for it), after the AI Privacy Firewall finds nothing personal or unclear in it. Earlier messages, memories, documents and files are never sent. If your provider doesn\'t answer, the other connected providers are tried (you can turn this off in Hybrid router), and then your model on this computer; Ollama stays the default.';

async function loadProviders() {
  try { prov.data = await api('/providers', { timeout: 10000 }); } catch (e) { prov.data = null; prov.loadErr = e.message; }
  return prov.data;
}
function renderProviders(target, compact = false) {
  const box = typeof target === 'string' ? $(target) : target; if (!box) return;
  const d = prov.data;
  if (!d) { box.innerHTML = `<p class="small err">${esc(prov.loadErr || 'AI providers are configured on the computer running Abhify.AI.')}</p>`; return; }
  box.innerHTML = `<p class="muted small">${esc(PROV_RULES)}</p>`
    + `<div class="prov-local"><b>Ollama</b> <span class="badge">Local</span> <span class="prov-state ${state.models.ollama === false ? 'bad' : 'ok'}">${state.models.ollama === false ? 'Not reachable' : 'Default'}</span></div>`
    + d.providers.map((p) => providerCardHtml(p, { compact, busy: prov.busy, err: prov.err[p.id] })).join('') + (compact ? '' : routerHtml(d));
}
function rerenderProviders() {
  renderProviders('#providersBody'); renderProviders('#setupProviders', true);
}
/* 7.2.0-dev.1 Data & Sync: loaded on demand (datasync-ui.js); nothing runs until the user opens it and presses a button.
   7.1.0-rc.1 (owner decision): the entry is hidden in this release; the work continues in the 7.2 line. */
const DATASYNC_VISIBLE = false;
let dataSyncModule = null;
async function openDataSync() {
  closePages?.(); openSheet('dataSyncSheet'); $('#dataSyncBody').innerHTML = skeleton(4, 'list');
  try { dataSyncModule ??= await import('./datasync-ui.js'); dataSyncModule.bind(); await dataSyncModule.open(); }
  catch (e) { $('#dataSyncBody').innerHTML = stateHtml('error', "Couldn't open Data & Sync", e.message); }
}
async function openProviders() {
  closePages?.(); openSheet('providersSheet'); $('#providersBody').innerHTML = skeleton(4, 'list');
  await loadProviders(); rerenderProviders();
}
async function providerAction(card, act) {
  const id = card.dataset.prov, val = (k) => card.querySelector(`[data-prov-in="${k}"]`);
  const go = async (fn, okMsg) => {
    prov.busy = id; prov.err[id] = ''; rerenderProviders();
    try { await fn(); if (okMsg) toast(okMsg); } catch (e) { prov.err[id] = e.message; }
    prov.busy = ''; await loadProviders(); rerenderProviders(); loadModels();
  };
  if (act === 'connect') {
    const key = val('key').value.trim();
    if (!key) { prov.err[id] = 'Paste the API key first.'; rerenderProviders(); return; }
    return go(() => api(`/providers/${id}/key`, { method: 'PUT', body: { key }, timeout: 30000 }), `✅ ${PROV_TITLE[id]} connected`);
  }
  if (act === 'custom') {
    const body = { base_url: val('url').value.trim(), name: val('name').value.trim() || null, key: val('key').value.trim() || null };
    return go(() => api('/providers/custom/endpoint', { method: 'PUT', body, timeout: 30000 }), '✅ Custom endpoint connected');
  }
  if (act === 'test') return go(() => api(`/providers/${id}/test`, { method: 'POST', timeout: 30000 }), `✅ ${PROV_TITLE[id]} works`);
  if (act === 'remove') {
    if (!confirm(`Remove ${PROV_TITLE[id]}? Its key is deleted from this computer.`)) return;
    return go(() => api(`/providers/${id}`, { method: 'DELETE' }), `${PROV_TITLE[id]} removed`);
  }
}
async function providerChange(el) {
  if (el.dataset.router) {
    const k = el.dataset.router;
    let body = ['auto', 'ask', 'failover'].includes(k) ? { [k]: el.checked } : k === 'daily_limit' ? { daily_limit: Math.max(0, Math.round(Number(el.value) || 0)) } : { [k]: el.value };
    if (k === 'or_search') {                                               // 9.0: charged; explicit acknowledgement first
      if (el.checked && !confirm('OpenRouter charges for online search, even when the model itself is free (see openrouter.ai pricing). The search is done by OpenRouter with your current message only, after the AI Privacy Firewall check.\n\nTurn on OpenRouter online search?')) { el.checked = false; return; }
      body = el.checked ? { or_search_cost_ok: true, or_search: true } : { or_search: false };
    }
    try { prov.data.router = await api('/providers/router', { method: 'PUT', body }); } catch (e) { toast(e.message, 7000); }
    await loadProviders(); rerenderProviders(); return;
  }
  const card = el.closest('[data-prov]'); if (!card) return;
  const k = el.dataset.provIn, id = card.dataset.prov;
  const body = k === 'model' ? { model: el.value } : k === 'charged' ? { allow_charged: el.checked } : k === 'enabled' ? { enabled: el.checked } : null;
  if (!body) return;
  try { await api(`/providers/${id}`, { method: 'PUT', body }); } catch (e) { toast(e.message, 7000); }
  await loadProviders(); rerenderProviders(); loadModels();
}
function bindProviders() {
  for (const sel of ['#providersBody', '#setupBody']) {
    const box = $(sel); if (!box) continue;
    box.addEventListener('click', (e) => { const b = e.target.closest('[data-prov-act]'); if (b) providerAction(b.closest('[data-prov]'), b.dataset.provAct); });
    box.addEventListener('change', (e) => { if (e.target.matches('select, input[type=checkbox]')) providerChange(e.target); });
  }
  $('#providersClose')?.addEventListener('click', () => closeSheet('providersSheet'));
  $('#dataSyncClose')?.addEventListener('click', () => closeSheet('dataSyncSheet'));
  $$('[data-open-providers]').forEach((b) => b.addEventListener('click', openProviders));
  $('#setupBody')?.addEventListener('click', (e) => {
    if (!e.target.closest('#setupProvidersSkip')) return;
    store.set('abhify_cloud_setup', 'skipped'); $('#setupProvidersStep').classList.add('hidden'); toast('Skipped: Abhify.AI uses your local models. Add a cloud provider any time in Settings → AI providers.', 6000);
  });
}
/** The setup wizard's optional step (skipped steps stay hidden; Settings still has it). */
async function renderSetupProviders() {
  const step = $('#setupProvidersStep'); if (!step) return;
  if (store.get('abhify_cloud_setup') === 'skipped') { step.classList.add('hidden'); return; }
  step.classList.remove('hidden');
  if (!prov.data) await loadProviders();
  renderProviders('#setupProviders', true);
}

/** 7.1: before the first message to a cloud provider, the user says yes once (saved on this computer). */
async function cloudConsent(id) {
  const c = cloudModel(id);
  if (!c.cloud) return true;
  const entry = (state.models.cloud || []).find((x) => x.id === id);
  if (entry?.consent) return true;
  const ok = confirm(`Use ${PROV_TITLE[c.provider] || c.provider} (${c.model}) for this chat?\n\nYour messages in this chat, its recent history and any live sources are sent to ${PROV_TITLE[c.provider] || c.provider}. ${entry?.privacy_note || ''}\nYour memories and documents are not sent.`);
  if (!ok) return false;
  try { await api(`/providers/${c.provider}`, { method: 'PUT', body: { consent: true } }); if (entry) entry.consent = true; } catch { /* asked again next time */ }
  return true;
}

/* ---------- 7.1.0-dev.2 AI PERSONALIZATION: assistant identity, voice & speech, wake word ----------
   Each installation keeps its own settings: on the Windows desktop the backend stores the name and voice profile (so they
   survive updates and port changes); the standalone Web app keeps them in this browser. Nothing is shared or synced. */
const ID_DEFAULT = 'Abhify';
const ID_SUGGESTIONS = ['Abhify', 'Abhi'];                                   // 8.12 (owner): the two names; anything else via Custom
const ID_LS = 'abhify_assistant_name', VP_LS = 'abhify_voice_profile';
/** Names the Windows offline recognizer detected as "Hey/Hello <name>" in the 7.1.0-dev.2 measurement (synthetic speech, 2 voices,
 *  no false activations). Others may still work: "Test my wake phrase" checks your own voice. "Abhify", "Abhi" and "Aira" weren't recognised. */
const ID_WAKE_TESTED = ['Nova', 'Astra', 'Ava', 'Alex', 'Echo', 'Aria', 'Athena', 'Jarvis', 'Neo', 'Friday'];
state.assistantName = (() => { try { return validateAssistantName(store.get(ID_LS) || ID_DEFAULT); } catch { return ID_DEFAULT; } })();

/** Pure, same rules as backend identity.validate: the clean name, or throws Error(message for the user). */
function validateAssistantName(raw) {
  const s = typeof raw === 'string' ? raw : '';
  if (/[\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Cn}]/u.test(s)) throw new Error('The name can\'t contain control or invisible characters.');
  const n = s.replace(/\s+/g, ' ').trim();
  if (!n) throw new Error('Enter a name for your assistant.');
  if ([...n].length > 24) throw new Error('Use at most 24 characters.');
  if (!/^[\p{L}\p{N}](?:[\p{L}\p{N}\p{M} .'\-]*[\p{L}\p{N}\p{M}])?$/u.test(n) || !/\p{L}/u.test(n)) throw new Error('Use letters, and optionally digits, spaces, apostrophes, dots or hyphens.');
  return n;
}

/** Pure, same rules and cases as backend identity.answer (tests/data/identity_cases.json): the app's own reply or null. */
function identityAnswer(message, name) {
  const t = String(message || '').trim();
  if (t.length > 120) return null;
  if (/\b(?:can|could|may|how\s+(?:do|can))\s+i\s+(?:change|rename|choose|pick|set)\s+(?:your\s+name|you)\b|\b(?:change|rename)\s+(?:your\s+name|you)\b/i.test(t))
    return `Yes. I'm ${name} now, and you can rename me any time: **More → Settings → AI personalization → Assistant identity**. The new name is used in chat, in my answers and for the wake phrase on this device.`;
  if (/^\W*(?:(?:hi|hey|hello)[\s,!]+)?(?:what(?:'s|\s+is)\s+your\s+name|your\s+name|who\s+are\s+you|what\s+(?:should|do|can)\s+i\s+call\s+you|tell\s+me\s+your\s+name|do\s+you\s+have\s+a\s+name)(?:\s*,?\s*\p{L}+)?\W*$/iu.test(t))
    return `I'm **${name}**, your AI assistant in Abhify.AI. I run on this device, and you can rename me in **Settings → AI personalization**.`;
  return null;
}

/** Shows the current name everywhere it appears (hero, orbs, previews). */
function applyIdentity() {
  $$('[data-assistant-name]').forEach((el) => { el.textContent = state.assistantName; });
  updateOrb?.();
}
async function loadIdentity() {
  if (PLATFORM === 'desktop' && state.engine !== 'device' && state.apiBase !== null && !state.remote) {
    try { const r = await api('/identity', { timeout: 6000 }); state.assistantName = r.name; store.set(ID_LS, r.name); state.wakeFriendly = r.wake_phrases; }
    catch { /* keep the cached name */ }
  }
  applyIdentity();
}
async function saveIdentity(name) {
  const clean = validateAssistantName(name);
  if (PLATFORM === 'desktop' && state.engine !== 'device' && state.apiBase !== null && !state.remote)
    await api('/preferences', { method: 'PUT', body: { assistant_name: clean } });
  state.assistantName = clean; store.set(ID_LS, clean); applyIdentity();
  return clean;
}

/* ---- voice profile: one logical profile, mapped onto this browser's real voices ---- */
const VOICE_STYLES = {
  female: { label: 'Female', gender: 'female', rate: 1, pitch: 1, note: 'A voice the engine identifies as female.' },
  male: { label: 'Male', gender: 'male', rate: 1, pitch: 1, note: 'A voice the engine identifies as male.' },
  robot: { label: 'AI Robot', gender: 'male', rate: 0.9, pitch: 0.4, note: 'An effect, not a separate voice: very low, even pitch on the selected voice (browsers can\'t add a real synthetic filter).' },
  assistant: { label: 'Assistant', gender: null, rate: 1, pitch: 1, note: 'Calm, standard speed and pitch.' },
  friendly: { label: 'Friendly', gender: null, rate: 1.05, pitch: 1.1, note: 'Slightly faster and brighter.' },
  deep: { label: 'Deep', gender: 'male', rate: 0.95, pitch: 0.7, note: 'Lower pitch on the selected voice.' },
  soft: { label: 'Soft', gender: 'female', rate: 0.9, pitch: 1.05, volume: 0.8, note: 'Slower and quieter.' },
  energetic: { label: 'Energetic', gender: null, rate: 1.2, pitch: 1.15, note: 'Faster and more expressive.' },
  custom: { label: 'Custom', gender: null, note: 'Your own voice, speed and pitch.' },
};
const VP_DEFAULT = { style: 'assistant', voiceURI: '', lang: '', rate: 1, pitch: 1, volume: 1 };
state.voiceProfile = (() => { try { return { ...VP_DEFAULT, ...JSON.parse(store.get(VP_LS) || '{}') }; } catch { return { ...VP_DEFAULT }; } })();

const FEMALE = /\b(female|woman|zira|heera|hazel|susan|aria|jenny|eva|catherine|linda|heather|elsa|sonia|libby|neerja|swara|natasha|clara|emma|michelle|samantha|karen|moira|tessa|fiona|veena|victoria|allison|ava|serena|kalpana|kajal|aditi|raveena|salli|joanna|kimberly|ivy|kendra|amy|nicole|olivia|zoe|siri female)\b/i;
const MALE = /\b(male|man|david|mark|ravi|guy|george|james|richard|sean|ryan|prabhat|hemant|christopher|eric|roger|steffan|daniel|alex|fred|tom|oliver|rishi|aaron|arthur|brian|joey|justin|matthew|russell|geraint|siri male)\b/i;
/** Pure: 'female' | 'male' | null, only from what the voice's own name says (the Web Speech API has no gender field). */
function voiceGender(v) {
  const n = String(v?.name || '');
  if (/\bfemale\b/i.test(n)) return 'female';
  if (/\bmale\b/i.test(n)) return 'male';
  return FEMALE.test(n) ? 'female' : MALE.test(n) ? 'male' : null;
}
/** Pure: the voice for a profile: the chosen one if still installed; else one of the style's gender in the language,
 *  preferring voices on this device (localService); else pickVoice's default. */
function voiceForProfile(voices, profile, pageLang = 'en') {
  const list = Array.from(voices || []);
  if (!list.length) return null;
  const chosen = profile.voiceURI && list.find((v) => v.voiceURI === profile.voiceURI);
  if (chosen) return chosen;
  const want = VOICE_STYLES[profile.style]?.gender;
  const lang = (profile.lang || pageLang || 'en').toLowerCase();
  const inLang = list.filter((v) => String(v.lang || '').toLowerCase().startsWith(lang.split('-')[0]));
  const pool = inLang.length ? inLang : list;
  const byGender = want ? pool.filter((v) => voiceGender(v) === want) : pool;
  const pick = (arr) => arr.find((v) => v.localService && String(v.lang).toLowerCase() === lang) || arr.find((v) => v.localService) || arr[0];
  return pick(byGender.length ? byGender : pool) || pickVoice(list, null, lang);
}
/** Pure: speed/pitch/volume for a profile (style presets; Custom uses the sliders), clamped to safe ranges. */
function profileTuning(profile) {
  const st = VOICE_STYLES[profile.style] || VOICE_STYLES.assistant;
  const custom = profile.style === 'custom';
  const clamp = (x, lo, hi, d) => (Number.isFinite(+x) ? Math.min(hi, Math.max(lo, +x)) : d);
  return { rate: clamp(custom ? profile.rate : (st.rate ?? 1) * (profile.rate || 1), 0.5, 2, 1),
    pitch: clamp(custom ? profile.pitch : st.pitch ?? 1, 0, 2, 1), volume: clamp(custom ? profile.volume : st.volume ?? profile.volume ?? 1, 0, 1, 1) };
}
function applyVoiceProfile() {
  if (!reader.ok) return;
  const v = voiceForProfile(window.speechSynthesis.getVoices(), state.voiceProfile, navigator.language);
  if (v) reader.voice = v;
  const t = profileTuning(state.voiceProfile);
  reader.rate = t.rate; reader.pitch = t.pitch; reader.volume = t.volume;
}
async function saveVoiceProfile(change) {
  state.voiceProfile = { ...state.voiceProfile, ...change };
  store.set(VP_LS, JSON.stringify(state.voiceProfile)); applyVoiceProfile();
  if (PLATFORM === 'desktop' && state.engine !== 'device' && state.apiBase !== null && !state.remote)
    api('/preferences', { method: 'PUT', body: { voice_profile: state.voiceProfile } }).catch(() => {});
}
async function loadVoiceProfile() {
  if (PLATFORM === 'desktop' && state.engine !== 'device' && state.apiBase !== null && !state.remote) {
    try { const p = await api('/preferences', { timeout: 6000 }); if (p.voice_profile && Object.keys(p.voice_profile).length) { state.voiceProfile = { ...VP_DEFAULT, ...p.voice_profile }; store.set(VP_LS, JSON.stringify(state.voiceProfile)); } }
    catch { /* cached profile */ }
  }
  applyVoiceProfile();
}
const previewText = () => `Hello! I am ${state.assistantName}, your Abhify AI assistant. How can I help you today?`;

/* ---- wake word (Windows desktop only: the backend runs the Windows offline recognizer while this page is visible) ---- */
const wake = { poll: 0, status: null, lastId: null, active: false, testing: false };
function wakeHere() { return PLATFORM === 'desktop' && state.engine !== 'device' && state.apiBase !== null && !state.remote && state.online !== undefined; }
async function wakeTick() {
  if (!wakeHere()) return;
  wakeMaybeResume();
  try { wake.status = await api(`/voice/wake?visible=${document.hidden ? 0 : 1}`, { timeout: 5000 }); } catch { return; }
  const d = wake.status.detection;
  if (wake.lastId === null) wake.lastId = d?.id ?? 0;                     // a detection from before this page loaded is not acted on
  else if (d && d.id > wake.lastId && !document.hidden) {
    wake.lastId = d.id; wake.active = true;
    toast(`👂 Heard “${d.phrase}”`, 2500);
    if (!voice.listening) startListening('command');
  }
  renderWakeChip();
  voskManage();                                                             // 8.11: Vosk listens through this window
  if (!$('#settingsSheet').classList.contains('hidden')) renderWakeSettings();
}
/* 10.2 (P2): once a second while the wake word is on (detection speed unchanged), while a wake-started interaction or a
   wake test runs, and while Settings is open (its wake section shows the live state); otherwise every 15 s, which is
   enough for the chip. Turning the wake word on (wakeSave) and opening Settings restart the loop at once. One timer only. */
const WAKE_FAST_MS = 1000, WAKE_IDLE_MS = 15000;
function wakeDelay() {
  const on = Boolean(wake.status?.settings?.enabled) || wake.active || wake.testing || !$('#settingsSheet').classList.contains('hidden');
  return on ? WAKE_FAST_MS : WAKE_IDLE_MS;
}
function wakeLoop() {
  clearTimeout(wake.poll); wake.poll = 0;
  if (!wakeHere()) return;
  const step = async () => {
    if (!document.hidden) { try { await wakeTick(); } catch { /* shown on the next tick */ } }
    if (!wakeHere()) { wake.poll = 0; return; }
    wake.poll = setTimeout(step, wakeDelay());
  };
  wake.poll = -1;                                                           // running: the first tick is in flight
  step();
}
/** After a wake-started interaction ends (not listening, not speaking, no answer pending), the engine listens again. */
function wakeMaybeResume() {
  if (!wake.active || voice.listening || state.busy.chat || reader.state === 'playing') return;
  wake.active = false; api('/voice/wake/resume', { method: 'POST' }).catch(() => {});
}
const WAKE_STATE = { listening: ['on', 'Listening for the wake phrase'], starting: ['warn', 'Starting the recognizer…'], paused: ['warn', 'Paused'],
  off: ['off', 'Off'], page_hidden: ['off', 'Paused while this window is hidden'], paused_after_update: ['warn', 'Paused after the update: turn it on again'],
  unsupported: ['off', 'Not available on this computer'], incompatible: ['warn', 'This phrase can\'t be used'], error: ['bad', 'Error'] };
function renderWakeChip() {
  const chip = $('#wakeChip'); if (!chip) return;
  const s = wake.status, on = s && s.settings.enabled && ['listening', 'starting'].includes(s.state);
  chip.classList.toggle('hidden', !on);
  if (on) $('#wakeChipText').textContent = `Listening for “${s.phrases[0]}”`;
}
function renderWakeSettings() {
  const box = $('#wakeSettings'); if (!box) return;
  const here = wakeHere();
  $('#wakeUnsupported').classList.toggle('hidden', here);
  $('#wakeBody').classList.toggle('hidden', !here);
  if (!here) {
    $('#wakeUnsupported').textContent = PLATFORM === 'web' || state.engine === 'device'
      ? 'Not available in the browser-only app: browsers have no offline wake-word engine, and listening through the browser\'s own recognizer would send your audio online. Use the microphone button (push-to-talk).'
      : 'The wake phrase is set up on the computer running Abhify.AI.';
    return;
  }
  const s = wake.status; if (!s) { $('#wakeState').textContent = 'Checking…'; return; }
  const [dot, label] = WAKE_STATE[s.state] || ['off', s.state];
  $('#wakeState').innerHTML = `<span class="rt-dot" data-state="${dot === 'on' ? 'ready' : dot === 'bad' ? 'error' : 'off'}" aria-hidden="true"></span> ${esc(label)}${s.error ? ` · ${esc(s.error)}` : ''}`;
  $('#wakeEnabled').checked = Boolean(s.settings.enabled);
  $('#wakeEnabled').disabled = !s.availability.supported;
  if (document.activeElement !== $('#wakeSens')) $('#wakeSens').value = s.settings.sensitivity;
  $('#wakeNameOnly').checked = Boolean(s.settings.name_only);
  $('#wakeUseName').checked = s.settings.use_name !== false;
  if (document.activeElement !== $('#wakePhrase')) $('#wakePhrase').value = s.settings.phrase || '';
  $('#wakePhrase').disabled = s.settings.use_name !== false;
  $('#wakePhrases').textContent = s.phrases.map((p) => `“${p}”`).join(' or ');
  $('#wakeWhy').textContent = !s.availability.supported ? s.availability.why : (s.incompatible || '');
  $('#wakeResume').classList.toggle('hidden', s.state !== 'paused_after_update');
  // 8.11: engine choice and the Vosk download
  const vk = s.settings.engine === 'vosk', vs = s.vosk || {};
  if (document.activeElement !== $('#wakeEngine')) $('#wakeEngine').value = s.settings.engine || 'windows';
  $('#wakeVosk').classList.toggle('hidden', !vk);
  $('#wakeEnabled').disabled = !s.availability.supported;
  if (vk) {
    const d = vs.download || {}, busy = d.state === 'downloading';
    $('#wakeVoskState').textContent = vs.installed ? '✓ Vosk is installed on this computer.' : busy
      ? `Downloading… ${d.total ? Math.round(100 * (d.done || 0) / d.total) : 0}% (${d.file || ''})` : `Not downloaded yet (about ${vs.mb || 53} MB).` + (d.state === 'error' ? ` Last attempt: ${d.error}` : '');
    $('#wakeVoskDl').classList.toggle('hidden', Boolean(vs.installed) || busy);
    $('#wakeVoskRm').classList.toggle('hidden', !vs.installed);
    $('#wakeVoskHeard').textContent = vs.installed && Array.isArray(vosk.heard) && vosk.heard[0]?.phrase
      ? 'Listens for: ' + vosk.heard.map((h) => h.heard_as ? `“${h.phrase}”${h.heard_as !== h.phrase.toLowerCase() ? ` (as “${h.heard_as}”)` : ''}` : `“${h.phrase}” (can't be recognised: choose another name)`).join(', ')
      : '';
    if (vs.installed && vosk.heard === null) { vosk.heard = []; voskCheckHeard(); }
  }
}
async function wakeUpdate(body) {
  try { wake.status = await api('/voice/wake', { method: 'PUT', body }); } catch (e) { toast(e.message, 8000); }
  renderWakeSettings(); renderWakeChip(); wakeLoop();
}
async function wakeEnable(on) {
  if (!on) return wakeUpdate({ enabled: false });
  const ok = confirm(`Turn on the wake phrase “${(wake.status?.phrases || ['Hey ' + state.assistantName])[0]}”?\n\n`
    + '• The microphone listens for the phrase only while an Abhify.AI window is open and visible on this computer.\n'
    + (wake.status?.settings?.engine === 'vosk' ? '• Recognition runs offline on this computer (Vosk); no audio is sent anywhere or saved.\n'
      : '• Recognition runs offline on this computer (Windows speech recognizer); no audio is sent anywhere or saved.\n')
    + '• Windows shows its microphone indicator while it listens. You can pause or turn it off at any time.');
  if (!ok) { renderWakeSettings(); return; }
  return wakeUpdate({ enabled: true, confirm: true });
}
async function wakeTest() {
  if (wake.testing) return;
  wake.testing = true; const btn = $('#wakeTest'), out = $('#wakeTestOut');
  btn.disabled = true; out.textContent = `Say “${(wake.status?.phrases || [])[0] || 'Hey ' + state.assistantName}” now (listening for 8 seconds)…`;
  if (wake.status?.settings?.engine === 'vosk') {                      // 8.11: the Vosk test listens through this window
    voskStop();
    const heard = await new Promise((done) => {
      const t = setTimeout(() => { voskStop(); done(null); }, 8000);
      voskStart({ test: true, onWake: (d) => { clearTimeout(t); done(d.phrase); }, onEnd: () => {} }).then((ok) => { if (!ok) { clearTimeout(t); done(null); } });
    });
    out.textContent = heard ? `✓ Vosk recognised “${heard}”.` : '✗ Not recognised in 8 seconds. Speak clearly and close to the microphone, raise the sensitivity, or choose another name or phrase.';
    btn.disabled = false; wake.testing = false; return;
  }
  try {
    const r = await api('/voice/wake/test', { method: 'POST', body: { seconds: 8 }, timeout: 40000 });
    out.textContent = !r.ok ? r.error : r.detected ? `✓ Recognised “${r.best.phrase}” (confidence ${r.best.confidence}, threshold ${r.threshold}).`
      : `✗ Not recognised${r.best ? ` (best “${r.best.phrase}” at ${r.best.confidence}, needs ${r.threshold})` : ''}. ${r.heard.length ? `Heard: ${r.heard.join(' · ')}.` : 'Nothing was heard: check the microphone.'} Try again, raise the sensitivity, or choose another name or phrase.`;
  } catch (e) { out.textContent = e.message; }
  btn.disabled = false; wake.testing = false;
}

/* ---- 8.11 Vosk wake word: this visible window streams its microphone (16 kHz, echo cancellation on) to the local backend,
   where Vosk listens only for the wake phrase. Runs while the wake word is on and listening; stops when the window is hidden,
   while Abhi listens or speaks, after a detection (the backend pauses) and when paused or turned off. Nothing is stored. ---- */
const vosk = { ws: null, stream: null, ctx: null, node: null, starting: false, heard: null, poll: 0 };
function voskWsUrl(test = false) {
  const base = state.apiBase || location.origin;
  return base.replace(/^http/, 'ws') + '/voice/wake/stream' + (test ? '?test=true' : '');
}
async function voskStart({ test = false, onWake, onEnd } = {}) {
  if (vosk.ws || vosk.starting) return false;
  vosk.starting = true;
  let stream;
  try { stream = await openMic(); } catch (e) { vosk.starting = false; toast(micErrorMessage(e), 8000); return false; }
  const ws = new WebSocket(voskWsUrl(test)); ws.binaryType = 'arraybuffer';
  const Ctx = window.AudioContext || window.webkitAudioContext; const ctx = new Ctx(); ctx.resume?.().catch(() => {});
  const src = ctx.createMediaStreamSource(stream), node = ctx.createScriptProcessor(4096, 1, 1), mute = ctx.createGain(); mute.gain.value = 0;
  const ratio = ctx.sampleRate / 16000; let pending = [], ready = false;
  node.onaudioprocess = (e) => {
    if (!ready || ws.readyState !== 1) return;
    const inp = e.inputBuffer.getChannelData(0);
    for (let i = 0; i < inp.length / ratio; i++) { const v = Math.max(-1, Math.min(1, inp[Math.floor(i * ratio)])); pending.push(v < 0 ? v * 0x8000 : v * 0x7fff); }
    while (pending.length >= 1600) { ws.send(Int16Array.from(pending.splice(0, 1600)).buffer); }   // 100 ms per message
  };
  src.connect(node); node.connect(mute); mute.connect(ctx.destination);
  Object.assign(vosk, { ws, stream, ctx, node, starting: false });
  ws.onmessage = (m) => {
    let ev; try { ev = JSON.parse(m.data); } catch { return; }
    if (ev.type === 'ready') { ready = true; vosk.heard = ev.heard_as; }
    else if (ev.type === 'wake') { voskStop(); onWake?.(ev); }
    else if (ev.type === 'error') { voskStop(); toast(ev.message, 8000); }
    else if (ev.type === 'stopped') voskStop();
  };
  ws.onclose = () => { voskStop(); onEnd?.(); };
  ws.onerror = () => voskStop();
  return true;
}
function voskStop() {
  const { ws, stream, ctx, node } = vosk;
  Object.assign(vosk, { ws: null, stream: null, ctx: null, node: null });
  try { node && (node.onaudioprocess = null); } catch { /* gone */ }
  stream?.getTracks().forEach((t) => t.stop());
  try { ctx?.close(); } catch { /* closed */ }
  try { if (ws && ws.readyState <= 1) ws.close(); } catch { /* closed */ }
}
/** Called after every wake status poll: streams exactly while the backend says the Vosk wake word is listening. */
function voskManage() {
  const s = wake.status;
  const want = s?.settings?.engine === 'vosk' && s.settings.enabled && ['listening', 'starting'].includes(s.state) && !document.hidden
    && !voice.listening && !voice.starting && reader.state !== 'playing' && !state.busy.chat && !wake.testing;
  if (want && !vosk.ws) voskStart({ onWake: (d) => {
    wake.lastId = d.id; wake.active = true;
    toast(`👂 Heard “${d.phrase}”`, 2500);
    if (!voice.listening) startListening('command');
  } });
  else if (!want && vosk.ws) voskStop();
}
async function voskDownload() {
  if (!confirm('Download the Vosk wake word engine?\n\n• Vosk 0.3.45 engine from pypi.org (14 MB) and the small English model from alphacephei.com (41 MB).\n'
    + '• Each file\'s SHA-256 is checked before it is unpacked; only the engine\'s DLLs and the model are kept.\n• Recognition then runs offline on this computer. You can remove it at any time.')) return;
  try { await api('/voice/wake/vosk/download', { method: 'POST', body: { confirm: true } }); } catch (e) { toast(e.message, 8000); return; }
  clearInterval(vosk.poll);
  vosk.poll = setInterval(async () => {
    let st; try { st = await api('/voice/wake/vosk'); } catch { return; }
    if (wake.status) wake.status.vosk = st;
    renderWakeSettings();
    if (st.download.state !== 'downloading') {
      clearInterval(vosk.poll);
      if (st.download.state === 'error') toast(st.download.error, 9000); else { toast('✅ Vosk is installed. Turn on the wake word to use it.'); wakeTick(); }
    }
  }, 1000);
}
async function voskCheckHeard() {
  try { const r = await api('/voice/wake/vosk/check', { timeout: 40000 }); vosk.heard = r.phrases; } catch { vosk.heard = null; }
  renderWakeSettings();
}

/* ---------- 8.12 Appearance: theme, accent colour, layout density, text size, motion (this device; instant) ---------- */
const AP = { accent: 'abhify_accent', density: 'abhify_density', text: 'abhify_textsize', motion: 'abhify_motion', contrast: 'abhify_contrast' };   // 10.0 dev.5: + high contrast
function applyAppearance() {
  const r = document.documentElement;
  const set = (k, v, def) => { if (v && v !== def) r.dataset[k] = v; else delete r.dataset[k]; };
  set('accent', store.get(AP.accent), 'blue'); set('density', store.get(AP.density), 'comfortable');
  set('textsize', store.get(AP.text), 'm'); set('motion', store.get(AP.motion) === 'reduce' ? 'reduce' : '', '');
  set('contrast', store.get(AP.contrast) === 'high' ? 'high' : '', '');
}
applyAppearance();
function renderAppearance() {
  const mark = (id, v) => $$(`#${id} [data-v]`).forEach((b) => { const on = b.dataset.v === v; b.classList.toggle('on', on); b.setAttribute('aria-checked', String(on)); });
  mark('apTheme', themeNow()); mark('apAccent', store.get(AP.accent) || 'blue');
  mark('apDensity', store.get(AP.density) || 'comfortable'); mark('apText', store.get(AP.text) || 'm');
  if ($('#apMotion')) $('#apMotion').checked = store.get(AP.motion) === 'reduce';
  if ($('#apContrast')) $('#apContrast').checked = store.get(AP.contrast) === 'high';
}
function bindAppearance() {
  const box = $('#appearanceBox'); if (!box) return;
  box.addEventListener('click', (e) => {
    const b = e.target.closest('[data-v]'); if (!b) return;
    const grp = b.parentElement.id, v = b.dataset.v;
    if (grp === 'apTheme') applyTheme(v);                                  // the same as the header button
    else if (grp === 'apAccent') store.set(AP.accent, v === 'blue' ? '' : v);
    else if (grp === 'apDensity') store.set(AP.density, v === 'comfortable' ? '' : v);
    else if (grp === 'apText') store.set(AP.text, v === 'm' ? '' : v);
    applyAppearance(); renderAppearance(); toast('✓ Appearance updated', 1600);
  });
  $('#apMotion')?.addEventListener('change', (e) => { store.set(AP.motion, e.target.checked ? 'reduce' : ''); applyAppearance(); });
  $('#apContrast')?.addEventListener('change', (e) => { store.set(AP.contrast, e.target.checked ? 'high' : ''); applyAppearance(); });   // 10.0 dev.5
  $('#apHome')?.addEventListener('click', () => { $('#settingsSheet').classList.add('hidden'); openHomeLayout(); });
  if (PLATFORM === 'web') {                                                   // 10.0 dev.5 (D11): a backup file of this browser
    $('#webBackupBox')?.classList.remove('hidden');
    $('#webBackupExport')?.addEventListener('click', async () => {
      const pass = prompt('Choose a passphrase for this backup (at least 10 characters). Without it the file cannot be opened, so keep it safe.'); if (!pass) return;
      try { const m = await import('./web-backup.js'); await m.exportBackup(pass); toast('Backup checked and saved (encrypted)'); } catch (e) { toast(e.message, 7000); }
    });
    $('#webBackupFile')?.addEventListener('change', async (e) => {
      const f = e.target.files[0]; e.target.value = ''; if (!f) return;
      const pass = prompt('The passphrase of this backup:'); if (!pass) return;
      try {
        // 10.1: open and check the file first, show what it holds, then ask (nothing changes before you confirm)
        const m = await import('./web-backup.js'); const { backup, info } = await m.previewBackup(f, pass);
        const when = info.created ? new Date(info.created).toLocaleString() : 'an unknown time';
        if (!confirm(`Restore this backup from ${when}?\n\n${info.settings} saved items, ${info.messages} chat messages and ${info.memories} memories.`
          + `${info.skipped ? `\n${info.skipped} items are left as they are (the connection to a computer and your privacy choices are never restored).` : ''}`
          + '\n\nNew items are added and identical ones skipped. Anything different keeps what is in this browser now (to use the backup\'s version, restore it as a Personal Recovery Kit). A backup of what is in this browser now is saved first.')) return;
        const r = await m.importBackup(f, pass, backup);
        const kept = Object.values(r.kept || {}).reduce((a, b) => a + b, 0);
        toast(`Restored ${r.settings} saved items and ${r.rows} chats and memories${kept ? `; ${kept} different items kept this browser's version` : ''}. Reloading…`, 5000); m.reloadSoon();
      } catch (err) { toast(err.message, 8000); }
    });
  }
}

/* ---------- 8.12 Settings in categories: one category at a time (or search across all), same settings as before ---------- */
const SET_CATS = [
  // 10.0 dev.5 (approved plan 2.4): one Personalization page: how it looks, how Abhi answers and who Abhi is
  ['personal', 'Personalization', '✨', ['Appearance', 'Answer style', 'AI personalization']],
  ['ai', 'AI & models', '🧠', ['AI & models', 'Adaptive AI', 'AI providers']],
  ['voice', 'Voice', '🎙️', ['Voice & audio']],
  ['live', 'Live info', '🌐', ['Live information']],
  ['data', 'Privacy & data', '🔒', ['AI Privacy Firewall', 'System & your data', 'Privacy & Security: Personal Recovery Kit']],   // 10.4.0-dev.3
  ['app', 'App & connection', '⚙️', ['General', 'Application']],
];
function buildSettingsCats() {
  const sheet = $('#settingsSheet .sheet'); if (!sheet || sheet.dataset.cats) return;
  sheet.dataset.cats = '1';
  const heads = [...sheet.children].filter((el) => el.matches('h3.set-h') || el.matches('div#adaptiveBox'));
  const catOf = (title) => (SET_CATS.find((c) => c[3].includes(title.trim())) || SET_CATS[SET_CATS.length - 1])[0];
  for (const h of heads) {
    const title = (h.matches('h3') ? h : h.querySelector('h3.set-h'))?.textContent || '';
    const sec = document.createElement('section'); sec.className = 'set-sec'; sec.dataset.cat = catOf(title);
    h.before(sec);
    let n = h;
    while (n && n !== sec) { const next = n.nextElementSibling; sec.appendChild(n); n = next; if (!n || n.matches('h3.set-h') || n.matches('div#adaptiveBox') || n.matches('.row.end') || n.id === 'installHint') break; }
  }
  const nav = document.createElement('div'); nav.className = 'set-cats'; nav.setAttribute('role', 'tablist'); nav.setAttribute('aria-label', 'Settings categories');
  nav.innerHTML = `<input type="search" class="set-search" id="setSearch" placeholder="Search settings" aria-label="Search settings">`
    + SET_CATS.map(([id, label, ico]) => `<button type="button" role="tab" data-cat="${id}"><span aria-hidden="true">${ico}</span>${esc(label)}</button>`).join('');
  sheet.querySelector('h2').after(nav);
  nav.addEventListener('click', (e) => { const b = e.target.closest('[data-cat]'); if (b) { $('#setSearch').value = ''; showSettingsCat(b.dataset.cat); } });
  $('#setSearch').addEventListener('input', (e) => {
    const q = e.target.value.trim().toLowerCase();
    if (!q) { showSettingsCat(store.get('abhify_set_cat') || 'personal'); return; }
    $$('#settingsSheet .set-sec').forEach((s) => s.classList.toggle('hidden', !s.textContent.toLowerCase().includes(q)));
    $$('#settingsSheet .set-cats [data-cat]').forEach((b) => b.setAttribute('aria-selected', 'false'));
  });
}
function showSettingsCat(cat) {
  if (!SET_CATS.some((c) => c[0] === cat)) cat = 'personal';
  $$('#settingsSheet .set-sec').forEach((s) => s.classList.toggle('hidden', s.dataset.cat !== cat));
  $$('#settingsSheet .set-cats [data-cat]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.cat === cat)));
  store.set('abhify_set_cat', cat);
  $('#settingsSheet .sheet')?.scrollTo?.({ top: 0 });
  $(`#settingsSheet .set-cats [data-cat="${cat}"]`)?.scrollIntoView?.({ inline: 'center', block: 'nearest' });
}
function showSettingsFor(el) { const sec = el?.closest?.('.set-sec'); if (sec) showSettingsCat(sec.dataset.cat); }

/* ---------- 8.12 Voices: star the voices you like; only starred voices are listed ---------- */
const FAV_LS = 'abhify_voice_favs';
const voiceFavs = () => store.json(FAV_LS, []) || [];
function renderVoiceFavs(showAll = false) {
  const box = $('#voiceFavs'); if (!box || !reader.ok) return;
  const favs = voiceFavs(), all = window.speechSynthesis.getVoices();
  const cur = voiceForProfile(all, state.voiceProfile, navigator.language);
  const list = all.filter((v) => showAll || !favs.length || favs.includes(v.voiceURI))
    .sort((a, b) => (favs.includes(b.voiceURI) - favs.includes(a.voiceURI)) || String(a.lang).localeCompare(String(b.lang)) || a.name.localeCompare(b.name));
  box.innerHTML = (favs.length ? '' : '<p class="muted small">Tap ☆ to keep the voices you like; then only those are listed here.</p>')
    + list.map((v) => { const fav = favs.includes(v.voiceURI), on = cur && cur.voiceURI === v.voiceURI;
      return `<div class="vfav${on ? ' on' : ''}" data-uri="${esc(v.voiceURI)}">
        <button type="button" class="vstar" data-act="star" aria-pressed="${fav}" aria-label="${fav ? 'Remove from' : 'Add to'} your voices">${fav ? '★' : '☆'}</button>
        <button type="button" class="vpick" data-act="use" aria-pressed="${on}"><b>${esc(v.name.replace(/^Microsoft\s+/, '').replace(/\s+-\s+.*$/, ''))}</b>
          <small>${esc(v.lang || '')}${v.localService ? ' · on this device' : ' · <span class="vonline">online</span>'}</small></button>
        <button type="button" class="mini-btn" data-act="play" aria-label="Preview ${esc(v.name)}">▶</button></div>`; }).join('')
    + (favs.length && !showAll ? '<button type="button" class="btn btn-ghost btn-sm" data-act="all">Show all voices</button>' : favs.length ? '<button type="button" class="btn btn-ghost btn-sm" data-act="mine">Only my voices</button>' : '');
  box.dataset.all = showAll ? '1' : '';
}
function bindVoiceFavs() {
  $('#voiceFavs')?.addEventListener('click', (e) => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    const act = b.dataset.act, row = b.closest('[data-uri]'), uri = row?.dataset.uri;
    const v = uri && window.speechSynthesis.getVoices().find((x) => x.voiceURI === uri);
    if (act === 'all' || act === 'mine') { renderVoiceFavs(act === 'all'); return; }
    if (!v) return;
    if (act === 'star') { const f = voiceFavs(); store.setJson(FAV_LS, f.includes(uri) ? f.filter((x) => x !== uri) : [...f, uri]); }
    else if (act === 'use' || act === 'play') {
      if (!v.localService && !store.get('abhify_online_voice_ok')) {
        if (!confirm(`“${v.name}” is an online voice: the text it reads (Abhi's answers) is sent to its provider (Microsoft or Google) to be spoken. Use it?`)) return;
        store.set('abhify_online_voice_ok', '1');
      }
      if (act === 'use') { saveVoiceProfile({ style: 'assistant', voiceURI: uri, lang: v.lang || '' }); toast(`✓ Voice: ${v.name}`, 2000); }
      else { const u = new SpeechSynthesisUtterance(previewText()); u.voice = v; u.lang = v.lang; window.speechSynthesis.cancel(); window.speechSynthesis.speak(u); }
    }
    renderVoiceFavs($('#voiceFavs').dataset.all === '1');
  });
}

/* ---------- 8.12 the desktop sidebar: the long Workspace list in small groups (labels only; same buttons, same order) ---------- */
const SIDE_GROUPS = [['overview', 'Plan'], ['skills', 'Learn & grow'], ['actions', 'Assistant'], ['projects', 'Library']];
function groupSidebar() {
  const g = $('.side-group'); if (!g || g.dataset.grouped) return;
  g.dataset.grouped = '1';
  for (const [first, label] of SIDE_GROUPS) {
    const btn = g.querySelector(`[data-go="${first}"]`);
    if (btn) btn.insertAdjacentHTML('beforebegin', `<span class="side-sub" aria-hidden="true">${esc(label)}</span>`);
  }
}

/* ---- the Settings section ---- */
function renderIdentitySettings() {
  const box = $('#persIdentity'); if (!box) return;
  const draft = $('#idName').value || state.assistantName;
  $('#idSuggest').innerHTML = ID_SUGGESTIONS.map((n) => `<button type="button" class="chip${n === draft ? ' active' : ''}" data-id-name="${esc(n)}"${ID_WAKE_TESTED.includes(n) ? ' title="Recognised in our wake-phrase test"' : ''}>${esc(n)}${ID_WAKE_TESTED.includes(n) ? ' <span aria-hidden="true">👂</span>' : ''}</button>`).join('');
  $('#idSuggest').insertAdjacentHTML('beforeend', `<button type="button" class="chip${ID_SUGGESTIONS.includes(draft) ? '' : ' active'}" data-id-custom>Custom…</button>`);   // 8.12
  $('#idPreviewName').textContent = draft;
  $('#idWakeHint').textContent = `Wake phrase with this name: “Hey ${draft}”. ` + (ID_WAKE_TESTED.includes(draft) ? '👂 Recognised in our wake-phrase test.'
    : ['Abhify', 'Abhi'].includes(draft) ? 'Use the Vosk engine in Wake word below: it hears this name by a sound-alike spelling (the Windows recognizer doesn\'t).'
      : 'Not verified for the wake phrase: use “Test my wake phrase” below (Windows desktop).');
}
function openIdentitySettings() {
  $('#idName').value = state.assistantName; $('#idErr').textContent = ''; renderIdentitySettings();
}
function renderVoiceProfile() {
  const box = $('#persVoice'); if (!box) return;
  renderVoiceFavs($('#voiceFavs')?.dataset.all === '1');                  // 8.12
  const p = state.voiceProfile, voices = reader.ok ? window.speechSynthesis.getVoices() : [];
  $('#voiceCats').innerHTML = Object.entries(VOICE_STYLES).map(([k, s]) => {
    const avail = !s.gender || voices.some((v) => voiceGender(v) === s.gender);
    return `<button type="button" class="vcat${p.style === k ? ' active' : ''}" data-vstyle="${k}" ${avail ? '' : 'disabled title="No such voice is installed in this browser"'}><b>${esc(s.label)}</b><small>${avail ? '' : 'not installed'}</small></button>`;
  }).join('');
  $('#voiceStyleNote').textContent = (VOICE_STYLES[p.style] || {}).note || '';
  const langs = [...new Set(voices.map((v) => v.lang).filter(Boolean))].sort();
  $('#setTtsLang').innerHTML = '<option value="">Page language</option>' + langs.map((l) => `<option value="${esc(l)}" ${l === p.lang ? 'selected' : ''}>${esc(l)}</option>`).join('');
  const cur = voiceForProfile(voices, p, navigator.language);
  const want = VOICE_STYLES[p.style]?.gender;
  const shown = voices.filter((v) => (!p.lang || v.lang === p.lang) && (!want || voiceGender(v) === want || v === cur));
  $('#setTtsVoice').innerHTML = shown.map((v) => `<option value="${esc(v.voiceURI)}" ${cur && v.voiceURI === cur.voiceURI ? 'selected' : ''}>${esc(v.name)} (${esc(v.lang)})${voiceGender(v) ? ` · ${voiceGender(v)}` : ''}${v.localService ? '' : ' · online voice: the text is sent to its service'}</option>`).join('')
    || '<option value="">No voice for this choice</option>';
  const t = profileTuning(p), custom = p.style === 'custom';
  $('#setTtsRate').value = custom ? p.rate : p.rate || 1; $('#ttsRateVal').textContent = `${(+t.rate).toFixed(2)}×`;
  $('#setTtsPitch').value = custom ? p.pitch : t.pitch; $('#ttsPitchVal').textContent = (+t.pitch).toFixed(2);
  $('#setTtsPitch').disabled = !custom; $('#setTtsVolume').disabled = !custom;
  $('#setTtsVolume').value = custom ? p.volume : t.volume; $('#ttsVolVal').textContent = `${Math.round(t.volume * 100)}%`;
  $('#voiceUnavailable').classList.toggle('hidden', reader.ok && voices.length > 0);
}
function bindPersonalization() {
  $('#idSuggest')?.addEventListener('click', (e) => {
    if (e.target.closest('[data-id-custom]')) { const f = $('#idName'); if (ID_SUGGESTIONS.includes(f.value)) f.value = ''; f.focus(); renderIdentitySettings(); return; }   // 8.12
    const b = e.target.closest('[data-id-name]'); if (!b) return; $('#idName').value = b.dataset.idName; $('#idErr').textContent = ''; renderIdentitySettings(); });
  $('#idName')?.addEventListener('input', () => { $('#idErr').textContent = ''; try { validateAssistantName($('#idName').value); } catch (e) { $('#idErr').textContent = e.message; } renderIdentitySettings(); });
  $('#idSave')?.addEventListener('click', async () => {
    const before = state.assistantName;
    try {
      const n = await saveIdentity($('#idName').value);
      toast(`✓ Your assistant is now ${n}`);
      if (n !== before && wake.status?.settings?.enabled && wake.status.settings.use_name === false)
        toast('Your wake phrase is a custom phrase; switch it to the new name in Wake word if you like.', 7000);
      wakeTick(); renderIdentitySettings();
    } catch (e) { $('#idErr').textContent = e.message; }
  });
  $('#idCancel')?.addEventListener('click', openIdentitySettings);
  $('#idReset')?.addEventListener('click', () => { $('#idName').value = ID_DEFAULT; $('#idErr').textContent = ''; renderIdentitySettings(); });
  $('#idPreviewSpeak')?.addEventListener('click', () => speak(`Hello! I am ${$('#idName').value.trim() || state.assistantName}, your Abhify AI assistant.`, 'test'));
  $('#voiceCats')?.addEventListener('click', (e) => { const b = e.target.closest('[data-vstyle]'); if (!b || b.disabled) return;
    saveVoiceProfile({ style: b.dataset.vstyle, voiceURI: b.dataset.vstyle === 'custom' ? state.voiceProfile.voiceURI : '' }); renderVoiceProfile(); });
  $('#setTtsLang')?.addEventListener('change', (e) => { saveVoiceProfile({ lang: e.target.value, voiceURI: '' }); renderVoiceProfile(); });
  $('#setTtsRate')?.addEventListener('input', (e) => { saveVoiceProfile({ rate: +e.target.value }); renderVoiceProfile(); });
  $('#setTtsPitch')?.addEventListener('input', (e) => { saveVoiceProfile({ pitch: +e.target.value }); renderVoiceProfile(); });
  $('#setTtsVolume')?.addEventListener('input', (e) => { saveVoiceProfile({ volume: +e.target.value }); renderVoiceProfile(); });
  $('#voicePreviewStop')?.addEventListener('click', () => reader.stop());
  $('#voiceReset')?.addEventListener('click', () => { saveVoiceProfile({ ...VP_DEFAULT }); renderVoiceProfile(); });
  $('#wakeEnabled')?.addEventListener('change', (e) => wakeEnable(e.target.checked));
  $('#wakeSens')?.addEventListener('change', (e) => wakeUpdate({ sensitivity: e.target.value }));
  $('#wakeNameOnly')?.addEventListener('change', (e) => wakeUpdate({ name_only: e.target.checked }));
  $('#wakeUseName')?.addEventListener('change', (e) => wakeUpdate({ use_name: e.target.checked }));
  $('#wakePhrase')?.addEventListener('change', (e) => wakeUpdate({ phrase: e.target.value.trim() }));
  $('#wakeTest')?.addEventListener('click', wakeTest);
  $('#wakeEngine')?.addEventListener('change', (e) => { voskStop(); vosk.heard = null; wakeUpdate(e.target.value === 'vosk' ? { engine: 'vosk', enabled: false } : { engine: 'windows' }); });   // 8.11
  $('#wakeVoskDl')?.addEventListener('click', voskDownload);
  $('#wakeVoskRm')?.addEventListener('click', async () => { if (!confirm('Remove the Vosk engine and model from this computer? The wake word switches back to the Windows recognizer (off).')) return;
    voskStop(); try { const r = await api('/voice/wake/vosk', { method: 'DELETE' }); if (r.note) toast(r.note, 7000); } catch (e) { toast(e.message); } vosk.heard = null; wakeTick(); });
  $('#wakeResume')?.addEventListener('click', () => wakeEnable(true));
  $('#wakeChipPause')?.addEventListener('click', () => api('/voice/wake/pause', { method: 'POST' }).then((s) => { wake.status = s; renderWakeChip(); }).catch((e) => toast(e.message)));
  $$('[data-open-pers]').forEach((b) => b.addEventListener('click', openPersonalization));
  if (reader.ok) window.speechSynthesis.addEventListener?.('voiceschanged', () => { applyVoiceProfile(); renderVoiceProfile(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) wakeTick(); });
}
function openPersonalization() {
  if ($('#settingsSheet').classList.contains('hidden')) openSettings();
  showSettingsFor($('#aiPersonalization'));                                    // 8.12: its category
  setTimeout(() => $('#aiPersonalization')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
}
function renderPersonalization() { openIdentitySettings(); renderVoiceProfile(); renderWakeSettings(); }

/* ---------- 9. PROGRESS, SETTINGS, PWA INSTALL ---------- */
function updateProgressPill() {
  const p = state.progress;
  $('#progressPill').textContent = `${p.mcq_correct}/${p.mcq_total} · 🔥${p.streak_days || 0}`;
}

async function recordProgress(ev) {
  // Optimistic local update so the UI responds instantly, even offline.
  if (ev.kind === 'mcq') { state.progress.mcq_total++; if (ev.correct) state.progress.mcq_correct++; }
  if (ev.kind === 'interview_view') state.progress.interview_viewed++;
  store.setJson(LS.progress, state.progress); updateProgressPill();

  const payload = { user_id: state.userId, ...ev };
  if (!state.online) { const q = store.json(LS.queue, []); q.push(payload); store.setJson(LS.queue, q.slice(-200)); return; }
  try { applyServerProgress(await api('/progress', { method: 'POST', body: payload })); }
  catch { const q = store.json(LS.queue, []); q.push(payload); store.setJson(LS.queue, q); }
}

async function flushQueue() {                                     // sync offline answers
  const q = store.json(LS.queue, []);
  if (!q.length) return;
  store.setJson(LS.queue, []);
  for (const ev of q) { try { await api('/progress', { method: 'POST', body: ev }); } catch { /* drop */ } }
}

async function refreshProgress() {
  try { applyServerProgress(await api(`/progress/${state.userId}`)); } catch { /* keep local */ }
}
function applyServerProgress(p) {
  if (!p || typeof p.mcq_total !== 'number') return;
  state.progress = { ...state.progress, ...p };
  store.setJson(LS.progress, state.progress); updateProgressPill();
}

/* 10.4.0-dev.3 (owner-approved): the Personal Recovery Kit, loaded when Settings opens (recovery-kit-ui.js). */
let recoveryKitModule = null;
async function loadRecoveryKit() {
  try { recoveryKitModule ??= await import('./recovery-kit-ui.js'); recoveryKitModule.bind(); await recoveryKitModule.refreshCard(); }
  catch (e) { const l = $('#rkLast'); if (l) l.textContent = `The Recovery Kit couldn't load: ${e.message}`; }
}
function openSettings() {
  if (wake.poll) setTimeout(wakeLoop, 0);                                   // 10.2 (P2): the wake section shows the live state
  buildSettingsCats(); showSettingsCat(store.get('abhify_set_cat') || 'personal'); renderAppearance();   // 8.12
  renderPrivacyFirewall().catch(() => {});                              // 9.0
  loadRecoveryKit();                                                    // 10.4.0-dev.3: the Personal Recovery Kit card
  $('#setName').value = state.userName;
  $('#setApi').value = store.get(LS.api) || '';
  $('#setToken').value = store.get(LS.token) || '';
  $('#setEngine').value = state.engine; renderDeviceSettings();
  renderDefaultModelSetting(); if (!state.models.loaded) loadModels().then(renderDefaultModelSetting);
  if (state.online) api('/preferences').then((p) => {                       // 5.2 answer style (desktop backend)
    $('#setDetail').value = p.answer_detail || 'auto'; $('#setDepth').value = p.answer_depth || 'auto';
    $('#setStyle').value = p.answer_style || 'auto'; $('#setLanguage').value = p.answer_language || '';
    if ($('#setPersona')) $('#setPersona').value = p.persona || 'assistant';                                   // 8.9 Friend mode
    if ($('#prefAdaptiveModel')) { $('#prefAdaptiveModel').checked = Boolean(p.adaptive_model); $('#prefAdaptiveCtx').checked = Boolean(p.adaptive_context); }   // 8.8
    if ($('#prefOnlineFallback')) $('#prefOnlineFallback').checked = Boolean(p.online_fallback);                // 8.9
  }).catch(() => {});
  $('#testResult').textContent = '';
  loadLiveSettings();
  setTimeout(renderVoiceSettings, 0);                                       // 7.1 Settings → Voice
  setTimeout(renderNaturalVoice, 0);                                        // 8.9 natural voice (Piper)
  setTimeout(renderPersonalization, 0);                                     // 7.1.0-dev.2 AI personalization
  if (PLATFORM === 'web') { $('#setEngine').value = 'device'; $('#setEngine').disabled = true; }
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent) && !navigator.standalone;
  const android = /android/i.test(navigator.userAgent);
  $('#installHint').textContent = ios ? '📱 To install on iPhone/iPad: open this page in Safari, tap Share, then "Add to Home Screen".'
    : android ? '📱 To install on Android: in Chrome tap ⋮ then "Install app" (needs HTTPS, see the mobile guide).' : '';
  $('#settingsSheet').classList.remove('hidden');
}
function closeSettings() { $('#settingsSheet').classList.add('hidden'); }
/** Settings → Live information (this computer only): saved as soon as a control changes; the connector list comes from
 *  GET /realtime/status (states and reasons, never keys). */
function renderLiveSettings(st) {
  const s = st.settings || {};
  $('#rtEnabled').checked = s.enabled !== false; $('#rtProvider').value = s.web_provider || 'ddgs';
  $('#rtConsent').value = s.search_consent || 'auto'; $('#rtDdgs').value = s.ddgs_backend || 'auto';   // 9.3 B.1
  $('#rtDdgsWrap').classList.toggle('hidden', s.web_provider !== 'ddgs');
  $('#rtWeather').checked = Boolean(s.weather); $('#rtFx').checked = Boolean(s.fx);
  if (document.activeElement !== $('#rtPlace')) $('#rtPlace').value = s.place || '';
  const prov = (st.providers || []).find((p) => p.id === s.web_provider);
  $('#rtProviderInfo').textContent = prov && prov.requires_key && !prov.key_set ? `needs key: set ${prov.requires_key} in the environment of the Abhify.AI app, then restart it`
    : s.web_provider === 'ddgs' ? (s.ddgs_backend === 'duckduckgo' ? 'No key needed. Search words go to DuckDuckGo only.' : 'No key needed. Search words go to several services through the ddgs library (see below).') : s.web_provider === 'none' ? 'General web search is off. News still uses Google News.'
    : `Key found in the environment (${prov?.requires_key || ''}).`;
  // 9.3 Phase B: web search time limit and number of results
  $('#rtTimeout').value = String(s.web_timeout || 0); $('#rtResults').value = String(s.web_results || 5);
  $('#rtStatus').innerHTML = (st.connectors || []).map((c) => `<li data-state="${esc(c.state)}"><span class="rt-dot" aria-hidden="true"></span>`
    + `<span class="rt-name">${esc(c.label)}${c.external ? '' : ' <small class="muted">· local</small>'}</span><span class="rt-state">${esc(LIVE_STATE_LABEL[c.state] || c.state)}</span>`
    + (c.why && c.state !== 'ready' ? `<small class="rt-why">${esc(c.why)}</small>` : '') + '</li>').join('');
}
async function loadLiveSettings() {
  const box = $('#liveSettings'); if (!box) return;
  const here = state.online && !state.remote && state.engine !== 'device';
  box.classList.toggle('hidden', !here); $('#liveSettingsOff').classList.toggle('hidden', here);
  if (!here) return;
  try { renderLiveSettings(await api('/realtime/status', { timeout: 8000 })); } catch (e) { $('#rtStatus').innerHTML = `<li data-state="error">${esc(e.message)}</li>`; }
}
async function saveLiveSetting(change) {
  try { renderLiveSettings(await api('/realtime/settings', { method: 'PUT', body: change, timeout: 8000 })); }
  catch (e) { toast(`Live information: ${e.message}`); loadLiveSettings(); }
}
function bindLiveSettings() {
  if (!$('#liveSettings')) return;
  $('#rtEnabled').addEventListener('change', (e) => saveLiveSetting({ enabled: e.target.checked }));
  $('#rtProvider').addEventListener('change', (e) => saveLiveSetting({ web_provider: e.target.value }));
  $('#rtConsent').addEventListener('change', (e) => saveLiveSetting({ search_consent: e.target.value }));   // 9.3 B.1
  $('#rtDdgs').addEventListener('change', (e) => saveLiveSetting({ ddgs_backend: e.target.value }));
  $('#rtWeather').addEventListener('change', (e) => saveLiveSetting({ weather: e.target.checked }));
  $('#rtFx').addEventListener('change', (e) => saveLiveSetting({ fx: e.target.checked }));
  $('#rtPlace').addEventListener('change', (e) => saveLiveSetting({ place: e.target.value.trim().slice(0, 80) }));
  // 9.3 Phase B: web search time limit and number of results
  $('#rtTimeout').addEventListener('change', (e) => saveLiveSetting({ web_timeout: Number(e.target.value) }));
  $('#rtResults').addEventListener('change', (e) => saveLiveSetting({ web_results: Number(e.target.value) }));
}
async function saveSettings() {
  state.userName = $('#setName').value.trim();
  store.set(LS.name, state.userName);
  if (state.apiBase !== null && state.userName) api('/preferences', { method: 'PUT', body: { user_name: state.userName } }).catch(() => {});
  store.set(LS.api, $('#setApi').value.trim());
  store.set(LS.token, $('#setToken').value.trim());
  setNameUI(); if (current === 'home') renderHome();
  await saveDefaultModel();
  closeSettings();
  state.engine = $('#setEngine').value === 'device' ? 'device' : 'pc'; store.set(LS.engine, state.engine);
  if (state.engine === 'device') { await checkConnection(); toast('📲 The AI now runs on this device'); return; }
  state.apiBase = null;
  toast((await checkConnection()) ? '✅ Connected to backend' : '📴 Backend not reachable, using offline mode');
}
async function testApi() {
  const url = $('#setApi').value.trim().replace(/\/+$/, '') || (location.protocol.startsWith('http') ? location.origin : 'http://localhost:8000');
  $('#testResult').textContent = 'Testing…';
  try {
    const t = $('#setToken').value.trim();
    const h = await (await fetch(url + '/health', { cache: 'no-store', headers: t ? { Authorization: `Bearer ${t}` } : {} })).json();
    $('#testResult').textContent = h.remote && h.authorized === false
      ? (h.companion_enabled === false ? '🔒 Reachable, but companion access is off on that computer' : '🔗 Reachable, but not paired: the token is missing or wrong')
      : h.ollama ? `✅ OK · ${h.llm_model}${h.llm_ready ? '' : ' (model not pulled)'}${h.remote ? ' · AI runs on that computer' : ''}` : '⚠️ Backend up, Ollama not reachable';
  } catch { $('#testResult').textContent = '❌ Not reachable (check URL / CORS)'; }
}

let deferredInstall = null;
window.addEventListener('beforeinstallprompt', (e) => {           // Chrome / Edge / Android
  e.preventDefault(); deferredInstall = e; $('#installBtn').classList.remove('hidden');
});
window.addEventListener('appinstalled', () => { $('#installBtn').classList.add('hidden'); toast('🎉 Installed!'); });
async function installApp() {
  if (!deferredInstall) return;
  deferredInstall.prompt(); await deferredInstall.userChoice; deferredInstall = null;
  $('#installBtn').classList.add('hidden');
}

/* ---------- 10. NAVIGATION + BOOT ---------- */
let current = 'home';
const loaded = { news: false, interview: false, mcq: false, chat: false };

/* 6.1: the address keeps the open page (?tab=…), so a refresh or a shared link reopens it; /home, /assistant, /study and /more
   (served as the app by the backend) and #chat-style hashes open their page too. Pairing/invite hashes are left alone. */
const TAB_NAMES = ['home', 'chat', 'study', 'news', 'more', 'interview', 'mcq'];
const PATH_TABS = { home: 'home', assistant: 'chat', study: 'study', more: 'more' };
function tabFromUrl(loc = location) {
  const q = new URLSearchParams(loc.search).get('tab');
  if (TAB_NAMES.includes(q)) return q;
  const p = PATH_TABS[loc.pathname.replace(/^\/+|\/+$/g, '')];
  if (p) return p;
  const h = (loc.hash || '').slice(1);
  return TAB_NAMES.includes(h) ? h : null;
}
function syncTabUrl(name) {
  try {
    const u = new URL(location.href);
    if (u.searchParams.get('tab') === name || !/^https?:/.test(u.protocol)) return;
    if (name === 'home') u.searchParams.delete('tab'); else u.searchParams.set('tab', name);
    if (TAB_NAMES.includes(u.hash.slice(1))) u.hash = '';
    if (PATH_TABS[u.pathname.replace(/^\/+|\/+$/g, '')]) u.pathname = u.pathname.replace(/[^/]*$/, '');
    history.replaceState(history.state, '', u.pathname + u.search + u.hash);
  } catch { /* file:// or a locked-down browser: the page still works */ }
}

const TAB_SCROLL = {};                                          // 10.2 (P1/P3): Home and Study keep their place
/** 10.4 (P6): after a keyboard switch the new page's heading takes focus (a screen reader reads where you are, and Tab
 *  continues from the top of the page). A mouse or touch switch leaves focus alone; Assistant focuses its message box. */
function focusPageHeading(name) {
  const h = document.querySelector(`#tab-${name} h1, #tab-${name} h2`); if (!h) return;
  if (!h.hasAttribute('tabindex')) h.setAttribute('tabindex', '-1');
  h.focus({ preventScroll: true });
}
function switchTab(name, opts = {}) {
  const tSwitch = performance.now();                              // 10.2 (P5): until the page is drawn (two frames later)
  requestAnimationFrame(() => requestAnimationFrame(() => perfMark('switch', performance.now() - tSwitch, { tab: name })));
  if (name !== 'news' && reader.owner === 'news') reader.stop();   // leaving News ends its read-aloud (documented behaviour)
  if (current === 'home' || current === 'study') TAB_SCROLL[current] = $('#content').scrollTop;
  current = name;
  syncTabUrl(name);
  const primary = (name === 'interview' || name === 'mcq') ? 'study' : name;   // next build: QB and MCQs live under Study
  $$('.tab').forEach((b) => { const on = b.dataset.tab === primary; b.classList.toggle('active', on); b.setAttribute('aria-selected', on); });
  $$('.panel').forEach((p) => p.classList.toggle('active', p.id === `tab-${name}`));
  document.body.classList.toggle('on-chat', name === 'chat');
  closePages();                                                   // a tab click leaves a full-page section
  $('#content').scrollTop = name === 'home' || name === 'study' ? (TAB_SCROLL[name] || 0) : 0;
  if (name === 'home') refreshHome(false);
  if (name === 'interview' && !loaded.interview) {
    loaded.interview = true; renderQuestions();
    if (!state.questions.length && state.online) generateQuestions();
  }
  if (name === 'mcq' && !loaded.mcq) { loaded.mcq = true; startQuiz(); }
  if (name === 'more') renderMore();
  if (name === 'study') window.studyShow?.();                       // 7.2: Today / Courses / Interview plan / STAR stories / Discover (study-ui.js)
  if (name === 'chat') {
    if (!loaded.chat) { loaded.chat = true; loadChatHistory(); }
    setTimeout(() => $('#chatText').focus({ preventScroll: true }), 50);
  } else if (opts.keyboard) requestAnimationFrame(() => focusPageHeading(name));
}

/* 10.2: entry animations play once per item (styles.css .entered): a tab switch no longer replays the chat bubbles,
   news cards or Home's cards, which used to slide in again on every visit. New items still animate when they arrive. */
const ENTRY_ANIMS = new Set(['msgIn', 'wnIn']);
document.addEventListener('animationend', (e) => {
  if (ENTRY_ANIMS.has(e.animationName) && e.target.matches?.('.msg, .ncard, .model-rec, .whats-new')) e.target.classList.add('entered');
});

function bindEvents() {
  $$('.tab').forEach((b) => b.addEventListener('click', (e) => switchTab(b.dataset.tab, { keyboard: e.detail === 0 })));   // 10.4: detail 0 = Enter/Space
  bindStudyMore();
  bindShell(); bindHome(); watchPages();
  $('#newsRefresh').addEventListener('click', () => (news.query ? newsSearch(news.query) : newsOpen(news.cat, true)));
  bindNews(); bindPullToRefresh();
  $('#genQuestions').addEventListener('click', generateQuestions);
  renderCategoryChips('#categoryChips', state.category, (c) => { state.category = c; renderQuestions(); });
  renderCategoryChips('#mcqChips', state.mcqCategory, (c) => { state.mcqCategory = c; startQuiz(); });
  $('#mcqMode').addEventListener('change', mcqModeChanged);
  $('#mcqStart').addEventListener('click', () => startQuiz('new'));
  $('#mcqRefresh').addEventListener('click', () => startQuiz('refresh'));
  $('#mcqReview').addEventListener('change', renderMCQ);
  $('#qRefresh').addEventListener('click', refreshQuestions);

  // Event delegation for dynamically rendered cards
  document.addEventListener('click', (e) => {
    const el = e.target.closest('[data-action]'); if (!el) return;
    const a = el.dataset.action;
    if (a === 'expand') {
      const s = el.previousElementSibling; s.classList.toggle('expanded');
      el.textContent = s.classList.contains('expanded') ? 'Show less' : 'Read more';
    } else if (a === 'answer') {
      const box = $(`#ans-${el.dataset.i}`), show = !box.classList.contains('show');
      box.classList.toggle('show', show); el.textContent = show ? 'Hide answer' : 'Show answer';
      const q = visibleQuestions()[+el.dataset.i];
      if (show && q && !q._viewed) { q._viewed = true; recordProgress({ kind: 'interview_view', category: q.category, item: q.question }); }
    } else if (a === 'pick') answerMCQ(+el.dataset.i);
    else if (a === 'submit') submitMCQ();
    else if (a === 'next') { if (state.quiz.index >= state.quiz.items.length - 1) { state.quiz.index++; startQuiz('more'); } else { state.quiz.index++; renderMCQ(); } }
    else if (a === 'more-quiz') startQuiz('more');
    else if (a === 'prev') { state.quiz.index = Math.max(0, state.quiz.index - 1); state.quiz.selected = null; renderMCQ(); }
    else if (a === 'new-quiz') startQuiz();
  });

  // Chat
  const ta = $('#chatText');
  $('#chatForm').addEventListener('submit', (e) => {
    e.preventDefault(); const v = ta.value, spoken = voice.pendingSpeak; ta.value = ''; ta.style.height = ''; clearVoiceReview();
    sendChat(v, { speakAnswer: spoken });                          // 7.1: a checked voice transcript's answer is read aloud
  });
  ta.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#chatForm').requestSubmit(); } });
  ta.addEventListener('input', () => { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 140) + 'px'; });
  $('#kbFile').addEventListener('change', (e) => { uploadKnowledge(e.target.files[0]); e.target.value = ''; });
  bindModelPicker();
  bindModelLib();
  const fs = $('#focusSel');                                     // 6.1: the chosen mode stays chosen (this browser only)
  if (fs) {
    fs.value = store.get('abhify_chat_mode') || 'auto'; if (!fs.value) fs.value = 'auto';
    const sync = () => { const o = fs.selectedOptions[0]; fs.title = o?.title || 'Chat mode'; fs.dataset.mode = fs.value; };
    sync();
    fs.addEventListener('change', () => { store.set('abhify_chat_mode', fs.value); sync(); toast(`${fs.selectedOptions[0].textContent.trim()}: ${fs.title}`); });
  }

  // Voice
  bindVoice();                                                     // 7.1 voice pipeline (section 8)
  bindPersonalization();                                           // 7.1.0-dev.2 identity, voice & speech, wake word
  bindAppearance(); bindVoiceFavs(); groupSidebar();                       // 8.12
  setTimeout(() => $('#launch')?.remove(), 6000);                          // 8.12 opening: always gone, even without CSS animations (8.13: it waits up to 4.5 s)
  setTimeout(() => startupReady('timeout'), 4000);                          // 8.13: never waits for a slow backend
  setTimeout(() => { try { initMemorySaver(); } catch { /* never blocks the app */ } }, 1500);   // 8.13: model ready while open, freed when closed
  if (PLATFORM === 'web') startupReady('web');                               // the Web app has nothing to load: the opening ends at its minimum
  bindProviders();                                                 // 7.1 AI providers

  // Settings / install
  $('#settingsBtn').addEventListener('click', openSettings);
  $('#closeSettings').addEventListener('click', closeSettings);
  $('#saveSettings').addEventListener('click', saveSettings);
  bindLiveSettings();
  $('#testApi').addEventListener('click', testApi);
  $('#settingsSheet').addEventListener('click', (e) => { if (e.target.id === 'settingsSheet') closeSettings(); });
  $('#resetProgress').addEventListener('click', () => {
    if (!confirm('Reset your local score and saved quiz progress on this device?')) return;
    state.progress = { mcq_total: 0, mcq_correct: 0, interview_viewed: 0, streak_days: 0 };
    store.setJson(LS.progress, state.progress); updateProgressPill(); toast('Local progress reset');
  });
  $('#installBtn').addEventListener('click', installApp);
  $('#setEngine').addEventListener('change', renderDeviceSettings);
  $('#deviceRemove').addEventListener('click', removeDeviceModel);
  $('#deviceClear').addEventListener('click', clearDeviceChats);
  bindV2Events();

  // Connectivity changes
  window.addEventListener('hashchange', () => { if (readPairingLink()) checkConnection(); else readInviteLink(); });
  $('#offlineBanner').addEventListener('click', (e) => {
    if (e.target.closest('[data-join]')) joinAsGuest();
    if (e.target.closest('[data-device-setup]')) setupDevice();
  });
  window.addEventListener('storage', (e) => { if (e.key === LS.token || e.key === LS.api) checkConnection(); });   // paired in another window
  window.addEventListener('online', checkConnection);
  window.addEventListener('offline', () => setOnline(false));
  document.addEventListener('visibilitychange', () => { if (!document.hidden) checkConnection(); });
}

function tickClock() { $('#clock').textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }

async function boot() {
  $('#chatImage')?.classList.toggle('hidden', PLATFORM === 'web');                 // 7.9: local image model (Windows app only)
  $('#chatImage')?.addEventListener('click', () => openVision());
  $('#chatAttach')?.classList.toggle('hidden', PLATFORM === 'web');                // 8.11: files in Chat need the backend (Windows app)
  bindChatFiles();
  $('.side-btn[data-go="vision"]')?.classList.toggle('hidden', PLATFORM === 'web');
  $('.launch-item[data-go="vision"]')?.classList.toggle('hidden', PLATFORM === 'web');   // 8.2: the launcher lists every page
  $('#voiceFirstEnd')?.addEventListener('click', () => endVoiceFirst(false));     // 8.0
  setNameUI();
  updateProgressPill();
  bindEvents();
  homeReserve();                                                      // 10.4 (P3): before Home is first drawn
  // 10.4 (P3): Home's local-only sections (shortcuts, Today with Abhi, Your review) start drawing now, while the
  // connection check runs, instead of after it; refreshHome draws them again with the same content.
  if ($('#tab-home')?.classList.contains('active')) { renderHub(); renderHome80(); }
  tickClock(); setInterval(tickClock, 15000);

  // Service worker (needs http/https; skipped when opened as a local file)
  if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {
    // 7.1.0: after an update the new service worker takes over; reload once so the new app code runs at once
    // (before, the first visit after updating still ran the old code from the cache)
    const hadController = Boolean(navigator.serviceWorker.controller);
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (!hadController) return;
      try { if (sessionStorage.getItem('abhify_sw_reloaded') === CACHE_HINT) return; sessionStorage.setItem('abhify_sw_reloaded', CACHE_HINT); } catch { /* storage blocked */ }
      location.reload();
    });
    navigator.serviceWorker.register('sw.js').catch((e) => console.warn('SW registration failed', e));
  }

  readPairingLink();
  consentMod().then((m) => m.ensureInitialized(PRE_EXISTING_DATA)).catch(() => { /* storage blocked: everything stays denied */ });
  state.ready = checkConnection();
  readInviteLink();
  await state.ready;
  setInterval(checkConnection, 30000);
  loadIdentity(); loadVoiceProfile(); wakeLoop();                  // 7.1.0-dev.2 personalization (this installation only)
  newsOpen('foryou').then(() => current === 'home' && renderHome());   // News Center (falls back to the classic AI-summarized view)
  loadPreferences();
  startOsReminders();                                              // 8.0: habit reminders while the app is open
  // Mode A vs Mode B: is the AI running on THIS device or on a paired computer? (/health says so;
  // /companion is the fallback for an older backend)
  if (state.health && typeof state.health.remote !== 'boolean') {
    try { state.remote = !(await api('/companion')).this_device_is_host; } catch { /* keep the guess */ }
    setOnline(state.online, state.health);
  }
  if (!state.remote && state.health && state.health.setup_completed === false) openSetup();   // first run on this computer
  else { setTimeout(maybeShowTour, 1200); updateCheckpoint(); }                              // 8.2: tour once; 8.2.1: backup note after an update

  // Deep links from manifest shortcuts, e.g. ./?tab=mcq; 6.1: also /assistant, /study, #news … and a refresh keeps the page
  const tab = tabFromUrl();
  if (tab && tab !== current) switchTab(tab);
}

/* ---------- 11. ABHIFY.AI v2: CHAT HISTORY, SETUP, MEMORY, SYSTEM ---------- */
const TOOL_TAGS = {
  web_search: '<span class="tag">🌐 Web search</span>',
  knowledge_base_search: '<span class="tag kb">📚 Your documents</span>',
  search_memory: '<span class="tag kb">🧠 Your memory</span>',
  save_memory: '<span class="tag kb">🧠 Memory saved</span>',
};

/** Format an assistant answer with tool badges, sources and (6.1) the personal context it could use (used live and for history). */
function botHtml(answer, tools = [], sources = [], model = null, stats = null, focus = null, context = null, live = null, question = '') {
  const liveUrls = new Set(((live && live.sources) || []).map((e) => e.url).filter(Boolean));
  sources = (sources || []).filter((s) => !liveUrls.has(s));
  const speed = stats && stats.tokens_per_second ? ` · ${stats.tokens_per_second} tok/s` : '';
  const tags = (model ? `<span class="tag model" title="Model that wrote this answer${stats ? ` (${stats.output_tokens} tokens in ${stats.total_seconds} s, measured by Ollama)` : ''}">${esc(modelDisplay(model))}${speed}</span>` : '')
    + tools.map((t) => TOOL_TAGS[t] || '').join('') + (focus ? `<span class="tag" title="How this answer was formatted">${esc(focus)}</span>` : '');
  const src = (sources || []).length ? `<div class="sources"><span class="src-label">Sources</span>${sources.map((s, i) => {
    if (!/^https?:/.test(s)) return `<span class="src-chip" title="From your documents">📄 ${esc(s)}</span>`;
    try { return `<a class="src-chip" href="${esc(s)}" target="_blank" rel="noopener" title="${esc(s)}">🌐 ${esc(new URL(s).hostname)}</a>`; } catch { return `<span class="src-chip">${esc(s)}</span>`; }
  }).join('')}</div>` : '';
  return md(answer) + integrityHtml(live) + liveBoxHtml(live, question) + (tags ? `<div class="meta-tags">${tags}</div>` : '') + src + contextHtml(context);
}
/** 7.0.1: what the citation check changed in this answer (backend citations.py): counts only, always escaped. */
function integrityHtml(live) {
  const g = live && live.integrity; if (!g) return '';
  const n = (x) => (Array.isArray(x) ? x.length : 0);
  const bits = [];
  if (n(g.remapped)) bits.push(`${n(g.remapped)} citation${n(g.remapped) > 1 ? 's' : ''} moved to the source that has the fact`);
  if (n(g.unsupported)) bits.push(`${n(g.unsupported)} statement${n(g.unsupported) > 1 ? 's' : ''} not supported by the sources`);
  if (n(g.invalid)) bits.push(`${n(g.invalid)} citation${n(g.invalid) > 1 ? 's' : ''} to a missing source removed`);
  if (n(g.urls_removed)) bits.push(`${n(g.urls_removed)} link${n(g.urls_removed) > 1 ? 's' : ''} not from the sources removed`);
  if (n(g.unverified_urls)) bits.push(`${n(g.unverified_urls)} source link${n(g.unverified_urls) > 1 ? 's' : ''} from the model's memory marked unverified`);
  if (!bits.length) return g.checked ? `<p class="integrity ok">Citations checked against the sources</p>` : '';
  return `<p class="integrity" role="note">Citations checked: ${esc(bits.join(' · '))}</p>`;
}

/* ---------- 7b2. LIVE INFORMATION (real-time engine) ----------
   The backend retrieves current information before the model answers (realtime.py) and reports it as `live`
   {needed, state, sources, notes, problems}. Here: the indicator while retrieving, then the source chips ([W#] retrieved now,
   [L#] your own records or this computer) with publisher, published age and retrieved time, an inline details panel and
   Refresh. Every value is escaped; only http(s) links are ever made clickable. */
const liveStore = [];
const LIVE_STATE_LABEL = { ready: 'Ready', off: 'Off', needs_key: 'Needs key', offline: 'Offline', error: 'Error' };
function liveSearchingText(needed = []) {
  const n = new Set(needed), only = (...c) => needed.length && needed.every((x) => c.includes(x));
  if (only('news')) return 'Retrieving news…';
  if (only('weather', 'fx')) return 'Checking a live source…';
  if (only('projects', 'tasks')) return 'Reading your records…';
  if (only('system')) return "Reading this computer's status…";
  return n.size ? 'Searching current information…' : '';
}
function liveOldest(live) {
  const t = (live.sources || []).filter((e) => e.freshness === 'cached').map((e) => e.retrieved_at).filter(Boolean);
  return t.length ? Math.min(...t) : null;
}
function liveStatusText(live) {
  if (!live || !live.state || live.state === 'none') return '';
  const why = (live.problems || [])[0] || 'no source answered';
  const took = live.took_ms ? ` · ${(live.took_ms / 1000).toFixed(1)} s` : '';   // 9.3 B: how long the lookup took
  if (live.state === 'verified') return `Sources verified${took}`;
  if (live.state === 'cached') return `Using cached information (retrieved ${timeAgo(liveOldest(live) || live.retrieved_at || Date.now())})`;
  if (live.state === 'partial') return `Some sources verified${took} · ${why}`;
  return `Live information unavailable — ${why}`;
}
/** The line shown while the answer is still coming: "Searching…" first, then the outcome. */
function liveIndicatorHtml(ev) {
  if (ev.phase === 'searching') {
    const t = liveSearchingText(ev.needed || []);
    return t ? `<div class="live-ind" role="status" data-state="searching"><span class="live-dot" aria-hidden="true"></span>${esc(t)}</div>` : '';
  }
  const t = liveStatusText(ev);
  return t ? `<div class="live-ind" role="status" data-state="${esc(ev.state)}"><span class="live-dot" aria-hidden="true"></span>${esc(t)}</div>` : '';
}
function liveSafeUrl(u) { return typeof u === 'string' && /^https?:\/\/[^\s"'<>]+$/i.test(u) && !/^https?:\/\/[^/]*@/i.test(u) ? u : null; }
function liveWhen(ms) { return ms ? new Date(ms).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : ''; }
/** "published 2 h ago" / "date not given" / "rate for 2026-11-17" / "reading 1 min ago" / "your records". */
function livePublished(e) {
  if (e.kind === 'fx') return e.published_date ? `rate for ${e.published_date}` : 'date not given';
  if (e.kind === 'weather' || e.kind === 'system') return e.published_at ? `reading ${timeAgo(e.published_at)}` : 'reading taken now';
  if (e.kind === 'project' || e.kind === 'task') return e.published_at ? `recorded ${timeAgo(e.published_at)}` : 'your records';
  return e.published_at ? `published ${timeAgo(e.published_at)}` : 'date not given';
}
function liveBoxHtml(live, question = '') {
  if (!live || !live.state || live.state === 'none') return '';
  const key = liveStore.push(live) - 1, srcs = live.sources || [];
  const chips = srcs.map((e, i) => {
    const url = liveSafeUrl(e.url);
    return `<span class="lchip" data-fresh="${esc(e.freshness)}"><button type="button" class="lchip-main" data-live="${key}:${i}" aria-expanded="false" title="${esc(e.title)}">`
      + `<b class="lid">${esc(e.id)}</b><span class="lpub">${esc(e.publisher)}</span><span class="lage">${esc(livePublished(e))}</span></button>`
      + (url ? `<a class="lchip-open" href="${esc(url)}" target="_blank" rel="noopener noreferrer" aria-label="Open ${esc(e.id)} (${esc(e.publisher)}) in a new tab" title="Open the source">↗</a>` : '')
      + '</span>';
  }).join('');
  const retrieved = live.retrieved_at && (live.state === 'verified' || live.state === 'partial') ? ` · retrieved ${liveWhen(live.retrieved_at)}` : '';
  const notes = (live.notes || []).filter((n) => !(live.problems || []).includes(n) || live.state === 'partial');
  return `<div class="live-box" data-state="${esc(live.state)}"><div class="live-head"><span class="live-ind" data-state="${esc(live.state)}"><span class="live-dot" aria-hidden="true"></span>${esc(liveStatusText(live))}${esc(retrieved)}</span>`
    + (question ? `<button type="button" class="tool-btn live-refresh" data-live-q="${esc(question)}" aria-label="Fetch the live information again and answer again">↻ Refresh</button>` : '') + '</div>'
    + (chips ? `<div class="live-chips" role="group" aria-label="Sources">${chips}</div><div class="live-detail" hidden></div>` : '')
    + (notes.length ? `<div class="live-notes">${notes.map(esc).join(' · ')}</div>` : '') + '</div>';
}
/** The inline details panel for one source: snippet, published and retrieved times, freshness; the link opens a new tab. */
function liveDetailHtml(e) {
  const url = liveSafeUrl(e.url);
  const fresh = { live: 'a reading taken now', recent: 'recent', historical: 'may be out of date', cached: 'from a cached copy', unavailable: 'unavailable' }[e.freshness] || e.freshness;
  return `<div class="ld-title"><b class="lid">${esc(e.id)}</b> ${url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a>` : esc(e.title)}</div>`
    + `<div class="ld-meta">${esc(e.publisher)} · ${esc(e.published_at ? `published ${liveWhen(e.published_at)}` : e.published_date ? `reference rate for ${e.published_date}` : 'date not given')} · retrieved ${esc(liveWhen(e.retrieved_at))} · ${esc(fresh)}</div>`
    + (e.snippet ? `<p class="ld-snippet">${esc(e.snippet)}</p>` : '<p class="ld-snippet muted">Headline only: no description was given.</p>')
    + (url ? `<div class="ld-url">${esc(url)}</div>` : '');
}
function toggleLiveDetail(btn) {
  const [k, i] = String(btn.dataset.live).split(':').map(Number), e = (liveStore[k]?.sources || [])[i];
  const panel = btn.closest('.live-box')?.querySelector('.live-detail');
  if (!e || !panel) return;
  const open = btn.getAttribute('aria-expanded') === 'true';
  btn.closest('.live-box').querySelectorAll('.lchip-main').forEach((b) => b.setAttribute('aria-expanded', 'false'));
  if (open) { panel.hidden = true; panel.innerHTML = ''; return; }
  panel.innerHTML = liveDetailHtml(e); panel.hidden = false; btn.setAttribute('aria-expanded', 'true');
}
/** 6.1 context indicator: what this answer could use from this computer (counts from the backend, never content). */
function contextHtml(c) {
  if (!c) return '';
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const extra = (c.consent === 'unavailable'
    ? '<div class="ctx-line ctx-warn" role="status">⚠️ Your privacy settings couldn\'t be read, so none of your personal data was used. <button type="button" class="btn btn-sm btn-ghost" data-open-privacy="1">Open Privacy Center</button></div>' : '')
    + ((c.undecided || []).includes('assistant.memories.local')
      ? '<div class="ctx-line ctx-ask" role="status">🧠 Should the Assistant use your saved memories in answers? Nothing is used until you choose. <button type="button" class="btn btn-sm btn-primary" data-open-privacy="1">Choose</button></div>' : '')
    + ((c.web_queries || []).length                                // 7.3.1: every web query the model sent is shown
      ? `<div class="ctx-line" title="Sent to DuckDuckGo by the AI for this answer">🔎 Searched the web for: ${c.web_queries.map((q) => `“${esc(q)}”`).join(', ')}</div>` : '')
    + (c.memory_note                                               // 9.6 dev.3: not saved / "update memory?" (an offer only)
      ? `<div class="ctx-line ctx-ask" role="status">🧠 ${esc(c.memory_note)} <button type="button" class="btn btn-sm btn-ghost" data-open-memory="1">Open Memory</button></div>` : '');
  if (Array.isArray(c.used)) {                                    // 7.3 M1 (BR-015): the exact items, not just counts
    const parts = [...c.used, c.history ? `↺ ${plural(c.history, 'earlier message', 'earlier messages')}` : ''].filter(Boolean);
    return `<div class="ctx-line" title="Personal context given to the model for this answer (never sent online)">${parts.length ? `Used: ${parts.map(esc).join(' · ')}` : 'Used: none of your data'}</div>` + extra;
  }
  const parts = [c.project ? `🗂 project “${c.project}”` : '', c.memories ? `🧠 ${plural(c.memories, 'saved memory', 'saved memories')}` : '',
    c.documents ? `📚 ${plural(c.documents, 'document excerpt', 'document excerpts')}` : '', c.history ? `↺ ${plural(c.history, 'earlier message', 'earlier messages')}` : ''].filter(Boolean);
  return `<div class="ctx-line" title="Context given to the model for this answer (from this computer only)">${parts.length ? `Context: ${parts.map(esc).join(' · ')}` : 'Context: none of your data'}</div>`;
}
/** 6.1 message tools: Copy, and Regenerate on the newest answer. */
const ICON_COPY = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12V1zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11v14z"/></svg>';
const ICON_REGEN = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M17.65 6.35A7.958 7.958 0 0 0 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08A5.99 5.99 0 0 1 12 18c-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z"/></svg>';
const ICON_SPEAK = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 7.97v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"/></svg>';
/** 7.1: read this answer aloud? Settings → Voice → Read answers aloud: 'voice' (answers to spoken questions, the default), 'always', 'off'. */
function shouldSpeak(spoken, appReply = false) { return !appReply && (state.speakMode === 'always' || (Boolean(spoken) && state.speakMode !== 'off')); }
function msgTools(answer, { text = '', regen = false } = {}) {
  const i = answerStore.push(answer) - 1;
  return `<div class="msg-tools" data-ans="${i}"><button type="button" class="tool-btn" data-copy="msg" aria-label="Copy this answer">${ICON_COPY}<span>Copy</span></button>`
    + (reader.ok ? `<button type="button" class="tool-btn" data-listen="msg" aria-label="Read this answer aloud">${ICON_SPEAK}<span>Listen</span></button>` : '')
    + (regen && text && state.engine !== 'device' ? `<button type="button" class="tool-btn msg-regen" data-regen-q="${esc(text)}" aria-label="Regenerate this answer">${ICON_REGEN}<span>Regenerate</span></button>` : '')
    + '</div>';
}
/** 6.1 follow-up suggestions, built from the answer itself (its headings and bold terms), no extra model call. */
function followUps(answer, focus) {
  answer = String(answer || '');
  if (answer.length < 160) return '';
  const terms = [];
  const add = (t) => { t = t.replace(/[*`_#:]+/g, '').trim(); if (t.length >= 3 && t.length <= 48 && !terms.some((x) => x.toLowerCase() === t.toLowerCase())) terms.push(t); };
  for (const m of answer.matchAll(/^\s*#{1,4}\s+(.+)$/gm)) add(m[1]);
  for (const m of answer.matchAll(/\*\*([^*\n]{3,48})\*\*/g)) add(m[1]);
  const qs = terms.slice(0, 2).map((t) => `Tell me more about ${t}`);
  qs.push(/coding|technical/i.test(focus || '') || answer.includes('```') ? 'How can I test this?' : 'Can you give a concrete example?');
  return `<div class="followups" role="group" aria-label="Suggested follow-ups">${qs.map((q) => `<button type="button" class="fu-chip" data-fu="${esc(q)}">${esc(q)}</button>`).join('')}</div>`;
}

/* ---------- 7d. SHELL (dev.8): theme, sidebar ----------
   Theme: system (default), light or dark, saved in this browser; index.html applies it before the first paint.
   Sidebar buttons open the existing sheets (Knowledge folder, Memory & history, System & data, Settings). */
const THEMES = ['system', 'light', 'dark'];
function themeNow() { try { return localStorage.getItem('abhify_theme') || 'system'; } catch { return 'system'; } }
function applyTheme(t) {
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
  try { if (t === 'system') localStorage.removeItem('abhify_theme'); else localStorage.setItem('abhify_theme', t); } catch { /* storage blocked */ }
  const label = `Theme: ${t}`;
  $('#themeBtn').setAttribute('aria-label', label); $('#themeBtn').title = label;
  const dark = t === 'dark' || (t === 'system' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark === false ? '#F5F6FA' : '#07080D');
}
/* 6.1 dialogs: Esc closes the topmost open sheet or popover (Settings, Customize Home, News sources, history, …); when a
   sheet opens, focus moves into it, and when it closes focus returns to the control that opened it. */
function topSheet() {
  const open = [...$$('.sheet-backdrop')].filter((x) => !x.classList.contains('hidden') && x.id !== 'setupSheet');
  return open.sort((a, b) => (+getComputedStyle(b).zIndex || 0) - (+getComputedStyle(a).zIndex || 0))[0] || null;
}
function bindDialogs() {
  const openers = new Map();
  const mo = new MutationObserver((list) => {
    for (const m of list) {
      const el = m.target, open = !el.classList.contains('hidden');
      if (open && !openers.has(el)) {
        openers.set(el, document.activeElement);
        requestAnimationFrame(() => {
          const box = el.querySelector('.sheet, .palette') || el;
          if (box.contains(document.activeElement)) return;
          const f = box.querySelector('input:not([type=hidden]):not([disabled]), select, textarea, button:not([disabled]), [href], [tabindex]:not([tabindex="-1"])');
          (f && !f.closest('[aria-live]') ? f : box).focus({ preventScroll: true });   // live regions re-render: focus the dialog itself
        });
      } else if (!open && openers.has(el)) {
        const back = openers.get(el); openers.delete(el);
        if (el.contains(document.activeElement) || document.activeElement === document.body) back?.focus?.({ preventScroll: true });
      }
    }
  });
  $$('.sheet-backdrop').forEach((x) => { mo.observe(x, { attributes: true, attributeFilter: ['class'] }); const box = x.querySelector('.sheet, .palette'); if (box && !box.hasAttribute('tabindex')) box.setAttribute('tabindex', '-1'); });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || e.defaultPrevented) return;
    const hp = $('#historyPop');
    if (hp && !hp.classList.contains('hidden')) { hp.classList.add('hidden'); $('#chatHistoryBtn').setAttribute('aria-expanded', 'false'); $('#chatHistoryBtn').focus(); return; }
    const top = topSheet();
    if (!top || top.classList.contains('as-page') || top.id === 'palette') return;   // pages and the palette have their own Esc
    e.preventDefault();
    if (top.id === 'settingsSheet') closeSettings(); else top.classList.add('hidden');
  });
}

function bindShell() {
  bindDialogs();
  applyTheme(themeNow());
  $('#themeBtn').addEventListener('click', () => { const t = THEMES[(THEMES.indexOf(themeNow()) + 1) % THEMES.length]; applyTheme(t); toast(`Theme: ${t}`); });
  $$('.side-btn[data-open]').forEach((b) => b.addEventListener('click', () => { closePages(); $('#' + b.dataset.open)?.click(); }));   // one page at a time
  let collapsed = false; try { collapsed = localStorage.getItem('abhify_side') === 'collapsed'; } catch { /* storage blocked */ }
  const setCollapsed = (on) => {
    $('#app').classList.toggle('side-collapsed', on); $('#sideCollapse').setAttribute('aria-pressed', String(on));
    $('#sideCollapse').querySelector('span').textContent = on ? 'Expand' : 'Collapse';
    try { localStorage.setItem('abhify_side', on ? 'collapsed' : 'open'); } catch { /* storage blocked */ }
  };
  setCollapsed(collapsed);
  $('#sideCollapse').addEventListener('click', () => setCollapsed(!$('#app').classList.contains('side-collapsed')));
}

/* ---------- 7g. AI ACTION CENTER (dev.8) ----------
   Reusable actions on any answer. Each one is a follow-up question sent through the normal chat (same model, same
   checks, same history), so nothing here is a separate or simulated AI. Answers are clipped to fit the 4,000-character limit. */
const AI_ACTIONS = [
  ['summarize', 'Summarize', (t) => `Summarize this in 3 to 5 bullet points:\n\n${t}`],
  ['simplify', 'Explain simply', (t) => `Explain this more simply, for a beginner, with one everyday example:\n\n${t}`],
  ['extract', 'Key points', (t) => `Extract the key facts and terms from this as a short list:\n\n${t}`],
  ['translate', 'Translate…', (t, lang) => `Translate this into ${lang}. Keep code and names unchanged:\n\n${t}`],
  ['quiz', 'Quiz me', (t) => `Write 3 multiple-choice questions (A–D) that test understanding of this, then list the answers with one-line explanations:\n\n${t}`],
  ['cards', 'Flashcards', (t) => `Make 5 flashcards from this, one per line as "Q: … | A: …":\n\n${t}`],
  ['checklist', 'Checklist', (t) => `Turn this into a short, practical checklist of steps ("- [ ] …"):\n\n${t}`],
  ['rewrite', 'Rewrite clearly', (t) => `Rewrite this more clearly and concisely, keeping every fact:\n\n${t}`],
];
const answerStore = [];
function actionBar(answer) {
  const i = answerStore.push(answer) - 1;
  return `<div class="ai-actions" role="group" aria-label="Actions on this answer" data-ans="${i}">` +
    AI_ACTIONS.map(([id, label]) => `<button type="button" class="act" data-act="${id}">${label}</button>`).join('') + '</div>';
}
function runAction(id, answer) {
  const a = AI_ACTIONS.find((x) => x[0] === id); if (!a) return;
  let lang = '';
  if (id === 'translate') { lang = (prompt('Translate into which language?', 'Hindi') || '').trim().slice(0, 40); if (!lang) return; }
  sendChat(a[2](String(answer).slice(0, 3300), lang));
}

/* ---------- 7h. PERFORMANCE (dev.8) ---------- */
let perfTimer = null;
async function samplePerf() {
  try {
    const p = await api('/system/performance', { timeout: 8000 });
    const g = p.gpus[0];
    const tile = (acc, k, v, sub) => `<div class="perf-tile" data-acc="${acc}"><span class="k">${k}</span><b>${v}</b><small class="muted">${sub}</small>
      <span class="meter"><i style="width:${Math.min(100, Math.max(0, parseFloat(v) || 0))}%"></i></span></div>`;
    putHtml($('#perfStats'), tile('chat', 'CPU', `${Math.round(p.cpu_percent)}%`, 'all cores') +
      tile('docs', 'RAM', `${Math.round(p.ram_percent)}%`, `${p.ram_used_gb} of ${p.ram_total_gb} GB`) +
      (g ? tile('study', 'GPU', `${g.util_percent}%`, esc(g.name)) + tile('memory', 'VRAM', `${Math.round(g.vram_used_gb / g.vram_total_gb * 100)}%`, `${g.vram_used_gb} of ${g.vram_total_gb} GB`)
        : '<div class="perf-tile"><span class="k">GPU</span><b>–</b><small class="muted">No NVIDIA GPU reported (nvidia-smi not found)</small></div>'));
    putHtml($('#perfLoaded'), !p.ollama ? '<div class="muted small">Ollama isn\'t reachable.</div>'
      : p.loaded.length ? p.loaded.map((m) => `<div class="list-item"><div class="text"><b>${esc(m.name)}</b>${m.chat ? '' : ' <span class="tag">embedding</span>'}
          <div class="meta">${m.vram_gb} GB in GPU memory of ${m.size_gb} GB · unloads ${m.unloads_at ? new Date(m.unloads_at).toLocaleTimeString() : 'when Ollama decides'}</div></div></div>`).join('')
      : '<div class="muted small">No model is loaded right now (Ollama loads one on the next question).</div>');
    const l = p.last_inference;
    putHtml($('#perfLast'), l ? `<b>${esc(l.model)}</b> · ${l.tokens_per_second} tokens/s · ${l.output_tokens} tokens · ${l.total_seconds} s total` +
      (l.load_seconds > 0.5 ? ` (of which ${l.load_seconds} s loading the model)` : '')
      + `<br>First words after ${Math.round(((l.load_seconds || 0) + (l.prompt_seconds || 0)) * 100) / 100} s (model preparation ${l.load_seconds ?? '–'} s, reading the question ${l.prompt_seconds ?? '–'} s) · ${esc(new Date(l.at * 1000).toLocaleTimeString())}`
      : 'No answer yet since the backend started.');
    const sp = await api('/models/speed', { timeout: 5000 }).catch(() => null);          // 8.8 speed by model
    const rows = Object.entries(sp?.models || {}).sort((a, b) => (b[1].tps || 0) - (a[1].tps || 0));
    putHtml($('#perfSpeed'), rows.length ? rows.map(([name, m]) => `<div class="list-item"><div class="text"><b>${esc(name)}</b>
        <div class="meta">${m.tps} tokens/s · first words after ${m.first_s ?? '–'} s · ${m.answers} answer${m.answers === 1 ? '' : 's'} measured</div></div></div>`).join('')
      : '<div class="muted small">No speeds measured yet. Each local answer adds one.</div>');
  } catch (e) { putHtml($('#perfStats'), `<p class="small err">${esc(e.message)}</p>`); }
}
let perfModule = null;   // 10.2 (P5): the Performance Center (perf-ui.js)
async function openPerf() {
  closePages(); openSheet('perfSheet');                              // one page at a time, from any path (Settings, launcher, System)
  try {
    perfModule ??= await import('./perf-ui.js');
    if (!openPerf.wired) {
      openPerf.wired = true; perfModule.wirePerfCenter();
      $('#perfSpeedClear')?.addEventListener('click', async () => { if (confirm('Reset the measured speeds of all models?')) { await api('/models/speed', { method: 'DELETE' }).catch((e) => toast(e.message)); samplePerf(); } });
    }
    perfModule.renderPerfCenter();
  } catch (e) { toast(`Couldn't open the Performance Center: ${e.message}`); }
  clearInterval(perfTimer); perfTimer = null;
  if (PLATFORM === 'web' || state.engine === 'device' || state.apiBase === null || state.remote) return;   // the computer's live numbers: Windows only
  samplePerf();
  perfTimer = setInterval(() => { if ($('#perfSheet').classList.contains('hidden')) { clearInterval(perfTimer); perfTimer = null; } else samplePerf(); }, 3000);
}

/* ---------- 7f. THE AI ORB (dev.8) ----------
   The orb shows what the assistant is really doing: listening (voice), thinking (waiting for an answer), ready, or
   unavailable (the AI backend isn't reachable). Updated where those states change; CSS animates it (off with reduced motion). */
function orbState() {
  if (voice.listening) return ['listening', 'Listening'];
  if (state.busy.chat) return ['thinking', 'Thinking'];
  if (state.engine !== 'device' && !state.online) return ['error', 'AI unavailable'];
  return ['idle', 'Ready'];
}
/* 8.8 living aurora: the part of the day and the assistant's state, for the background (styles.css section 11) */
function setDaypart() {
  const h = new Date().getHours();
  document.documentElement.dataset.daypart = h >= 5 && h < 8 ? 'dawn' : h >= 8 && h < 17 ? 'day' : h >= 17 && h < 20 ? 'dusk' : 'night';
}
setDaypart(); setInterval(setDaypart, 5 * 60000);
if (store.get('abhify_has_chatted')) document.getElementById('homeHero')?.classList.add('compact');   // 8.10: returning users get the compact hero
function updateOrb() {
  const [s, label] = orbState();
  document.documentElement.dataset.ai = s;
  $$('.orb[id]').forEach((o) => { o.dataset.state = s; o.setAttribute('aria-label', `${state.assistantName || 'Abhify'}: ${label.toLowerCase()}${o.classList.contains('orb-talk') ? (voice.listening ? ' · tap to stop' : ' · tap to talk') : ''}`); });
  const t = $('#homeOrbState'); if (t) t.textContent = label;
  renderSideModel();
}

/* 7.0 Synapse: the sidebar's "Active model" card. Only real data: the model that answers next (this chat's choice, the
   default from /models, or the one /health reports) and the connection state already shown in the status bar. */
function sideModelView() {
  if (state.engine === 'device') {
    const [text, dot] = deviceStatus(state.device);
    return { name: state.device.support?.label || 'On-device AI', text, dot };
  }
  const h = state.health;
  const name = state.chatModel || state.models.def || h?.llm_model || '–';
  if (cloudModel(state.chatModel).cloud) {                          // 7.1: this chat uses a cloud model
    const c = cloudModel(state.chatModel), up = (state.models.cloud || []).some((x) => x.id === state.chatModel);
    return { name: c.model, text: `${PROV_TITLE[c.provider] || c.provider} · cloud${up ? '' : ' · not connected'}`, dot: up && state.online ? 'on' : 'warn' };
  }
  if (!state.online || !h) return { name, text: state.remote ? 'Computer not reachable' : 'Offline', dot: 'off' };
  if (!h.ollama) return { name, text: 'Ollama not running', dot: 'off' };
  if (!h.llm_ready) return { name, text: 'Model not installed', dot: 'warn' };
  return { name, text: h.remote ? 'Your computer · ready' : 'Local · ready', dot: 'on' };
}
function renderSideModel() {
  const box = $('#sideModel'); if (!box) return;
  const v = sideModelView();
  $('#sideModelName').textContent = v.name;
  $('#sideModelName').title = v.name;
  $('#sideModelText').textContent = v.text;
  $('#sideModelDot').className = 'dot ' + v.dot;
  box.dataset.state = v.dot;
  box.setAttribute('aria-label', `Active model: ${v.name}. ${v.text}`);
}

/* ---------- 7l. BRAND LAUNCHER (dev.8) ----------
   Clicking the Abhify brand (sidebar; header logo on phones) opens every destination, grouped Workspace / AI System /
   Application. Each entry opens the page that already exists; opening the launcher itself starts nothing (no model load,
   no request), it only reads what the app already knows for the status line. */
const LAUNCH = {
  home: () => switchTab('home'), chat: () => switchTab('chat'), interview: () => switchTab('interview'), mcq: () => switchTab('mcq'),
  news: () => switchTab('news'), study: () => switchTab('study'), tasks: () => openTasks(), projects: () => openProjects(),   // 8.2: study in the launcher
  calendar: () => openCalendar(), focus: () => openFocus(), goals: () => openGoals(), skills: () => openSkills(), research: () => openResearch(), actions: () => openActions(),
  agents: () => openWorkspace(),   // 9.7 Agent Workspace
  overview: () => openOverview(), voicefirst: () => startVoiceFirst(), vision: () => openVision(),   // 8.0, 7.9 (7.4-7.8 entries above)
  transcripts: () => openTranscripts(),   // 9.9 dev.3
  chart: () => openChart(),   // 9.9 dev.5
  running: () => openRunning(),   // 10.0 dev.2
  integrations: () => openIntegrations(),   // 10.0 dev.4
  personalization: () => { closePages(); $('#settingsBtn').click(); setTimeout(() => showSettingsCat('personal'), 0); },   // 10.0 dev.5
  documents: () => { closePages(); $('#openKnowledge').click(); },   // 8.0 fix: this entry had been commented out by a trailing comment (Knowledge did nothing)
  memory: () => { closePages(); $('#openMemory').click(); }, models: () => openModelLib(),
  tools: () => openLauncher($('#brandLauncher')),
  performance: () => openPerf(), system: () => { closePages(); $('#openSystem').click(); }, settings: () => $('#settingsBtn').click(),
};
let launchOpener = null;
function launcherCurrent() {
  const pages = { tasksSheet: 'tasks', workspaceSheet: 'agents', calendarSheet: 'calendar', focusSheet: 'focus', hubSheet: 'goals', skillsSheet: 'skills', researchSheet: 'research', actionsSheet: 'actions', osSheet: 'overview', visionSheet: 'vision', projectsSheet: 'projects', newsReaderSheet: 'news', knowledgeSheet: 'documents', memorySheet: 'memory', perfSheet: 'performance', systemSheet: 'system', setupSheet: 'models', modelLibSheet: 'models', settingsSheet: 'settings' };
  const open = Object.keys(pages).find((id) => $('#' + id) && !$('#' + id).classList.contains('hidden'));
  return open ? pages[open] : current;
}
function openLauncher(opener) {
  launchOpener = opener;
  const now = launcherCurrent();
  $$('.launch-item').forEach((b) => { const on = b.dataset.go === now; b.classList.toggle('active', on); b.setAttribute('aria-current', on ? 'page' : 'false'); });
  const v = modelChipView();
  $('#launchStatus').textContent = `${v.label} · ${$('#statusText').textContent}`;      // existing state only
  $('#launcher').classList.remove('hidden');
  $$('#brandLauncher, #brandLauncherMobile').forEach((b) => b.setAttribute('aria-expanded', 'true'));
  ($('.launch-item.active') || $('.launch-item')).focus();
}
function closeLauncher(focusBack = true) {
  if ($('#launcher').classList.contains('hidden')) return;
  $('#launcher').classList.add('hidden');
  $$('#brandLauncher, #brandLauncherMobile').forEach((b) => b.setAttribute('aria-expanded', 'false'));
  if (focusBack) launchOpener?.focus();
}
function bindLauncher() {
  const toggle = (e) => { e.stopPropagation(); $('#launcher').classList.contains('hidden') ? openLauncher(e.currentTarget) : closeLauncher(); };
  $('#brandLauncher').addEventListener('click', toggle);
  $('#brandLauncherMobile').addEventListener('click', toggle);
  $('#launcher').addEventListener('click', (e) => {
    const b = e.target.closest('[data-go]'); if (!b) return;
    closeLauncher(false); LAUNCH[b.dataset.go]?.();
  });
  // 7.0: the sidebar's Workspace group opens the same pages as the launcher
  $$('.side-go').forEach((b) => b.addEventListener('click', (e) => { e.stopPropagation(); LAUNCH[b.dataset.go]?.(); }));
  document.addEventListener('click', (e) => { if (!e.target.closest('#launcher, #brandLauncher, #brandLauncherMobile')) closeLauncher(false); });
  $('#launcher').addEventListener('keydown', (e) => {
    const all = [...$$('.launch-item')], i = all.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); closeLauncher(); }
    else if (['ArrowDown', 'ArrowRight'].includes(e.key)) { e.preventDefault(); all[(i + 1) % all.length].focus(); }
    else if (['ArrowUp', 'ArrowLeft'].includes(e.key)) { e.preventDefault(); all[(i - 1 + all.length) % all.length].focus(); }
  });
  $$('.qa').forEach((b) => b.addEventListener('click', () => ({ chat: () => switchTab('chat'), task: () => openTasks(), study: () => switchTab('mcq'), news: () => switchTab('news') })[b.dataset.qa]()));
}

/* ---------- 7m. PROJECTS (stability milestone) ----------
   A project groups existing documents (by reference), its chats and its AI tasks, with its own instructions. Its chat
   and tasks use only its documents (backend: projects.py). Deleting a project never deletes documents or chats. */
const proj = { list: [], current: null };
async function openProjects() {
  closePages(); openSheet('projectsSheet');
  $('#projView').classList.add('hidden'); $('#projList').classList.remove('hidden');
  if (!proj.list.length) $('#projCards').innerHTML = skeleton(2);
  try { proj.list = (await api('/projects')).projects; renderProjects(); }
  catch (e) { $('#projCards').innerHTML = stateHtml('error', "Couldn't load your projects", e.message === 'offline' ? 'Projects need the Abhify.AI app on this computer.' : e.message); }
}
function renderProjects() {
  const all = $('#projShowArchived').checked, list = proj.list.filter((p) => all || !p.archived);
  $('#projCards').innerHTML = list.length ? list.map((p) => `<button class="proj-card" data-pid="${esc(p.id)}" data-acc="know">
      <b>${p.archived ? '🗄' : '🗂'} ${esc(p.name)}</b><small class="muted">${p.documents.length} document${p.documents.length === 1 ? '' : 's'} · ${p.conversations.length} chat${p.conversations.length === 1 ? '' : 's'}${p.archived ? ' · archived' : ''}</small></button>`).join('')
    : stateHtml('empty', 'No projects yet', 'Create one above: it keeps its own instructions, documents and chats.');
}
async function showProject(pid) {
  let p; try { p = await api(`/projects/${encodeURIComponent(pid)}`); } catch (e) { toast(e.message); return; }
  proj.current = p;
  $('#projList').classList.add('hidden'); $('#projView').classList.remove('hidden');
  const docs = p.documents_status.map((d) => `<li>${esc(d.name)} ${d.indexed ? '' : '<span class="small err">(not in the knowledge index any more)</span>'}
    <button class="act" data-pact="unlink" data-name="${esc(d.name)}" aria-label="Remove ${esc(d.name)} from the project">Remove from project</button></li>`).join('');
  $('#projView').innerHTML = `<div class="task-card" data-acc="know">
    <div class="task-head"><div><b>${esc(p.name)}</b><br><small class="muted">${p.archived ? 'Archived · ' : ''}${p.documents.length} documents · ${p.chats.length} chats · ${p.tasks.length} AI tasks</small></div>
      <button class="btn btn-ghost btn-sm" data-pact="back">All projects</button></div>
    ${p.archived ? '<p class="small muted">Archived: not offered in the Task Runner. Restore it to work on it again.</p>' : ''}
    <div class="proj-actions">
      <button class="btn btn-primary btn-sm" data-pact="chat">💬 Chat in this project</button>
      <button class="btn btn-ghost btn-sm" data-pact="task">✅ AI task</button>
      <button class="btn btn-ghost btn-sm" data-pact="study">🗓 Study plan</button>
      <button class="btn btn-ghost btn-sm" data-pact="quiz">❔ Quiz</button>
      <button class="btn btn-ghost btn-sm" data-pact="overview">📋 Status overview</button></div>
    <h3>Agent <span class="muted small">(plans from your records; changes only what you approve)</span></h3>
    <div class="proj-actions">
      <button class="btn btn-ghost btn-sm" data-pact="agent" data-wf="status">Status &amp; blockers</button>
      <button class="btn btn-ghost btn-sm" data-pact="agent" data-wf="priorities">Suggest priorities</button>
      <button class="btn btn-ghost btn-sm" data-pact="agent" data-wf="docs">Related documents</button>
      <button class="btn btn-ghost btn-sm" data-pact="agent" data-wf="unfinished">Unfinished work</button>
      <button class="btn btn-ghost btn-sm" data-pact="agent" data-wf="duplicates">Possible duplicates</button></div>
    <div id="projAgent" class="agent-out" aria-live="polite"></div>
    <h3>Documents</h3><ul class="list small">${docs || '<li class="muted">No documents yet.</li>'}</ul>
    <div class="row"><select id="projAddDoc" class="select" aria-label="Add a document from your knowledge folder"></select><button class="btn btn-ghost btn-sm" data-pact="link">Add</button></div>
    <p class="muted small">Adding links a document from your knowledge folder (nothing is copied); removing it never deletes the document.</p>
    <h3>Where you left off</h3>
    ${p.brief ? `<p class="small" style="white-space:pre-line">${esc(p.brief.split('\n').slice(1).join('\n').replace(/^- /gm, '• '))}</p>`
      : '<p class="muted small">Nothing recorded yet. Add the objective, status and next actions below; project chats then use them (from your records only).</p>'}
    <details class="proj-status"><summary>Project status (written by you)</summary>
      ${[['objective', 'Objective', 1], ['stack', 'Technology', 1], ['current', 'Current status', 2], ['milestones', 'Completed milestones (one per line)', 2],
         ['issues', 'Open issues / blockers (one per line)', 2], ['next', 'Next actions (one per line)', 2], ['decisions', 'Decisions (one per line)', 2]].map(([k, label, rows]) => {
        const v = (p.status || {})[k]; const text = Array.isArray(v) ? v.join('\n') : (v || '');
        return `<label class="field"><span class="small">${label}</span><textarea class="input" rows="${rows}" data-pstatus="${k}" maxlength="${rows > 1 ? 2000 : 400}">${esc(text)}</textarea></label>`; }).join('')}
    </details>
    <h3>Instructions</h3>
    <textarea id="projInstr" class="input" rows="4" maxlength="1500" placeholder="e.g. Answer at master's level and cite the documents.">${esc(p.instructions || '')}</textarea>
    <label class="field check"><input type="checkbox" id="projMem" ${p.use_memory ? 'checked' : ''}><span>Use my personal memory in this project's chats (only when memory is on)</span></label>
    <div class="row"><button class="btn btn-primary btn-sm" data-pact="save">Save</button></div>
    ${p.chats.length ? `<h3>Chats</h3><ul class="list small">${p.chats.map((c) => `<li>${esc(c.title)} <button class="act" data-pact="open-chat" data-cid="${esc(c.id)}">Continue</button></li>`).join('')}</ul>` : ''}
    ${p.tasks.length ? `<h3>AI tasks</h3><ul class="list small">${p.tasks.map((t) => `<li>${esc(t.title)} · ${esc(t.status)} <button class="act" data-pact="open-task" data-tid="${esc(t.id)}">Open</button></li>`).join('')}</ul>` : ''}
    <div class="proj-actions">
      <button class="btn btn-ghost btn-sm" data-pact="rename">Rename</button>
      <button class="btn btn-ghost btn-sm" data-pact="${p.archived ? 'restore' : 'archive'}">${p.archived ? 'Restore' : 'Archive'}</button>
      <button class="btn btn-ghost btn-sm" data-pact="export">Export</button>
      <button class="btn btn-ghost btn-sm danger" data-pact="delete">Delete…</button></div></div>`;
  try {
    const { documents } = await api('/tasks/sources');
    const have = new Set(p.documents);
    $('#projAddDoc').innerHTML = documents.filter((d) => !have.has(d)).map((d) => `<option>${esc(d)}</option>`).join('') || '<option value="">All your documents are in this project</option>';
  } catch { /* list stays empty */ }
}
async function projectAction(a, el) {
  const p = proj.current; if (!p && a !== 'back') return;
  const id = p && encodeURIComponent(p.id);
  try {
    if (a === 'back') return openProjects();
    if (a === 'overview-back') return showProject(p.id);
    if (a === 'chat') { closePages(); newChat(p); switchTab('chat'); toast(`Chatting in ${p.name}`); return; }
    if (a === 'open-chat') { closePages(); newChat(p); openConversation(el.dataset.cid); return; }   // 6.1: history loaded once (was twice)
    if (a === 'task' || a === 'study' || a === 'quiz') return openTasks({ project: p.id, template: a === 'task' ? 'summary' : a });
    if (a === 'open-task') { await openTasks(); return showTask(el.dataset.tid); }
    if (a === 'overview') return showProjectOverview(p.id);
    if (a === 'agent') return agentPlan(p.id, el.dataset.wf);
    if (a === 'agent-apply') return agentApply(p.id);
    if (a === 'agent-undo') return agentUndo(p.id);
    if (a === 'link') { const n = $('#projAddDoc').value; if (!n) return; await api(`/projects/${id}/documents`, { method: 'POST', body: { names: [n] } }); }
    if (a === 'unlink') await api(`/projects/${id}/documents?name=${encodeURIComponent(el.dataset.name)}`, { method: 'DELETE' });
    if (a === 'save') {
      const status = {}; let changed = false;
      $$('[data-pstatus]').forEach((t) => { const k = t.dataset.pstatus; const lists = ['milestones', 'issues', 'next', 'decisions'];
        const old = (p.status || {})[k]; const was = Array.isArray(old) ? old.join('\n') : (old || '');
        if (t.value.trim() !== was.trim()) changed = true;
        status[k] = lists.includes(k) ? t.value.split('\n').map((x) => x.trim()).filter(Boolean).slice(0, 12) : t.value.trim().slice(0, 400); });
      await api(`/projects/${id}`, { method: 'PATCH', body: { instructions: $('#projInstr').value, use_memory: $('#projMem').checked, ...(changed ? { status } : {}) } });
      toast('Project saved');
    }
    if (a === 'rename') { const n = prompt('New name for the project', p.name); if (!n?.trim()) return; await api(`/projects/${id}`, { method: 'PATCH', body: { name: n.trim() } }); if (state.project?.id === p.id) setChatProject({ id: p.id, name: n.trim() }); }
    if (a === 'archive' || a === 'restore') { await api(`/projects/${id}/archive`, { method: 'POST', body: { archived: a === 'archive' } }); if (a === 'archive' && state.project?.id === p.id) setChatProject(null); }
    if (a === 'export') {
      const res = await fetch(`${state.apiBase}/projects/${id}/export`, { headers: authHeaders() });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const url = URL.createObjectURL(await res.blob());
      Object.assign(document.createElement('a'), { href: url, download: `${p.name.replace(/[^\w -]+/g, '').trim().slice(0, 50) || 'project'}.md` }).click();
      setTimeout(() => URL.revokeObjectURL(url), 2000); return;
    }
    if (a === 'delete') {
      if (!confirm(`Delete the project "${p.name}"?\n\nOnly the project is removed. Its documents stay in your knowledge folder and its chats and AI tasks stay in your history.`)) return;
      await api(`/projects/${id}?confirm=true`, { method: 'DELETE' });
      if (state.project?.id === p.id) setChatProject(null);
      toast('Project deleted (documents and chats kept)'); return openProjects();
    }
    showProject(p.id);
  } catch (e) { toast(e.message); }
}
/* 5.6: read-only Status overview (GET /projects/{pid}/overview). No edit controls: everything shown is what was recorded. */
function overviewHtml(o) {
  const list = (items, empty) => items.length ? `<ul class="list small">${items.map((x) => `<li>${esc(x.text)} <span class="src">· ${esc(x.source)}</span></li>`).join('')}</ul>`
    : `<p class="muted small">${esc(empty)}</p>`;
  const st = o.status, act = o.activity;
  const box = (title, body) => `<div class="ov-box"><h4>${title}</h4>${body}</div>`;
  return `<div class="task-card" data-acc="know">
    <div class="task-head"><div><b>📋 ${esc(o.name)} · Status overview</b><br><small class="muted">${o.archived ? 'Archived · ' : ''}Read-only${st.age ? ` · status recorded ${esc(st.age)}` : ' · no status recorded yet'}</small></div>
      <button class="btn btn-ghost btn-sm" data-pact="overview-back">Back to project</button></div>
    ${o.instructions_excerpt ? `<p class="small"><b>Instructions:</b> ${esc(o.instructions_excerpt)}</p>` : ''}
    ${st.recorded ? `<p class="small">${[st.objective && `<b>Objective:</b> ${esc(st.objective)}`, st.stack && `<b>Technology:</b> ${esc(st.stack)}`, st.current && `<b>Current:</b> ${esc(st.current)}`].filter(Boolean).join('<br>')}</p>`
      : '<p class="muted small">Nothing recorded yet. Fill in "Project status (written by you)" on the project page.</p>'}
    <div class="ov-grid">
      ${box('✅ Milestones (recorded progress)', list(o.milestones, 'None recorded.'))}
      ${box('⛔ Issues / blockers', list(o.issues, 'None recorded.'))}
      ${box('🧭 Decisions', list(o.decisions, 'None recorded.'))}
      ${box('➡️ Next actions', list(o.next, 'None recorded.'))}
      ${box('📄 Documents', o.documents.length ? `<ul class="list small">${o.documents.map((d) => `<li>${esc(d.name)}${d.indexed ? '' : ' <span class="small err">(not in the knowledge index any more)</span>'}</li>`).join('')}</ul>` : '<p class="muted small">No linked documents.</p>')}
      ${box('🕘 Recent activity', `<p class="small">${act.conversations} chat${act.conversations === 1 ? '' : 's'}${act.conversations_age ? ` · last active ${esc(act.conversations_age)}` : ''}</p>`
        + (act.tasks.length ? `<ul class="list small">${act.tasks.map((t) => `<li>${esc(t.title)} <span class="src">· AI task · ${esc(t.status)}</span></li>`).join('')}</ul>` : '<p class="muted small">No AI tasks for this project.</p>'))}
    </div>
    <h3>Next possible actions</h3>${list(o.next_possible_actions, 'Nothing to suggest: no open issues or next actions are recorded.')}
    <p class="muted small">${esc(o.note)}</p></div>`;
}
async function showProjectOverview(pid) {
  let o; try { o = await api(`/projects/${encodeURIComponent(pid)}/overview`); } catch (e) { toast(e.message); return; }
  $('#projList').classList.add('hidden'); $('#projView').classList.remove('hidden');
  $('#projView').innerHTML = overviewHtml(o) + '<h3 class="set-h">Related</h3><div id="projRelated"></div>';   // 10.0 dev.4: the Related panel
  import('./related-ui.js').then((m) => m.fill($('#projRelated'), `project:${pid}`)).catch(() => {});
}
/* 5.6 Desktop Agent 2.0: plan (read-only) -> tick proposals -> "Approve N" -> verified result -> Undo. */
const agent = { run: null, applied: null };
function agentPlanHtml(r) {
  const secs = r.sections.map((s) => `<b>${esc(s.title)}</b><ul class="list small">${s.lines.map((l) => `<li>${esc(l.text)} <span class="src">· ${esc(l.source)}</span></li>`).join('')}</ul>`).join('')
    || '<p class="muted small">Nothing in this project\'s records for this check.</p>';
  const props = r.proposals.length ? `<h4>Proposed changes <span class="muted small">(nothing changes until you approve)</span></h4>`
    + r.proposals.map((x) => `<label class="agent-prop small"><input type="checkbox" data-agent-item="${esc(x.id)}" checked><span>${esc(x.label)} <span class="src">· ${esc(x.source)} · ${esc(x.tool)} (${x.kind === 'REVERSIBLE' ? 'can be undone' : esc(x.kind)})</span></span></label>`).join('')
    + `<div class="row"><button class="btn btn-primary btn-sm" data-pact="agent-apply" id="agentApprove">Approve ${r.proposals.length}</button></div>` : '';
  return `<div class="task-card"><div><b>${esc(r.title)}</b><span class="muted small"> · read-only plan</span></div>${secs}${props}</div>`;
}
async function agentPlan(pid, wf) {
  const out = $('#projAgent'); out.innerHTML = skeleton(2);
  try { agent.run = await api('/agent/plan', { method: 'POST', body: { project_id: pid, workflow: wf } }); agent.applied = null; }
  catch (e) { out.innerHTML = `<p class="small err">${esc(e.message)}</p>`; return; }
  out.innerHTML = agentPlanHtml(agent.run);
  out.onchange = () => { const n = $$('[data-agent-item]:checked').length; const b = $('#agentApprove'); if (b) { b.textContent = `Approve ${n}`; b.disabled = !n; } };
}
async function agentApply(pid) {
  const ids = [...$$('[data-agent-item]:checked')].map((x) => x.dataset.agentItem); if (!ids.length || !agent.run) return;
  let r; try { r = await api('/agent/apply', { method: 'POST', body: { project_id: pid, run_id: agent.run.run_id, item_ids: ids, approved: true } }); }
  catch (e) { toast(e.message); return; }
  agent.applied = r;
  const label = (id) => (agent.run.proposals.find((x) => x.id === id) || {}).label || id;
  $('#projAgent').innerHTML = `<div class="task-card"><b>Result</b><ul class="list small">${r.results.map((x) => `<li>${x.applied ? (x.verified ? '✅' : '⚠️') : '•'} ${esc(label(x.id))} <span class="src">· ${esc(x.note || '')}</span></li>`).join('')}</ul>
    ${r.can_undo ? '<div class="row"><button class="btn btn-ghost btn-sm" data-pact="agent-undo">Undo</button></div>' : ''}</div>`;
  toast(`${r.applied} change${r.applied === 1 ? '' : 's'} applied and checked`);
}
async function agentUndo(pid) {
  if (!agent.run) return;
  let r; try { r = await api('/agent/undo', { method: 'POST', body: { run_id: agent.run.run_id } }); } catch (e) { toast(e.message); return; }
  await showProject(pid);
  $('#projAgent').innerHTML = `<p class="small">↩ Undone: ${r.reverted.length} change${r.reverted.length === 1 ? '' : 's'}${r.reverted.every((x) => x.verified) ? ' (checked in the saved project)' : ''}.</p>`;
}
function bindProjects() {
  $('#openProjects').addEventListener('click', openProjects);
  $('#projectsClose').addEventListener('click', () => closeSheet('projectsSheet'));
  $('#projShowArchived').addEventListener('change', renderProjects);
  $('#projNew').addEventListener('submit', async (e) => {
    e.preventDefault(); const n = $('#projName').value.trim(); if (!n) return;
    try { const p = await api('/projects', { method: 'POST', body: { name: n } }); $('#projName').value = ''; showProject(p.id); } catch (err) { toast(err.message); }
  });
  $('#projCards').addEventListener('click', (e) => { const b = e.target.closest('[data-pid]'); if (b) showProject(b.dataset.pid); });
  $('#projView').addEventListener('click', (e) => { const b = e.target.closest('[data-pact]'); if (b) projectAction(b.dataset.pact, b); });
  $('#projectChip').addEventListener('click', () => { setChatProject(null); newChat(); });
  $$('[data-settings-go]').forEach((b) => b.addEventListener('click', () => { closeSheet('settingsSheet'); LAUNCH[b.dataset.settingsGo]?.(); }));
}

/* ---------- 7k. AI TASK RUNNER (dev.8) ----------
   Templates and execution live in the backend (task_runner.py: /tasks…). The page picks a template, a source and a
   model, starts the task and follows its steps until it finishes. Saving to Knowledge always asks first. */
/* 7.4 Calendar and Focus Mode (productivity-ui.js, loaded on first use): the backend on Windows, this browser's storage in the Web app. */
let productivityModule = null;
async function productivityUi() { productivityModule ??= await import('./productivity-ui.js'); return productivityModule; }
async function openCalendar() { try { (await productivityUi()).openCalendar(); } catch (e) { toast(`Couldn't open the calendar: ${e.message}`); } }
async function openFocus() { try { (await productivityUi()).openFocus(); } catch (e) { toast(`Couldn't open Focus: ${e.message}`); } }
/* 7.5 Personal Intelligence Hub (hub-ui.js, loaded on first use): Today with Abhi on Home, Goals & habits, the Web app's briefing. */
let hubModule = null;
async function hubUi() { hubModule ??= await import('./hub-ui.js'); return hubModule; }
async function openGoals() { try { (await hubUi()).openGoals(); } catch (e) { toast(`Couldn't open Goals & habits: ${e.message}`); } }
let careerModule = null, researchModule = null, actionsModule = null, workspaceModule = null;   // 7.6, 7.7, 7.8, 9.7: loaded on first use
async function openSkills(tab) { try { careerModule ??= await import('./career-ui.js'); careerModule.openSkills(tab); } catch (e) { toast(`Couldn't open Skills & jobs: ${e.message}`); } }
async function openResearch() { try { researchModule ??= await import('./research-ui.js'); researchModule.openResearch(); } catch (e) { toast(`Couldn't open Research: ${e.message}`); } }
async function openWorkspace(tab = null) { try { workspaceModule ??= await import('./workspace-ui.js'); await workspaceModule.openWorkspace(tab); } catch (e) { toast(`Couldn't open Agents: ${e.message}`); } }   // 9.7
async function openActions() { try { actionsModule ??= await import('./actions-ui.js'); actionsModule.openActions(); } catch (e) { toast(`Couldn't open Abhi actions: ${e.message}`); } }
/** 7.8: a preview card instead of an AI answer, only when Abhi actions are allowed and your words match a fixed pattern. */
let osModule = null, visionModule = null, osCoreModule = null;
/** 8.0 Home: shortcuts (once) and the model recommendation (checked at most every 10 minutes; it reads the hardware). */
let recCheckedAt = 0;
async function renderHome80() {
  try {
    osModule ??= await import('./os-ui.js');
    osModule.renderShortcuts();
    osModule.renderHomeReview?.();                                     // 10.0 dev.2 (D3): Home's Review section
    if (Date.now() - recCheckedAt > 600000) { recCheckedAt = Date.now(); osModule.renderModelRec(); }
  } catch { /* optional sections */ }
}
window.launchTo = (k) => LAUNCH[k]?.();
// 10.0 dev.2 (D3): one Knowledge hub: the parts you keep, one tap from the Knowledge page (each page stays as it is)
document.getElementById('knowledgeHub')?.addEventListener('click', (e) => {
  const k = e.target.closest('[data-hub]')?.dataset.hub; if (!k || !LAUNCH[k]) return;
  closeSheet('knowledgeSheet'); LAUNCH[k]();
});
async function openOverview() { try { osModule ??= await import('./os-ui.js'); osModule.openOverview(); } catch (e) { toast(`Couldn't open the overview: ${e.message}`); } }
async function openVision() { try { visionModule ??= await import('./vision-ui.js'); visionModule.openVision(); } catch (e) { toast(`Couldn't open Ask about an image: ${e.message}`); } }
let intgModule = null;   // 10.0 dev.4: Integrations (Windows and Web)
async function openIntegrations() { try { intgModule ??= await import('./integrations-ui.js'); intgModule.openIntegrations(); } catch (e) { toast(`Couldn't open Integrations: ${e.message}`); } }
let runningModule = null;   // 10.0 dev.2: Running now (Windows and Web)
async function openRunning() { try { runningModule ??= await import('./running-ui.js'); runningModule.openRunning(); } catch (e) { toast(`Couldn't open Running now: ${e.message}`); } }
let chartModule = null;   // 9.9 dev.5: Chart this (Windows and Web)
async function openChart(opts = {}) { try { chartModule ??= await import('./chart-ui.js'); chartModule.openChart(opts); } catch (e) { toast(`Couldn't open Chart this: ${e.message}`); } }
let mediaModule = null;   // 9.9 dev.3: Transcripts (Windows and Web)
async function mediaUi() { mediaModule ??= await import('./media-ui.js'); return mediaModule; }
async function openTranscripts(id = null, at = null) { try { (await mediaUi()).openTranscripts(id, at); } catch (e) { toast(`Couldn't open Transcripts: ${e.message}`); } }
/** 8.0: habit reminders while the app is open (each one once a day). */
async function startOsReminders() { try { osModule ??= await import('./os-ui.js'); osModule.startReminders(); } catch { /* reminders are optional */ } }

/* 8.0 Voice-first mode: one tap starts the existing hands-free conversation (listen -> answer aloud -> listen again) for this
   session, whatever the Hands-free setting says. "stop", "goodbye" or "that's all" ends it, so do two silent turns in a row
   and the End button. The same voice engines, privacy notes and consent as before. Proposed Abhi actions still need a tap. */
function startVoiceFirst() {
  voice.first = true; voice.silences = 0; voice.conversation = true;
  $('#voiceFirstBar').classList.remove('hidden');
  closePages(); switchTab('chat');
  if (!voice.listening) startListening('dictate');
}
function endVoiceFirst(say = false) {
  if (!voice.first) return;
  voice.first = false; voice.silences = 0;
  if (!state.handsFree) voice.conversation = false;
  $('#voiceFirstBar').classList.add('hidden');
  if (voice.listening) stopListening(true);
  if (say) speak('Okay, voice mode is off.', 'voicefirst');
}
async function voiceFirstTurn(text) {
  osCoreModule ??= await import('./os-core.js');
  if (!text) {
    voice.silences = (voice.silences || 0) + 1;
    if (voice.silences >= osCoreModule.SILENCE_LIMIT) { toast('Voice-first mode ended: I didn\'t hear anything.'); endVoiceFirst(false); return; }
    setTimeout(() => { if (voice.first && !voice.listening) startListening('dictate'); }, 400);
    return;
  }
  voice.silences = 0;
  if (osCoreModule.isStop(text)) { endVoiceFirst(true); return; }
  sendChat(text, { speakAnswer: true });
}

/** 9.7 dev.4: the message asks for an agent in so many words: a card offers to plan it as a workflow (never started by
 *  itself); "Just answer" lets the chat answer as usual. */
async function agentOffer(text, speakAnswer) {
  let o = null;
  try { workspaceModule ??= await import('./workspace-ui.js'); o = await workspaceModule.chatOffer(text); } catch { return false; }
  if (!o) return false;
  const b = addMsg('bot', '').querySelector('.bubble');
  b.innerHTML = `<div class="app-reply action-card" role="group" aria-label="Plan with an agent"><p><b>Plan this with an agent?</b></p>
    <p>Abhi can plan “${esc(o.request.slice(0, 300))}” as a workflow with ${o.name ? `the ${esc(o.name)} agent` : 'the agent that fits'}.</p>
    <p class="muted small">You see the plan first in Agents; nothing runs until you press Start.</p>
    <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-offer-yes>Plan it</button><button type="button" class="btn btn-ghost btn-sm" data-offer-no>Just answer</button></div></div>`;
  b.onclick = (ev) => {
    const btn = ev.target.closest('button'); if (!btn) return;
    b.onclick = null;
    if (btn.dataset.offerYes !== undefined) { b.innerHTML = '<div class="app-reply" role="status"><p>Planning it in Agents…</p></div>'; workspaceModule.planFromChat(o); }
    else if (state.engine === 'device') { b.closest('.msg')?.remove(); deviceChat(text, { speakAnswer }); }   // the chat answers as usual
    else { b.innerHTML = ''; sendChat(text, { reuse: b.closest('.msg'), speakAnswer }); }
  };
  if (voice.first) speak('I can plan that with an agent. Check the card on screen.', 'action');
  return true;
}

let commandModule = null;
/** 10.0 dev.3: the command center (command-ui.js); true when the message was a command. A failure never blocks the chat. */
/** 10.3: the last question and answer of this chat (the raw answer text), for follow-ups; reset with a new chat. */
let lastTurn = null;
let assistModule = null;
async function assistRoute(text, speakAnswer) {
  try { assistModule ??= await import('./assist-ui.js'); return await assistModule.route(text, { speakAnswer, prev: lastTurn }); } catch { return null; }
}
async function commandCenter(text, speakAnswer) {
  try { commandModule ??= await import('./command-ui.js'); return await commandModule.handle(text, speakAnswer); } catch { return false; }
}
async function abhiAction(text) {
  try {
    actionsModule ??= await import('./actions-ui.js');
    const shown = await actionsModule.maybePropose(text);
    if (shown && voice.first) speak('I can do that. Check the card on screen and press Do it.', 'action');   // 8.0: never confirmed by voice
    return shown;
  } catch { return false; }
}
async function renderHub() { try { await (await hubUi()).renderHub(); } catch (e) { const b = $('#homeHub'); if (b) b.innerHTML = stateHtml('error', "Couldn't show today's summary", e.message, true); } }

const tasks = { templates: [], sources: null, tpl: null, srcKind: null, current: null, timer: null, preset: null };
/** [preset] {template, project}: opened from a project page, with that project's documents as the source. */
async function openTasks(preset = null) {
  tasks.preset = preset?.project ? preset : null;
  closePages(); openSheet('tasksSheet');
  try {
    if (!tasks.templates.length) tasks.templates = (await api('/tasks/templates')).templates;
    tasks.sources = await api('/tasks/sources');
    if (!state.models.loaded) await loadModels();
  } catch (e) {                                                   // 6.1: the shared error state, with a way to try again
    $('#taskTemplates').innerHTML = stateHtml('error', "Couldn't load the Task Runner", e.message === 'offline' ? 'The Task Runner needs the Abhify.AI app on this computer.' : e.message)
      + '<div class="row state-retry"><button type="button" class="btn btn-ghost btn-sm" data-retry-tasks>↻ Try again</button></div>';
    $('#taskTemplates').querySelector('[data-retry-tasks]').onclick = async () => { await checkConnection(); openTasks(preset); };
    $('#taskHistory').innerHTML = '';
    return;
  }
  const acc = { summary: 'docs', study: 'study', quiz: 'career', news: 'know', custom: 'chat' };
  $('#taskTemplates').innerHTML = tasks.templates.map((t) => `<button class="task-tpl" role="radio" aria-checked="${tasks.tpl === t.id}" data-tpl="${t.id}" data-acc="${acc[t.id]}">
      <b>${esc(t.title)}</b><small>${t.steps.map(esc).join(' → ')}</small></button>`).join('');
  $('#taskModel').innerHTML = `<option value="">Default (${esc(state.models.def || 'configured model')})</option>` +
    state.models.list.map((m) => `<option value="${esc(m.name)}" ${state.chatModel === m.name ? 'selected' : ''}>${esc(m.name)}${m.parameter_size ? ` · ${esc(m.parameter_size)}` : ''}${ollamaWhere(m)}</option>`).join('');
  renderTaskHistory();
  if (tasks.preset) { $('#taskView').classList.add('hidden'); pickTemplate(tasks.preset.template || 'summary'); }
}
function pickTemplate(id) {
  tasks.tpl = id; const t = tasks.templates.find((x) => x.id === id);
  $$('.task-tpl').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.tpl === id)));
  $('#taskForm').classList.remove('hidden'); $('#taskReqField').classList.toggle('hidden', id !== 'custom');
  $('#taskQuizOpts').classList.toggle('hidden', id !== 'quiz');
  const label = { document: 'Document', project: 'Project', news: 'News', text: 'Text' };
  const kinds = t.sources.includes('document') && (tasks.sources?.projects || []).length ? ['document', 'project', ...t.sources.slice(1)] : t.sources;
  $('#taskSrcKinds').innerHTML = kinds.map((k) => `<button class="chip" role="radio" data-kind="${k}">${label[k]}</button>`).join('');
  pickSourceKind(tasks.preset && kinds.includes('project') ? 'project' : kinds[0]);
}
function pickSourceKind(k) {
  tasks.srcKind = k;
  $$('#taskSrcKinds .chip').forEach((b) => { b.classList.toggle('active', b.dataset.kind === k); b.setAttribute('aria-checked', String(b.dataset.kind === k)); });
  const docs = tasks.sources?.documents || [];
  $('#taskDoc').classList.toggle('hidden', k !== 'document');
  $('#taskDoc').innerHTML = docs.length ? docs.map((d) => `<option>${esc(d)}</option>`).join('') : '<option value="">No documents in your knowledge folder yet</option>';
  const prj = tasks.sources?.projects || [];
  $('#taskProject').classList.toggle('hidden', k !== 'project');
  $('#taskProject').innerHTML = prj.map((p) => `<option value="${esc(p.id)}" ${tasks.preset?.project === p.id ? 'selected' : ''}>${esc(p.name)} · ${p.documents} document${p.documents === 1 ? '' : 's'}</option>`).join('');
  $('#taskNews').classList.toggle('hidden', k !== 'news');
  $('#taskNews').innerHTML = (tasks.sources?.news_categories || []).filter((c) => c.id !== 'local').map((c) =>
    `<button class="chip${c.id === 'foryou' ? ' active' : ''}" data-ncat="${esc(c.id)}">${esc(c.label)}</button>`).join('');
  $('#taskText').classList.toggle('hidden', k !== 'text');
}
async function startTask() {
  $('#taskFormErr').textContent = '';
  const source = { type: tasks.srcKind };
  if (tasks.srcKind === 'document') { source.name = $('#taskDoc').value; if (!source.name) { $('#taskFormErr').textContent = 'Add a document to your knowledge folder first.'; return; } }
  if (tasks.srcKind === 'project') { source.project_id = $('#taskProject').value; if (!source.project_id) { $('#taskFormErr').textContent = 'Create a project first.'; return; } }
  if (tasks.srcKind === 'news') source.categories = [...$$('#taskNews .chip.active')].map((b) => b.dataset.ncat);
  if (tasks.srcKind === 'text') { source.text = $('#taskText').value; source.label = 'Pasted text'; }
  if ($('#taskStart').disabled) return;                                // one submission per click, however fast
  $('#taskStart').disabled = true;
  try {
    const body = { template: tasks.tpl, request: $('#taskReq').value, source, model: $('#taskModel').value || null };
    if (tasks.tpl === 'quiz') body.options = { count: +$('#taskQCount').value, difficulty: $('#taskQLevel').value };
    if (source.project_id) body.project_id = source.project_id;                 // listed in the project's AI tasks
    const t = await api('/tasks', { method: 'POST', body });
    await api(`/tasks/${t.id}/run`, { method: 'POST' });
    showTask(t.id);
  } catch (e) { $('#taskFormErr').textContent = e.message; }
  finally { $('#taskStart').disabled = false; }
}
/** The whole task (every finished result and its sources) as Markdown, for Export. */
function taskMarkdown(t) {
  const refs = (t.source_refs || []).map((r) => `- ${r.label}${r.url ? ` (${r.publisher || ''}) ${r.url}` : ''}`).join('\n');
  const steps = t.steps.filter((s) => s.ai && s.result).map((s) => `## ${s.title}\n\n${s.quiz
    ? s.quiz.map((q, i) => `${i + 1}. ${q.q}\n${q.options.map((o, j) => `   ${'ABCDEF'[j]}) ${o}`).join('\n')}\n   Answer: ${'ABCDEF'[q.answer]}. ${q.explanation}`).join('\n\n')
    : s.result}`).join('\n\n');
  return `# ${t.title}\n\n_${new Date(t.created_at).toLocaleString()} · model ${t.model || 'default'}_\n\n${steps}\n\n## Sources\n${refs || '- (none)'}\n\n_Generated by Abhify.AI Task Runner._\n`;
}
const STEP_ICON = { done: '✓', running: '…', failed: '!', cancelled: '–', pending: '·' };
async function showTask(id) {
  clearTimeout(tasks.timer);
  let t; try { t = await api(`/tasks/${id}`); } catch (e) { toast(e.message); return; }
  tasks.current = t;
  const running = t.status === 'running' || t.status === 'ready';
  const statusText = { ready: 'Starting…', running: 'Running', completed: 'Completed', failed: 'Stopped: a step failed', cancelled: 'Cancelled', draft: 'Draft' }[t.status];
  const refs = (t.source_refs || []).map((r) => r.url ? `<li><a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.label)}</a> <span class="muted small">${esc(r.publisher || '')}</span></li>` : `<li>${esc(r.label)}</li>`).join('');
  $('#taskView').classList.remove('hidden');
  $('#taskView').innerHTML = `<div class="task-card" data-acc="chat">
    <div class="task-head"><div><b>${esc(t.title)}</b><br><small class="muted">${esc(statusText)} · model ${esc(t.model || 'default')}</small></div>
      <div class="row-tight">${running ? '<button class="btn btn-ghost btn-sm" data-tact="cancel">Cancel</button>' : ''}
      ${t.status === 'failed' || t.status === 'cancelled' ? '<button class="btn btn-primary btn-sm" data-tact="resume">Retry</button>' : ''}
      ${!running && t.steps.some((s) => s.ai && s.result) ? '<button class="btn btn-ghost btn-sm" data-tact="export" title="Download the results as Markdown">Export</button>' : ''}
      ${t.status === 'completed' ? '<button class="btn btn-ghost btn-sm" data-tact="routine" title="Run this task again on a schedule">Repeat as routine</button>' : ''}</div></div>
    <div id="routineForm"></div>
    <div class="meter" role="progressbar" aria-valuenow="${t.progress}" aria-valuemin="0" aria-valuemax="100" aria-label="Task progress"><i style="width:${t.progress}%"></i></div>
    ${t.error ? `<p class="small err">${esc(t.error)}</p>` : ''}
    <ol class="task-steps">${t.steps.map((s) => `<li class="tstep" data-status="${s.status}" data-step="${s.id}">
      <div class="tstep-head"><span class="tdot" aria-hidden="true">${STEP_ICON[s.status] || '·'}</span><b>${esc(s.title)}</b>
        <span class="muted small">${esc(s.status)}</span>
        ${s.status === 'failed' ? '<button class="act" data-tact="retry">Retry this step</button>' : ''}
        ${s.status === 'done' && s.ai ? '<button class="act" data-tact="copy">Copy</button><button class="act" data-tact="save">Save to Knowledge</button>' : ''}</div>
      ${s.error ? `<p class="small err">${esc(s.error)}</p>` : ''}
      ${s.quiz ? renderTaskQuiz(s.quiz) : s.result ? `<div class="tresult">${s.ai ? md(s.result) : esc(s.result)}</div>` : ''}
    </li>`).join('')}</ol>
    ${refs ? `<details class="task-refs" open><summary>Sources</summary><ul>${refs}</ul></details>` : ''}
    <p class="muted small">AI results can be wrong; they are based only on the source shown. Nothing here is added to your memory.</p>
  </div>`;
  if (running) tasks.timer = setTimeout(() => { if (!$('#tasksSheet').classList.contains('hidden')) showTask(id); }, 1000);
  else renderTaskHistory();
}
function renderTaskQuiz(quiz) {
  return `<div class="tquiz"><p class="small muted tq-score" aria-live="polite">Answer each question: ${quiz.length} question${quiz.length === 1 ? '' : 's'}, only from the document.</p>
    ${quiz.map((q, i) => `<div class="tq" data-q="${i}"><p><b>${i + 1}. ${esc(q.q)}</b></p>
    ${q.options.map((o, j) => `<button class="option" data-opt="${j}"><span class="letter">${'ABCDEF'[j]}</span>${esc(o)}</button>`).join('')}
    <div class="tq-fb hidden" data-answer="${q.answer}"><p>${esc(q.explanation)}</p>
      ${q.quote ? `<blockquote>“${esc(q.quote)}”</blockquote><small class="${q.quote_found ? 'muted' : 'err'}">${q.quote_found ? 'Quote found in the source.' : 'This quote was not found in the source: check the answer yourself.'}</small>` : ''}</div></div>`).join('')}</div>`;
}
async function renderTaskHistory() {
  renderRoutines();
  try {
    const { tasks: list, full, limit } = await api('/tasks');
    // 9.7 (C3): say so before the oldest task is dropped
    const fullNote = full ? `<p class="muted small" role="status">The history is full (${limit} tasks). Each new task removes the oldest one; delete tasks you no longer need to keep the others.</p>` : '';
    $('#taskHistory').innerHTML = fullNote + (list.length ? list.slice(0, 12).map((t) => `<div class="list-item" data-tid="${t.id}"><div class="text"><b>${esc(t.title)}</b>
      <div class="meta">${esc(t.status)} · ${new Date(t.created_at).toLocaleString()}</div></div>
      <span class="actions"><button class="mini-btn" data-hact="open" aria-label="Open">↗</button><button class="mini-btn" data-hact="del" aria-label="Delete">✕</button></span></div>`).join('')
      : '<p class="muted small">No tasks yet.</p>');
  } catch { /* shown elsewhere */ }
}
/* ---------- 8.6 routines: a finished task repeated on your schedule while the app is open (backend routines_service) ---------- */
const RT_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const routineOffset = () => -new Date().getTimezoneOffset();
function scheduleText(s) { return s.type === 'weekdays' ? `${s.days.map((d) => RT_DAYS[d]).join(', ')} at ${s.time}` : `Every day at ${s.time}`; }
function routineForm(t) {
  const box = $('#routineForm'); if (!box) return;
  box.innerHTML = `<form class="card prio-form" id="routineNew" aria-label="Repeat as routine">
    <label class="field">Name<input id="rtName" maxlength="60" value="${esc(t.title)}"></label>
    <label class="field">Time<input id="rtTime" type="time" value="08:00" required></label>
    <div class="chips wrap" id="rtDays" role="group" aria-label="Days (none chosen = every day)">${RT_DAYS.map((d, i) => `<button type="button" class="chip" data-day="${i}" aria-pressed="false">${d}</button>`).join('')}</div>
    <p class="muted small">No day chosen = every day. It uses the same source, settings and model as this task, and runs only while Abhify is open. Each run appears in AI tasks.</p>
    <div class="row"><button type="submit" class="btn btn-primary btn-sm">Save routine</button><button type="button" class="btn btn-ghost btn-sm" id="rtCancel">Cancel</button><span class="small err" id="rtErr"></span></div></form>`;
  $('#rtDays').onclick = (e) => { const b = e.target.closest('[data-day]'); if (b) { b.classList.toggle('active'); b.setAttribute('aria-pressed', String(b.classList.contains('active'))); } };
  $('#rtCancel').onclick = () => { box.innerHTML = ''; };
  $('#routineNew').onsubmit = async (e) => {
    e.preventDefault();
    const days = [...$$('#rtDays .chip.active')].map((b) => +b.dataset.day);
    const schedule = days.length ? { type: 'weekdays', days, time: $('#rtTime').value } : { type: 'daily', time: $('#rtTime').value };
    try {
      const r = await api(`/routines?offset=${routineOffset()}`, { method: 'POST', body: { task_id: t.id, name: $('#rtName').value, schedule } });
      box.innerHTML = ''; toast(`Routine saved: ${r.name} · ${scheduleText(r.schedule)}`); renderRoutines();
    } catch (err) { $('#rtErr').textContent = err.message; }
  };
}
async function renderRoutines() {
  const box = $('#routineList'); if (!box) return;
  try {
    const { routines } = await api('/routines');
    box.innerHTML = routines.length ? routines.map((r) => { const last = (r.runs || [])[0];
      return `<div class="list-item" data-rid="${esc(r.id)}"><div class="text"><b>${esc(r.name)}</b>
      <div class="meta">${esc(scheduleText(r.schedule))}${r.enabled ? '' : ' · paused'}${last ? ` · last run ${new Date(last.at).toLocaleString()}${last.error ? ` (failed: ${esc(last.error)})` : ''}` : ' · not run yet'}</div></div>
      <span class="actions">${last?.task_id ? `<button class="mini-btn" data-ract="open" data-task="${esc(last.task_id)}" aria-label="Open the last run">↗</button>` : ''}
      <button class="btn btn-ghost btn-sm" data-ract="run">Run now</button><button class="btn btn-ghost btn-sm" data-ract="toggle" data-on="${r.enabled ? '0' : '1'}">${r.enabled ? 'Pause' : 'Resume'}</button>
      <button class="mini-btn" data-ract="del" aria-label="Delete routine">✕</button></span></div>`; }).join('')
      : '<p class="muted small">No routines yet.</p>';
  } catch { box.innerHTML = ''; }
}
async function routineAct(e) {
  const b = e.target.closest('[data-ract]'), row = e.target.closest('[data-rid]'); if (!b || !row) return;
  const id = row.dataset.rid, a = b.dataset.ract;
  try {
    if (a === 'open') { showTask(b.dataset.task); return; }
    if (a === 'run') { const r = await api(`/routines/${id}/run`, { method: 'POST' }); if (r.run.task_id) showTask(r.run.task_id); else toast(r.run.error || 'The routine could not start.'); }
    if (a === 'toggle') await api(`/routines/${id}?offset=${routineOffset()}`, { method: 'PUT', body: { enabled: b.dataset.on === '1' } });
    if (a === 'del') { if (!confirm('Delete this routine? The AI tasks it already ran stay in AI tasks.')) return; await api(`/routines/${id}`, { method: 'DELETE' }); }
    renderRoutines();
  } catch (err) { toast(err.message); }
}
/* ---------- 8.7 transcribe an audio or video file (Windows app: the local Whisper model; the file isn't kept) ---------- */
let mediaResult = null;
/** "12:40" or "1:02:03", as media-core.js clock() (whole seconds). */
function fmtClock(sec) { const s = Math.max(0, Math.trunc(Number(sec) || 0)), p = (n) => String(n).padStart(2, '0'); return s >= 3600 ? `${Math.trunc(s / 3600)}:${p(Math.trunc((s % 3600) / 60))}:${p(s % 60)}` : `${p(Math.trunc(s / 60))}:${p(s % 60)}`; }
async function transcribeMedia(file) {
  const out = $('#mediaOut'); if (!file) return;
  out.innerHTML = stateHtml('loading', `Transcribing "${file.name}" on this computer…`, 'Long recordings take a while: about a minute of work per 5–10 minutes of audio on a typical CPU.');
  const form = new FormData(); form.append('file', file, file.name);
  if ($('#mediaLang')?.value) form.append('language', $('#mediaLang').value);                         // 9.9: language choice
  if ($('#mediaScenes')?.checked) { form.append('scenes', 'true'); if ($('#mediaDescribe')?.checked) form.append('describe', 'true'); }   // 9.9 (D9)
  try {
    const r = await api('/media/transcribe', { method: 'POST', form, timeout: 3600000 });
    mediaResult = r;
    out.innerHTML = `<div class="card"><p class="small"><b>${esc(r.name)}</b> · ${r.segments.length} part${r.segments.length === 1 ? '' : 's'} · language ${esc(r.language || 'unknown')}</p>
      ${r.text ? `<pre class="media-text">${esc(r.markdown.split('\n').slice(4).join('\n').slice(0, 4000))}${r.markdown.length > 4000 ? '\n…' : ''}</pre>` : '<p class="small muted">No speech was recognised in this file.</p>'}
      ${(r.scenes || []).length ? `<p class="small"><b>${r.scenes.length} scene${r.scenes.length === 1 ? '' : 's'}:</b> ${r.scenes.slice(0, 12).map((x) => `${esc(fmtClock(x.start))}${x.text ? ` ${esc(x.text)}` : ''}`).join(' · ')}${r.scenes.length > 12 ? ' …' : ''}</p>` : ''}${r.scene_note ? `<p class="muted small">${esc(r.scene_note)}</p>` : ''}
      ${r.text ? `<div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-media="keep">Save to Transcripts</button><button type="button" class="btn btn-ghost btn-sm" data-media="ask">Ask Abhi about it</button><button type="button" class="btn btn-ghost btn-sm" data-media="copy">Copy</button>
        <button type="button" class="btn btn-ghost btn-sm" data-media="download">Download .md</button><button type="button" class="btn btn-ghost btn-sm" data-media="save">Save to Knowledge</button></div>` : ''}
      <p class="muted small">Speech recognition can mishear names and numbers: check anything important against the recording.</p></div>`;
  } catch (e) {
    mediaResult = null;
    out.innerHTML = e.status === 409 ? stateHtml('error', 'The speech model isn\'t installed yet', `${e.message}`) : stateHtml('error', "Couldn't transcribe this file", e.message === 'offline' ? 'This needs the Abhify.AI app on this computer.' : e.message);
  }
}
async function mediaAct(e) {
  const a = e.target.closest('[data-media]')?.dataset.media, r = mediaResult; if (!a || !r) return;
  const base = r.name.replace(/\.[^.]+$/, '').slice(0, 80) || 'recording';
  if (a === 'copy') { await navigator.clipboard?.writeText(r.markdown); toast('Copied'); }
  if (a === 'keep') { const s = await (await mediaUi()).saveResult(r); if (s) { e.target.closest('[data-media]').disabled = true; e.target.closest('[data-media]').textContent = 'Saved ✓'; } }   // 9.9 dev.3
  if (a === 'download') {
    const url = URL.createObjectURL(new Blob([r.markdown], { type: 'text/markdown' }));
    Object.assign(document.createElement('a'), { href: url, download: `${base} (transcript).md` }).click(); setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
  if (a === 'save') {
    if (!confirm('Save this transcript to Knowledge? It becomes a note the chat can answer from (not your personal memory).')) return;
    const form = new FormData(); form.append('file', new Blob([r.markdown], { type: 'text/markdown' }), `${base} (transcript).md`);
    try { await api('/knowledge/upload', { method: 'POST', form, timeout: 120000 }); toast('Saved to Knowledge'); } catch (err) { toast(err.message); }
  }
  if (a === 'ask') {
    closeSheet('knowledgeSheet'); newChat(); switchTab('chat');
    const box = $('#chatText');
    box.value = `Summarize this transcript of "${r.name}" and list the key points and any action items:\n\n${r.text.slice(0, 12000)}`;
    window.abhifyMediaText = { kind: 'transcript', text: r.text.slice(0, 12000) };   // 10.4.0-dev.2 (H3): private, kept on this computer
    box.dispatchEvent(new Event('input')); box.focus();
  }
}
function bindTasks() {
  $('#openTasks').addEventListener('click', openTasks);
  $('#tasksClose').addEventListener('click', () => closeSheet('tasksSheet'));
  $('#taskTemplates').addEventListener('click', (e) => { const b = e.target.closest('[data-tpl]'); if (b) pickTemplate(b.dataset.tpl); });
  $('#taskSrcKinds').addEventListener('click', (e) => { const b = e.target.closest('[data-kind]'); if (b) pickSourceKind(b.dataset.kind); });
  $('#taskNews').addEventListener('click', (e) => e.target.closest('.chip')?.classList.toggle('active'));
  $('#taskStart').addEventListener('click', startTask);
  $('#routineList').addEventListener('click', routineAct);
  if (PLATFORM === 'web') $('#mediaBox')?.remove();                    // 8.7: needs the Windows app's speech model
  else {
    $('#mediaFile')?.addEventListener('change', (e) => { transcribeMedia(e.target.files[0]); e.target.value = ''; });
    $('#mediaOut')?.addEventListener('click', mediaAct);
    $('#mediaOpenLib')?.addEventListener('click', () => openTranscripts());
    $('#mediaScenes')?.addEventListener('change', (e) => { $('#mediaDescribe').disabled = !e.target.checked; if (!e.target.checked) $('#mediaDescribe').checked = false; });
  }
  $('#taskHistory').addEventListener('click', async (e) => {
    const row = e.target.closest('[data-tid]'); if (!row) return;
    if (e.target.closest('[data-hact=del]')) { if (confirm('Delete this task from the history? (Anything you saved to Knowledge stays.)')) { await api(`/tasks/${row.dataset.tid}?confirm=true`, { method: 'DELETE' }); renderTaskHistory(); } }
    else showTask(row.dataset.tid);
  });
  $('#taskView').addEventListener('click', async (e) => {
    const t = tasks.current; if (!t) return;
    const opt = e.target.closest('[data-opt]');
    if (opt) {                                                          // quiz: answer once, then show explanation and quote
      const q = opt.closest('.tq'), fb = q.querySelector('.tq-fb'), right = +fb.dataset.answer;
      if (!fb.classList.contains('hidden')) return;
      q.querySelectorAll('[data-opt]').forEach((b) => { b.disabled = true; if (+b.dataset.opt === right) b.classList.add('correct'); });
      if (+opt.dataset.opt !== right) opt.classList.add('wrong');
      fb.classList.remove('hidden');
      const box = q.closest('.tquiz'), all = box.querySelectorAll('.tq').length, done = box.querySelectorAll('.tq-fb:not(.hidden)').length;
      const ok = box.querySelectorAll('.option.correct').length - box.querySelectorAll('.tq:has(.option.wrong)').length;
      box.querySelector('.tq-score').textContent = done === all ? `Result: ${ok} of ${all} correct (${Math.round(100 * ok / all)}%).` : `${ok} of ${done} correct so far · ${all - done} to go`;
      recordProgress({ kind: 'mcq', category: 'Document quiz', correct: +opt.dataset.opt === right, item: q.querySelector('b').textContent.slice(0, 200) });
      return;
    }
    const a = e.target.closest('[data-tact]')?.dataset.tact; if (!a) return;
    const step = e.target.closest('[data-step]')?.dataset.step;
    try {
      if (a === 'cancel') await api(`/tasks/${t.id}/cancel`, { method: 'POST' });
      if (a === 'resume') await api(`/tasks/${t.id}/run`, { method: 'POST' });
      if (a === 'retry') await api(`/tasks/${t.id}/retry/${step}`, { method: 'POST' });
      if (a === 'copy') { await navigator.clipboard?.writeText(t.steps.find((s) => s.id === step).result); toast('Copied'); return; }
      if (a === 'export') {
        const url = URL.createObjectURL(new Blob([taskMarkdown(t)], { type: 'text/markdown' }));
        Object.assign(document.createElement('a'), { href: url, download: `${t.title.replace(/[^\w -]+/g, '').trim().slice(0, 50) || 'task'}.md` }).click();
        setTimeout(() => URL.revokeObjectURL(url), 2000); return;
      }
      if (a === 'routine') { routineForm(t); return; }
      if (a === 'save') {
        if (!confirm('Save this result to Knowledge? It becomes a note in your knowledge folder index (not your personal memory).')) return;
        const r = await api(`/tasks/${t.id}/save`, { method: 'POST', body: { step, confirm: true } });
        toast(r.duplicate ? 'Already in Knowledge' : `Saved to Knowledge as ${r.filename}`); return;
      }
      showTask(t.id);
    } catch (err) { toast(err.message); }
  });
}

/* ---------- 7i. COMMAND PALETTE (dev.8) ----------
   Ctrl+K / Cmd+K anywhere: pages, commands, models (the real /models list), news categories, news search, a question
   for the AI, and past conversations whose title matches (from /conversations). Nothing runs until you choose it. */
let palItems = [], palSel = 0, palConvs = null, palProjects = [], palTasks = [];
/* 10.0 dev.2: the one list of pages (destinations.json, the same on all three platforms). The palette lists every page from
   it, so labels can't drift; a page is found by its label or the words people use for it ("agenda" finds Calendar). */
let PAGES = [];
const PAGE_WORDS = new Map();
fetch('./destinations.json').then((r) => r.json()).then((d) => { PAGES = d.destinations || []; }).catch(() => { /* the palette keeps its commands */ });
function pageKey(d) { return PLATFORM === 'web' ? d.web : d.windows; }
function pageCommands() {
  const seen = new Set();
  return PAGES.filter((d) => { const k = pageKey(d); if (!k || !LAUNCH[k] || seen.has(d.label)) return false; seen.add(d.label); return true; })
    .map((d) => { PAGE_WORDS.set(d.label, (d.words || []).join(' ')); return [d.label, 'Open', () => LAUNCH[pageKey(d)]()]; });
}
function palCommands(q) {
  const go = (t) => () => switchTab(t), click = (id) => () => $('#' + id)?.click();
  // 10.0 dev.2: every page comes from destinations.json (one list on all three platforms); below are only commands and
  // deep links that aren't pages of their own
  const base = [
    ...pageCommands(),
    ['More', 'Go to', go('more')], ['New chat', 'Command', () => { newChat(); switchTab('chat'); }],
    ['Weekly learning report', 'Open', () => openSkills('week')], ['Saved jobs', 'Open', () => openSkills('jobs')],
    ['Agent approvals', 'Open', () => openWorkspace('approvals')],
    ...(PLATFORM === 'web' ? [] : [['Transcribe audio or video', 'Open', () => { $('#openKnowledge').click(); setTimeout(() => $('#mediaBox')?.scrollIntoView({ block: 'center' }), 300); }], ['Routines (repeat an AI task on a schedule)', 'Open', () => openTasks().then(() => $('#routineList')?.scrollIntoView({ block: 'center' }))]]),
    ['Open the Abhify navigation', 'Command', () => openLauncher($('#brandLauncher').offsetParent ? $('#brandLauncher') : $('#brandLauncherMobile'))],
    ...tasks.templates.map((t) => [`New task: ${t.title}`, 'Task', () => openTasks().then(() => pickTemplate(t.id))]), ['News sources', 'Open', () => { switchTab('news'); newsSources(); }],
    ['Customize Home', 'Command', () => openHomeLayout()], ['Switch theme (system → light → dark)', 'Command', click('themeBtn')],
    ['Collapse or expand the sidebar', 'Command', click('sideCollapse')],
    ...state.models.list.map((m) => [`Use ${m.name} in this chat`, 'Model', () => { switchTab('chat'); pickChatModel(m.name); }]),
    ...news.cats.map((c) => [`News: ${c.label}`, 'News', () => { switchTab('news'); newsOpen(c.id); }]),
  ];
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const hit = (t) => words.every((w) => t.toLowerCase().includes(w));
  const out = base.filter(([t, k]) => !words.length || hit(`${t} ${k} ${PAGE_WORDS.get(t) || ''}`));   // 10.0: a page also matches its words
  // local matches: skipped when the grouped search already lists them, or when a type filter excludes their type
  const found = new Set(palSearch && palSearch.q === q.trim() ? palSearch.groups.flatMap((g) => g.results.map((r) => `${r.type_key}:${r.ref}`)) : []);
  const keep = (key, id) => !found.has(`${key}:${id}`) && (!palFilter.type || palFilter.type === key);
  if (palConvs && words.length) out.push(...palConvs.filter((c) => keep('conversation', c.id) && hit(c.title)).slice(0, 5).map((c) => [c.title, 'Conversation', () => openConversation(c.id)]));
  if (words.length) {
    out.push(...palProjects.filter((p) => keep('project', p.id) && hit(`${p.name} ${p.documents.join(' ')}`)).slice(0, 5).map((p) => [p.name, p.archived ? 'Project (archived)' : 'Project', async () => { await openProjects(); showProject(p.id); }]));
    out.push(...palTasks.filter((t) => keep('task', t.id) && hit(`${t.title} ${t.source?.name || ''}`)).slice(0, 5).map((t) => [`${t.title}${t.source?.name ? ` · ${t.source.name}` : ''}`, `AI task (${t.status})`, async () => { await openTasks(); showTask(t.id); }]));
  }
  // next build / 5.6: universal search results, grouped by type with counts (memories only when memory is on)
  if (words.length) out.push(...palSearchItems(q));
  else out.unshift(...(palConvs || []).slice(0, 5).map((c) => [c.title, 'Recent chat', () => openConversation(c.id)]),   // 8.2: recent items first
    ...palProjects.filter((p) => !p.archived).slice(0, 3).map((p) => [p.name, 'Recent project', async () => { await openProjects(); showProject(p.id); }]),
    ...palRecentItems());
  if (q.trim()) {
    out.push([`Search news for "${q.trim()}"`, 'News search', () => { switchTab('news'); $('#newsQ').value = q.trim(); newsSearch(q.trim()); }]);
    out.push([`Ask the AI: "${q.trim()}"`, 'Chat', () => sendChat(q.trim())]);
  }
  return out.slice(0, 40);
}
function renderPalette() {
  palItems = palCommands($('#palQ').value); palSel = Math.min(palSel, Math.max(0, palItems.length - 1));
  $('#palList').innerHTML = (palListHtml(palItems, palSel) + palSearchEmptyHtml($('#palQ').value)) || '<li class="muted small">Nothing matches.</li>';
  $('#palQ').setAttribute('aria-activedescendant', palItems.length ? `pal${palSel}` : '');
  $(`#pal${palSel}`)?.scrollIntoView({ block: 'nearest' });
}
async function openPalette(q = '') {
  palSel = 0; $('#palQ').value = typeof q === 'string' ? q : ''; openSheet('palette'); renderPalette(); $('#palQ').focus();
  if ($('#palQ').value) schedulePalSearch();
  if (palConvs === null && state.apiBase !== null && !state.remote && state.engine !== 'device') {
    try { palConvs = (await api('/conversations?limit=200', { timeout: 6000 })).conversations || []; } catch { palConvs = []; }   // 10.1 (E1)
  }
  // projects and AI tasks are searchable too (read each time the palette opens; local data only)
  if (state.apiBase !== null && !state.remote && state.engine !== 'device') {
    try { palProjects = (await api('/projects', { timeout: 6000 })).projects || []; } catch { palProjects = []; }
    try { palTasks = (await api('/tasks', { timeout: 6000 })).tasks || []; } catch { palTasks = []; }
    renderPalette();
  }
}
function runPalette(i) { const it = palItems[i]; if (!it) return; closeSheet('palette'); it[2](); }
function bindPalette() {
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); $('#palette').classList.contains('hidden') ? openPalette() : closeSheet('palette'); }
  });
  $('#paletteBtn').addEventListener('click', () => openPalette());
  $('#palQ').addEventListener('input', () => { palSel = 0; renderPalette(); schedulePalSearch(); });
  $('#palQ').addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); palSel = Math.min(palSel + 1, palItems.length - 1); renderPalette(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); palSel = Math.max(palSel - 1, 0); renderPalette(); }
    else if (e.key === 'Enter') { e.preventDefault(); runPalette(palSel); }
    else if (e.key === 'Escape') { e.preventDefault(); closeSheet('palette'); }
  });
  $('#palList').addEventListener('click', (e) => { const li = e.target.closest('[data-i]'); if (li) runPalette(+li.dataset.i); });
  $('#palette').addEventListener('click', (e) => { if (e.target.id === 'palette') closeSheet('palette'); });
  bindPalFilters();
}

/* ---------- 7j. HOME LAYOUT (dev.8): show/hide/reorder cards, kept in this browser ---------- */
const HOME_CARDS = [['homeContinue', 'Continue working'], ['homeToday', 'Today'], ['homeProjects', 'Active projects'], ['homeStatus', 'AI on this computer'],
  ['homeNewsCard', 'AI news'], ['homeQuiz', 'Quiz'], ['homeKnowledge', 'Your documents'], ['homeInterview', 'Interview practice']];
/* 8.2 first-run tour: three short cards (the orb, Today, the model chip), shown once per browser and never over another
   sheet. Skip or Done closes it for good; nothing else changes. */
const TOUR_KEY = 'abhify_tour_v1';
const TOUR = [
  ['The orb is Abhi', 'It shows what Abhi is doing: calm when ready, faster while thinking, green while listening. Tap the mic or say the wake phrase to talk.'],
  ['Today with Abhi', 'Your agenda, focus time, goals and habits for today sit on Home. Customize Home lets you hide sections and pin any page as a shortcut.'],
  ['Choose your AI', 'The model chip above the message box shows which AI answers. Tap it, or just type "change the model", to pick another one.'],
];
function maybeShowTour() {
  if (store.get(TOUR_KEY) || $('.sheet-backdrop:not(.hidden)') || !$('#tab-home')) return;
  if (navigator.webdriver || /HeadlessChrome/.test(navigator.userAgent)) return;    // automated test browsers: never cover the page
  let step = 0;
  const box = document.createElement('div');
  box.className = 'sheet-backdrop'; box.id = 'tourSheet';
  const draw = () => {
    const [t, d] = TOUR[step];
    box.innerHTML = `<div class="sheet glass tour" role="dialog" aria-modal="true" aria-labelledby="tourTitle">
      <p class="eyebrow">${step + 1} of ${TOUR.length}</p><h2 id="tourTitle">${esc(t)}</h2><p class="muted">${esc(d)}</p>
      <div class="row end"><button class="btn btn-ghost" data-tour="skip">Skip</button>
      <button class="btn btn-primary" data-tour="next">${step === TOUR.length - 1 ? 'Done' : 'Next'}</button></div></div>`;
    box.querySelector('[data-tour="next"]').focus();
  };
  const close = () => { store.set(TOUR_KEY, '1'); box.remove(); };
  box.addEventListener('click', (e) => {
    const b = e.target.closest('[data-tour]'); if (!b) return;
    if (b.dataset.tour === 'skip' || step === TOUR.length - 1) close(); else { step++; draw(); }
  });
  box.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
  document.body.appendChild(box); draw();
}
window.maybeShowTour = maybeShowTour;

/* 8.2.1 backup checkpoint: the first time the app opens after an update, say which backup the installer made before it
   (the "pre-upgrade" backup in System & data), so nobody wonders whether their data is safe. Windows app only; once per version. */
async function updateCheckpoint() {
  if (PLATFORM === 'web' || state.remote || !state.health?.version) return;
  const v = state.health.version, seen = store.get('abhify_seen_version');
  store.set('abhify_seen_version', v);
  if (!seen || seen === v) return;                                   // first run, or no update since last time
  let note = '';
  try {
    const pre = ((await api('/backup', { timeout: 8000 })).backups || []).find((b) => /pre-upgrade/i.test(b.name || ''));
    if (pre) note = ` Your data was backed up first (${pre.created}). Backups: More → System & data.`;
  } catch { /* the list is optional */ }
  toast(`Updated to Abhify.AI ${v}.${note}`, 12000);
}

// 8.2: whole Home sections can be hidden too, and the cards that only repeated a shortcut (Quiz, Your documents, Interview
// practice) start hidden for a calmer Home. Everything can be shown again here; a saved layout is always kept as it is.
const HOME_SECTIONS = [['homeShortcuts', 'Shortcuts'], ['homeHub', 'Today with Abhi'], ['homeReview', 'Your review'], ['homeDash', 'Cards'], ['homeBriefing', 'Your briefing']];   // 10.0 dev.2: + review
const HOME_DEFAULT_HIDDEN = ['homeQuiz', 'homeKnowledge', 'homeInterview'];
function homeLayout() {
  const saved = store.json('abhify_home_layout', null);
  const order = saved?.order?.filter((id) => HOME_CARDS.some(([c]) => c === id)) || [];
  HOME_CARDS.forEach(([id]) => { if (!order.includes(id)) order.push(id); });
  return { order, hidden: saved ? (saved.hidden || []) : HOME_DEFAULT_HIDDEN.slice(), sections: saved?.sections || [] };
}
function applyHomeLayout() {
  const l = homeLayout();
  l.order.forEach((id, i) => { const el = $('#' + id); if (el) { el.style.order = String(i + 1); el.classList.toggle('hidden', l.hidden.includes(id)); } });
  HOME_SECTIONS.forEach(([id]) => $('#' + id)?.classList.toggle('user-hidden', l.sections.includes(id)));
}
async function openHomeLayout() {
  const l = homeLayout();
  let pinned = [], choices = [];
  try { osModule ??= await import('./os-ui.js'); pinned = osModule.pinnedShortcuts(); choices = osModule.SHORTCUT_CHOICES; } catch { /* shortcuts unavailable */ }
  $('#homeLayoutList').innerHTML = `<h3 class="set-h">Sections</h3>` + HOME_SECTIONS.map(([id, label]) => `<div class="list-item" data-section="${id}">
      <label class="text"><input type="checkbox" ${l.sections.includes(id) ? '' : 'checked'} data-sec> ${esc(label)}</label></div>`).join('')
    + (choices.length ? `<h3 class="set-h">Shortcuts <span class="muted small">(pin any page to Home)</span></h3><div class="row-tight sc-pick">` + choices.map(([k, label]) =>
      `<label class="chip"><input type="checkbox" ${pinned.includes(k) ? 'checked' : ''} data-pin="${k}"> ${esc(label)}</label>`).join('') + '</div>' : '')
    + `<h3 class="set-h">Cards</h3>` + l.order.map((id, i) => `<div class="list-item" data-card="${id}">
      <label class="text"><input type="checkbox" ${l.hidden.includes(id) ? '' : 'checked'} data-show> ${esc(HOME_CARDS.find(([c]) => c === id)[1])}</label>
      <span class="actions"><button class="mini-btn" data-move="-1" aria-label="Move up" ${i === 0 ? 'disabled' : ''}>↑</button>
      <button class="mini-btn" data-move="1" aria-label="Move down" ${i === l.order.length - 1 ? 'disabled' : ''}>↓</button></span></div>`).join('');
  openSheet('homeLayoutSheet');
}
function bindHomeLayout() {
  $('#homeCustomize').addEventListener('click', openHomeLayout);
  $('#homeLayoutDone').addEventListener('click', () => closeSheet('homeLayoutSheet'));
  $('#homeLayoutReset').addEventListener('click', () => { store.set('abhify_home_layout', ''); store.set('abhify_home_shortcuts', ''); applyHomeLayout(); osModule?.renderShortcuts(true); openHomeLayout(); });
  $('#homeLayoutList').addEventListener('change', (e) => {                       // 8.2: sections and pinned shortcuts
    if (e.target.matches('[data-sec]')) {
      const l = homeLayout(), id = e.target.closest('[data-section]').dataset.section;
      l.sections = e.target.checked ? l.sections.filter((x) => x !== id) : [...l.sections, id];
      store.setJson('abhify_home_layout', l); applyHomeLayout();
    }
    if (e.target.matches('[data-pin]') && osModule) {
      const keys = [...$('#homeLayoutList').querySelectorAll('[data-pin]:checked')].map((x) => x.dataset.pin);
      osModule.setPinnedShortcuts(keys.length ? keys : osModule.DEFAULT_SHORTCUTS);
    }
  });
  $('#homeLayoutList').addEventListener('click', (e) => {
    const row = e.target.closest('[data-card]'); if (!row) return; const l = homeLayout(), id = row.dataset.card;
    if (e.target.matches('[data-show]')) l.hidden = e.target.checked ? l.hidden.filter((x) => x !== id) : [...l.hidden, id];
    const mv = e.target.closest('[data-move]');
    if (mv) { const i = l.order.indexOf(id), j = i + +mv.dataset.move; [l.order[i], l.order[j]] = [l.order[j], l.order[i]]; }
    store.setJson('abhify_home_layout', l); applyHomeLayout(); if (mv) openHomeLayout();
  });
  applyHomeLayout();
}

/* ---------- 7e. HOME (dev.8) ----------
   A bento of real things to continue. Every card reads data the app already has: the last conversation (/conversations),
   the local quiz score, the cached news, the knowledge-folder count (/health), the AI status and default model.
   Nothing is a sample; empty cards say what to do next. */
function greeting(d = new Date()) { const h = d.getHours(); return h < 5 ? 'Good evening' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; }
function agoText(ts) {
  const t = Date.parse(String(ts).replace(' ', 'T') + (/[zZ+]/.test(ts) ? '' : 'Z'));
  if (!t) return '';
  const m = Math.round((Date.now() - t) / 60000);
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
}
/** 5.6 Home: an AI dashboard of real records only (conversations, plan, projects, health, news cache, quiz score). */
function homeRecentHtml(conversations) {
  if (!conversations || !conversations.length) return stateHtml('empty', 'No chats yet', 'Ask something above to start.', true);
  return conversations.slice(0, 3).map((c) => `<button type="button" class="row-item" data-thread="${esc(c.id)}"><span class="ri-dot" aria-hidden="true"></span>
    <span class="ri-main"><b>${esc(c.title)}</b><small>${esc(`${c.messages} messages · ${agoText(c.updated_at)}`)}</small></span></button>`).join('');
}
function homeProjectsHtml(list) {
  const active = (list || []).filter((p) => !p.archived).slice(0, 3);
  if (!active.length) return stateHtml('empty', 'No projects yet', 'A project keeps its own instructions, documents and chats.', true);
  return active.map((p) => {
    const st = p.status || {}, next = (st.next || [])[0];
    const line = st.current || (next ? `Next: ${next}` : `${(p.documents || []).length} documents`);
    return `<button type="button" class="row-item" data-project="${esc(p.id)}"><span class="ri-dot" aria-hidden="true"></span>
      <span class="ri-main"><b>${esc(p.name)}</b><small>${esc(line)}</small></span></button>`;
  }).join('');
}
function homeStatusHtml(h, models) {
  if (!h) return '';
  const ok = (b) => `<span class="dot ${b ? 'on' : 'off'}" aria-hidden="true"></span>`;
  const cell = (k, v, good) => `<div><span class="k">${esc(k)}</span><span class="v">${good == null ? '' : ok(good)}${esc(v)}</span></div>`;
  return cell('Chat model', models.def || h.llm_model || '—', h.llm_ready) + cell('Embeddings', h.embed_model || '—', h.embed_ready)
    + cell('Knowledge', h.knowledge_chunks != null ? `${h.knowledge_chunks} sections` : 'not connected', h.knowledge_chunks > 0 ? true : null)
    + cell('Internet', h.internet ? 'available' : 'offline', !!h.internet);
}
/* 10.2 (P1): Home loads its cards once and then at most once a minute on its own (a revisit or a connection check within a
   minute shows what is there and updates only the status parts). renderHome() itself still reloads at once: it is what an
   action that changes a card calls (Abhi actions, Undo, the hub sheet, a new name). Overlapping loads are merged: a load
   asked for while one runs waits for it and, if forced, runs once more after it. */
const HOME_TTL = 60000;
const homeLoad = { at: 0, running: null, again: false, count: 0 };
// the Web app's Home reads this browser's own records (no requests), so it is simply drawn again on each visit, as before
const homeLocalOnly = () => PLATFORM === 'web' || state.engine === 'device' || state.apiBase === null;
function refreshHome(force = false) {
  if (!$('#tab-home')) return Promise.resolve();
  if (homeLoad.running) { if (force) homeLoad.again = true; return homeLoad.running; }
  if (!force && !homeLocalOnly() && homeLoad.at > dataChangedAt && Date.now() - homeLoad.at < HOME_TTL) { renderHomeStatus(); return Promise.resolve(); }
  homeLoad.running = (async () => {
    const t0 = performance.now(), started = Date.now();
    try {
      await renderHomeNow(); homeLoad.at = started; homeLoad.count++; perfMark('home', performance.now() - t0);
      if (homeLoad.count === 1) homeSettle();                            // 10.4 (P3)
      // 10.2 (P5): start-up = from opening the window until Home first showed its cards (performance.now() starts at 0)
      if (!PERF.started && (homeLocalOnly() || state.online)) { PERF.started = true; perfMark('startup', performance.now()); }
    }
    finally { homeLoad.running = null; }
    if (homeLoad.again) { homeLoad.again = false; await refreshHome(true); }
  })();
  return homeLoad.running;
}
function renderHome() { return refreshHome(true); }
/* 10.4 (P3) Home keeps its shape while it loads. The sections that fill in after start-up (shortcuts, Today with Abhi, the
   review, the cards' lists, the briefing) used to start empty and push everything below them down (layout shift 0.2-0.7 at
   600 px and wider). Home now reserves the height each section had the last time at this width (heights only, never
   content: nothing private is copied into browser storage) with a still placeholder, and lets go once the real content
   is in. A first start (nothing remembered yet) behaves as before. */
const HOME_SHAPE_LS = 'abhify_home_shape_v1';
const HOME_SHAPE_IDS = ['offlineBanner','homeShortcuts','homeHub','homeReview','homeRecent','planOut','homeProjectsList','homeNews','briefingOut'];   // keep in step with index.html
/** The element whose content replaces the placeholder: the banner's text, or the section itself. */
const homeShapeBox = (id) => (id === 'offlineBanner' ? document.getElementById('offlineText') : document.getElementById(id));
const homeShape = { reserved: false, settled: false };
/** Pure: the width band heights are remembered for (40 px steps of the Home page's width). */
function homeShapeBand(width) { return String(Math.round(Math.max(0, Number(width) || 0) / 40)); }
function homeReserve() {
  const home = $('#tab-home'); if (!home || homeShape.reserved) return;
  homeShape.reserved = true;
  if (document.documentElement.dataset.homeReserved) return;          // index.html already did it before the first paint
  const saved = store.json(HOME_SHAPE_LS, {})[homeShapeBand(home.clientWidth || innerWidth)];
  if (!saved) return;
  for (const id of HOME_SHAPE_IDS) {
    const el = document.getElementById(id), h = Number(saved[id]) || 0;
    if (!el || h < 8 || el.classList.contains('user-hidden') || el.closest('.user-hidden')) continue;
    el.style.minHeight = `${Math.min(h, 1600)}px`; el.dataset.reserved = '1'; el.setAttribute('aria-busy', 'true');
    if (el.classList.contains('hidden')) { el.classList.remove('hidden'); el.dataset.wasHidden = '1'; }
    const box = homeShapeBox(id);
    if (box && (id === 'offlineBanner' || !box.textContent.trim())) box.innerHTML = '<div class="home-skel" aria-hidden="true"><span class="skel-line"></span><span class="skel-line short"></span></div>';
  }
}
/** After Home's first load: let go of the reserved space and remember each section's real height for next time. */
async function homeSettle() {
  if (homeShape.settled) return; homeShape.settled = true;
  const home = $('#tab-home'); if (!home) return;
  const until = Date.now() + 4000;                                    // sections that finish a little later (the review)
  while (Date.now() < until && HOME_SHAPE_IDS.some((id) => homeShapeBox(id)?.querySelector(':scope > .home-skel'))) await new Promise((r) => setTimeout(r, 150));
  const heights = {};
  for (const id of HOME_SHAPE_IDS) {
    const el = document.getElementById(id); if (!el) continue;
    if (el.dataset.reserved) {
      el.style.minHeight = ''; delete el.dataset.reserved; el.removeAttribute('aria-busy');
      const box = homeShapeBox(id);
      if (box?.querySelector(':scope > .home-skel')) { box.innerHTML = ''; if (el.dataset.wasHidden) el.classList.add('hidden'); }   // nothing came: as before
      delete el.dataset.wasHidden;
    }
    heights[id] = el.classList.contains('hidden') || el.classList.contains('user-hidden') ? 0 : Math.round(el.getBoundingClientRect().height);
  }
  if (!home.clientWidth) return;                                     // Home wasn't on screen: nothing true to remember
  const all = store.json(HOME_SHAPE_LS, {}); all[homeShapeBand(home.clientWidth)] = heights;
  const keys = Object.keys(all); if (keys.length > 16) delete all[keys[0]];
  store.set(HOME_SHAPE_LS, JSON.stringify(all));
}
/** Sets innerHTML only when the markup changed, so an unchanged card keeps its nodes (focus, open menus, scroll). */
function putHtml(el, html) { if (!el || el._html === html) return; el.innerHTML = html; el._html = html; }
/** The parts of Home that need no request: greeting, date, the status card, counts and saved headlines. */
function renderHomeStatus() {
  if (!$('#tab-home')) return;
  const n = displayName();
  $('#homeGreet').textContent = n ? `${greeting()}, ${n}` : greeting();
  $('#homeDate').textContent = new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  const p = state.progress;
  $('#homeQuizScore').textContent = `${p.mcq_correct || 0} / ${p.mcq_total || 0} correct`;
  $('#homeQuizMeta').textContent = p.streak_days > 1 ? `${p.streak_days}-day streak · start a new round` : 'Start a round of multiple-choice questions';
  $('#homeInterviewCount').textContent = state.questions.length ? `${state.questions.length} saved question${state.questions.length === 1 ? '' : 's'}` : 'Questions with model answers';
  const cached = store.json(LS.news, null);
  const items = (news.result && news.result.articles && news.result.articles.length) ? news.result.articles : (cached && cached.items) || [];
  putHtml($('#homeNews'), items.length ? items.slice(0, 3).map((x) => `<li>${esc(x.title)}</li>`).join('')
    : '<li class="muted">No saved headlines yet. Open News to load them.</li>');
  const h = state.health;
  $('#homeKnowledgeCount').textContent = h && h.knowledge_chunks != null ? `${h.knowledge_chunks} indexed sections` : 'Not connected';
  $('#homeStatusText').textContent = state.engine === 'device' ? 'Runs in this browser' : $('#statusText').textContent;
  putHtml($('#homeStatusGrid'), state.engine === 'device' ? '' : homeStatusHtml(h, state.models));
  $('#homeStatusModel').textContent = state.engine === 'device' ? 'Abhify Lite' : (h ? '' : 'Start the Abhify.AI app on your computer to see its models.');
  $('#homeModel').textContent = state.engine === 'device' ? 'Starts a new chat in this browser.' : `Starts a new chat${state.models.def ? ` with ${state.models.def}` : ''} · runs on this computer.`;
}
/** Everything on Home, cards included (call refreshHome / renderHome rather than this). */
async function renderHomeNow() {
  if (!$('#tab-home')) return;
  renderHomeStatus();
  const side = [renderHub(), renderHome80()];                          // 7.5 Today with Abhi; 8.0 shortcuts + model recommendation
  if (state.engine !== 'device' && state.apiBase !== null && !state.remote) {
    // the cards' requests run side by side (they used to wait for one another)
    const [conv, proj] = await Promise.allSettled([api('/conversations'), api('/projects?archived=false', { timeout: 8000 })]);
    if (conv.status === 'fulfilled') {
      const conversations = (conv.value.conversations || []).filter((c) => c.messages !== 0);   // 6.1: a chat stopped before its first answer is empty
      putHtml($('#homeRecent'), homeRecentHtml(conversations));
      $('#homeContinue').dataset.thread = conversations[0] ? conversations[0].id : '';
    } else putHtml($('#homeRecent'), failState(conv.reason, 'Your chats', true));          // 10.4 (P5): offline or an error, never "empty"
    putHtml($('#homeProjectsList'), proj.status === 'fulfilled' ? homeProjectsHtml(proj.value.projects) : failState(proj.reason, 'Projects', true));
    await Promise.allSettled([renderPlan(), renderHomeSuggestions(), renderBriefing(), ...side]);
  } else {
    const note = state.engine === 'device' ? 'Available with the Abhify.AI app on your computer.' : 'Connect to the Abhify.AI app on your computer.';
    // 10.4 (P5): on-device mode says "on your computer only" (unavailable here); no connection says offline
    const kind = state.engine === 'device' ? 'unavailable' : 'offline', title = state.engine === 'device' ? 'On your computer only' : 'Not available offline';
    ['#homeRecent', '#homeProjectsList', '#planOut'].forEach((id) => putHtml($(id), stateHtml(kind, title, note, true)));
    if (PLATFORM === 'web') renderWebBriefing();                          // 7.5: the Web app's own briefing from this browser's records
    else $('#briefingOut').innerHTML = stateHtml(kind, title, note, true);
    await Promise.allSettled(side);
  }
}
/* ---------- next build: Study → Discover, More, News language, briefing, universal search ---------- */
async function discoverSearch(topic) {
  const out = $('#discoverOut'); if (!topic || topic.length < 2) return;
  out.innerHTML = skeleton(2);
  let d; try { d = await api(`/discover?q=${encodeURIComponent(topic)}&free_only=${$('#discoverFree').checked}`, { timeout: 30000 }); }
  catch (e) { out.innerHTML = stateHtml('error', "Couldn't search the course sources", e.message === 'offline' ? 'Discover needs the Abhify.AI app on your computer and internet.' : e.message); return; }
  const card = (r) => `<div class="task-card" data-acc="study"><b>${esc(r.title)}</b><br><small class="muted">${esc([r.provider, r.kind, r.level].filter(Boolean).join(' · '))}</small>
    <div class="meta-tags"><span class="tag ${r.cost === 'Free' ? 'kb' : ''}">${esc(r.cost)}</span>${r.license ? `<span class="tag">${esc(r.license)}</span>` : ''}${(r.topics || []).slice(0, 2).map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
    <small class="muted">Source: ${esc(r.source)} (live)</small> <a class="btn btn-ghost btn-sm" href="${esc(r.url)}" target="_blank" rel="noopener">Open ↗</a></div>`;
  out.innerHTML = (d.notes || []).map((n) => `<p class="small err">⚠ ${esc(n)}</p>`).join('')
    + `<h3 class="set-h">${d.results.length ? `${d.results.length} from live sources · checked just now` : 'No matching courses or books from the live sources'}</h3>` + d.results.map(card).join('')
    + (d.providers.length ? '<h3 class="set-h">Search on the providers\' own sites</h3><ul class="list small">' + d.providers.map((p) =>
      `<li><a href="${esc(p.url)}" target="_blank" rel="noopener"><b>${esc(p.provider)}</b></a> <span class="muted">${esc(p.note)}</span></li>`).join('') + '</ul>' : '')
    + '<p class="muted small">Prices and availability can change: the provider\'s page is the final word.</p>';
}
function renderMore() {
  const groups = [
    ['Knowledge', [['Knowledge', 'Documents this computer indexes for answers', () => $('#openKnowledge').click(), 'docs'],
      ['Memory', 'What Abhify remembers, and your chat history', () => $('#openMemory').click(), 'chat']]],
    ['Workspace', [['Projects', 'Instructions, documents, chats and status per project', () => openProjects(), 'chat'],
      ['AI tasks', 'Multi-step AI tasks on documents, news or text', () => openTasks(), 'chat']]],
    // 8.0 fix: the 7.4-8.0 pages were only in the sidebar, which phones don't show; More is how phones reach them
    ['Plan & track', [['Abhi overview', 'Today, your monthly review, goals, skills and actions in one place', () => openOverview(), 'chat'],
      ['Calendar', 'Import events from an .ics file and see your day', () => openCalendar(), 'study'],
      ['Focus', 'Pomodoro and custom focus sessions with daily totals', () => openFocus(), 'study'],
      ['Goals & habits', 'Goals with milestones, habits with check-ins and reminders', () => openGoals(), 'study'],
      ['Skills & jobs', 'Your skills from practice, the weekly report and saved jobs', () => openSkills(), 'study'],
      ['Research', 'Notebooks: pin your own sources, draft a cited brief', () => openResearch(), 'docs']]],
    ['Abhi', [['Agents', 'Agents plan a task, ask before going online or saving, and write a report', () => openWorkspace(), 'chat'],
      ['Abhi actions', 'Let Abhi do simple things after a preview (off until you allow it)', () => openActions(), 'chat'],
      ['Voice-first mode', 'Talk hands-free; say "stop" to end', () => startVoiceFirst(), 'chat'],
      ...(PLATFORM === 'web' ? [] : [['Ask about an image', 'A local image model on this computer (optional download)', () => openVision(), 'docs']])]],
    ['Study practice', [['Question Bank', 'Interview questions with model answers', () => switchTab('interview'), 'study'],
      ['MCQs', 'Practise from topics, your resume or any subject', () => switchTab('mcq'), 'study']]],
    ['AI & System', [['AI models', 'Installed models and what fits this computer', () => LAUNCH.models(), 'docs'],
      ['AI providers', 'Ollama (local) and optional cloud AI: Gemini, Groq, OpenRouter, custom', () => openProviders(), 'docs'],
      ['Performance', 'Start-up, page speed, response times and AI speed, measured on this device', () => openPerf(), 'docs'],
      ['System & data', 'Backups, updates, companion access and data folder', () => $('#openSystem').click(), 'docs']]],
    ['Settings & privacy', [['Settings', 'Your name, answer style, theme and connection', () => $('#settingsBtn').click(), 'chat'],
      ['AI personalization', 'Assistant name, voice & speech, wake word', () => openPersonalization(), 'chat'],
      ...(DATASYNC_VISIBLE ? [['Data & Sync', 'Encrypted Google Drive sync and backups (manual, optional)', () => openDataSync(), 'docs']] : [])]],
  ];
  $('#moreGroups').innerHTML = groups.map(([g, items], gi) => `<section class="more-group" aria-label="${esc(g)}"><h3 class="set-h">${esc(g)}</h3><div class="more-grid">${items.map(([t, d, , acc], i) =>
    `<button type="button" class="card card--interactive more-tile${t.startsWith('Memory') || t.startsWith('Knowledge') ? ' personal' : ''}" data-acc="${acc}" data-more="${gi}:${i}"><b>${esc(t)}</b><small>${esc(d)}</small></button>`).join('')}</div></section>`).join('');
  $('#moreGroups').onclick = (e) => { const b = e.target.closest('[data-more]'); if (!b) return; const [gi, i] = b.dataset.more.split(':').map(Number); groups[gi][1][i][2](); };
}
async function renderPlan() {
  const out = $('#planOut'); if (!out) return;
  let p; try { p = await api('/plan', { timeout: 8000 }); } catch { putHtml(out, stateHtml('error', "Couldn't read today's plan", '', true)); return; }
  putHtml(out, p.entries.length ? `<ul class="b-list">${p.entries.slice(0, 5).map((e) => `<li>${esc(e.title)} <span class="muted">· ${esc(e.project)}</span></li>`).join('')}</ul><p class="muted small">${esc(p.note)}</p>`
    : stateHtml('empty', 'Nothing planned', 'Next actions and open issues from your projects appear here.', true));
}
async function renderSkills() {
  const out = $('#skillsOut'); if (!out) return;
  let s; try { s = await api('/skills', { timeout: 8000 }); } catch { out.classList.add('hidden'); return; }
  if (!s.skills.length) { out.classList.add('hidden'); return; }
  out.classList.remove('hidden');
  out.innerHTML = skillsHtml(s);
}
/* 5.6: skill levels with their answer counts, a general learning order (prerequisites first) and a revision plan. */
function skillsHtml(s) {
  const n = (k) => k.answers_label || `${k.answered} answers`;
  return '<h3 class="set-h">Skills (from your MCQ answers)</h3>' + (s.next ? `<p><b>Next:</b> practise ${esc(s.next.skill)} <span class="muted small">— ${esc(s.next.reason)}</span></p>` : '')
    + `<ul class="list small">${s.skills.slice(0, 8).map((k) => `<li>${esc(k.skill)} <span class="muted">· ${esc(k.level)} · ${esc(n(k))}${k.accuracy == null ? '' : ` · ${k.accuracy}% correct`}${k.trend ? ` · ${esc(k.trend)}` : ''}</span></li>`).join('')}</ul>`
    + ((s.revision || []).length ? `<b>Revision plan</b><ol class="list small">${s.revision.slice(0, 5).map((r) => `<li>${esc(r.skill)} <span class="muted">· ${esc(r.reason)} (${esc(r.answers_label)})</span></li>`).join('')}</ol>` : '')
    + ((s.learning_path || []).length ? `<b>Learning path</b><ol class="list small">${s.learning_path.map((x) => `<li>${esc(x.skill)} <span class="muted">· ${esc(x.level)}${x.yours ? ` · ${esc(x.answers_label)}` : ''}${x.comes_before.length ? ` · before ${esc(x.comes_before.join(', '))}` : ''}</span></li>`).join('')}</ol>
      <p class="muted small">${esc(s.path_note || '')}</p>` : '')
    + `<p class="muted small">Levels need at least ${s.min_answers} answers; trends need 10.</p>`;
}
async function renderBriefing() {
  const kind = $('#briefingKind')?.value || 'now';                // Today's plan has its own card (renderPlan)
  const out = $('#briefingOut'); if (!out) return;
  const off = `offset=${-new Date().getTimezoneOffset()}`;            // 7.5: today's agenda and habits in this computer's local time
  let b; try { b = await api(kind === 'now' ? `/briefing?${off}` : `/briefing?kind=${encodeURIComponent(kind)}&${off}`, { timeout: 8000 }); } catch { out.innerHTML = stateHtml('error', "Couldn't make the briefing", 'Your records on this computer could not be read.', true); return; }
  $('#homeBriefing').classList.remove('hidden');
  const emptyText = { evening: 'Nothing changed in your records today.', weekly: 'Nothing in your records for the last 7 days.' }[kind] || 'Nothing in your records to brief you on yet.';
  out.innerHTML = b.empty ? stateHtml('empty', emptyText, '', true) : b.sections.map((s) => `<b>${esc(s.title)}</b><ul class="list small">${s.items.map((i) =>
    `<li>${esc(i.text)} <span class="muted">· ${esc(i.source)}</span></li>`).join('')}</ul>`).join('') + '<p class="muted small">From your records on this computer just now.</p>';
}
/* 7.5: the Web app's briefing, built in this browser from its own records (calendar, Focus, goals, habits, Study, goal memories
   when that permission is on). Never calls the backend or the network. */
async function renderWebBriefing() {
  const out = $('#briefingOut'); if (!out) return;
  let b; try { b = await (await hubUi()).webBriefing(); } catch (e) { out.innerHTML = stateHtml('error', "Couldn't make the briefing", e.message, true); return; }
  $('#homeBriefing').classList.remove('hidden');
  out.innerHTML = b.empty ? stateHtml('empty', 'Nothing in this browser to brief you on yet.', 'Import a calendar, add a goal or a habit, or start a focus session.', true)
    : b.sections.map((s) => `<b>${esc(s.title)}</b><ul class="list small">${s.items.map((i) => `<li>${esc(i.text)} <span class="muted">· ${esc(i.source)}</span></li>`).join('')}</ul>`).join('')
      + '<p class="muted small">From the records in this browser just now.</p>';
}
function bindStudyMore() {
  $('#discoverForm')?.addEventListener('submit', (e) => { e.preventDefault(); discoverSearch($('#discoverQ').value.trim()); });
  $$('[data-study-go]').forEach((b) => b.addEventListener('click', () => switchTab(b.dataset.studyGo)));
  $('#briefingRefresh')?.addEventListener('click', () => (PLATFORM === 'web' ? renderWebBriefing() : renderBriefing()));
  const bk = $('#briefingKind');
  if (bk) {
    bk.value = store.get('abhify_briefing_kind') || 'now';
    bk.addEventListener('change', () => { store.set('abhify_briefing_kind', bk.value); renderBriefing(); });
  }
  $$('[data-news-lang]').forEach((b) => b.addEventListener('click', async () => {
    try { news.prefs = await api('/news/prefs', { method: 'PUT', body: { ...(news.prefs || {}), language: b.dataset.newsLang } }); markNewsLang(); newsOpen(news.cat, true); }
    catch (e) { toast(e.message === 'offline' ? 'News language needs the Abhify.AI app on your computer' : e.message); }
  }));
}
function markNewsLang() { const l = (news.prefs || {}).language || 'en'; $$('[data-news-lang]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.newsLang === l))); }
/* 5.6 Universal Search 2.0: filters (type, date, sort) as chips, results grouped with counts, a useful empty state and
   recent searches (kept in this browser only). GET /search does the work locally; no embeddings, no network. */
let palSearch = null, palTimer = 0;
const palFilter = { type: '', days: '', sort: 'relevance' };
const PAL_OPEN = {
  conversation: (r) => openConversation(r.ref), project: async (r) => { await openProjects(); showProject(r.ref); },
  task: async (r) => { await openTasks(); showTask(r.ref); }, memory: () => $('#openMemory').click(), document: () => $('#openKnowledge').click(),
  news: (r) => window.open(r.ref, '_blank', 'noopener'), study: () => switchTab('mcq'),
};
/** Palette rows; an item's 4th field is its group header ("Project · 3"), shown once before the group. */
function palListHtml(items, sel) {
  let last = null;
  return items.map(([t, k, , group], i) => {
    const head = group && group !== last ? `<li class="pal-group" role="presentation">${esc(group)}</li>` : '';
    last = group || null;
    return `${head}<li role="option" id="pal${i}" aria-selected="${i === sel}" data-i="${i}"><span>${esc(t)}</span><small>${esc(k)}</small></li>`;
  }).join('');
}
function palSearchQuery(q, f) {
  const p = new URLSearchParams({ q });
  if (f.type) p.set('types', f.type);
  if (f.days) p.set('days', f.days);
  if (f.sort && f.sort !== 'relevance') p.set('sort', f.sort);
  return `/search?${p}`;
}
function palRemember(q) {
  const list = [q, ...store.json('abhify_recent_searches', []).filter((x) => x !== q)].slice(0, 6);
  store.setJson('abhify_recent_searches', list);
}
/* 7.3.4 local semantic search: an extra group after the keyword results (the keyword search above is unchanged). */
const SEM_OPEN = {
  conversation: (r) => openConversation(r.ref), memory: () => openMemory(), lesson: () => switchTab('study'), story: () => switchTab('study'),
  project: async (r) => { await openProjects(); showProject(r.ref); }, document: () => $('#openKnowledge').click(),
  // 9.9 dev.4: a transcript line or video scene opens its transcript at that time; image text lives in Knowledge
  transcript: (r) => openTranscripts(String(r.ref || '').split('@')[0], r.start), video_scene: (r) => openTranscripts(String(r.ref || '').split('@')[0], r.start),
  image_text: () => $('#openKnowledge').click(),
};
const SEM_LABEL = { conversation: 'Chat', memory: 'Memory', lesson: 'Study lesson', story: 'STAR story', project: 'Project notes', document: 'Document',
  transcript: 'Transcript', video_scene: 'Video scene', image_text: 'Image text' };
let semSearch = null;
function semItems(q) {
  if (!semSearch || semSearch.q !== q.trim() || !(semSearch.results || []).length) return [];
  const head = `${semSearch.local ? 'In this browser' : semSearch.method === 'keyword' ? 'Matching words (embedding model off)' : 'By meaning'} · ${semSearch.results.length}`;
  return semSearch.results.map((r) => [`${r.title} — ${String(r.preview || '').slice(0, 80)}`, SEM_LABEL[r.kind] || r.kind,
    () => { palRemember(q.trim()); (SEM_OPEN[r.kind] || (() => {}))(r); }, head]);
}
/** Web app: the browser's own chats, memories and Study, by matching words (no embedding model in the browser). */
async function localPersonalSearch(q) {
  const cm = await consentMod();
  if (!cm.allows('search.semantic.local')) return null;
  const od = await onDevice();
  const words = q.toLowerCase().match(/[\p{L}\p{M}\p{N}]{2,}/gu) || [];     // 10.4.0-dev.2 (B8): Hindi and other scripts too
  const score = (text) => { const t = String(text || '').toLowerCase(); return words.filter((w) => t.includes(w)).length / (words.length || 1); };
  const prev = (text) => { const t = String(text || ''); const i = Math.max(0, t.toLowerCase().indexOf(words[0] || '') - 40); return (i ? '…' : '') + t.slice(i, i + 160); };
  const out = [];
  for (const m of (await od.local.allMessages()) || []) { const s = score(m.content); if (s > 0) out.push({ kind: 'conversation', ref: null, title: m.role === 'user' ? 'You said' : 'Abhi said', preview: prev(m.content), score: s }); }
  if (cm.allows('assistant.memories.local')) for (const m of (await od.local.memories()) || []) {
    if (m.expires_at && m.expires_at < Date.now()) continue;
    const s = score(m.content); if (s > 0) out.push({ kind: 'memory', ref: m.id, title: 'Memory', preview: prev(m.content), score: s });
  }
  try {
    const sd = JSON.parse(localStorage.getItem('abhify.study.v1') || '{}');
    for (const [k, e] of Object.entries(sd.lessons || {})) { const s = score(`${e.title} ${e.markdown}`); if (s > 0) out.push({ kind: 'lesson', ref: k, title: e.title || 'Lesson', preview: prev(e.markdown), score: s }); }
    for (const st of sd.stories || []) { const body = `${st.title} ${st.situation} ${st.task} ${st.action} ${st.result}`; const s = score(body); if (s > 0) out.push({ kind: 'story', ref: st.id, title: st.title || 'Story', preview: prev(body), score: s }); }
  } catch { /* no Study data */ }
  if (cm.allows('search.transcripts.local')) {                     // 9.9 dev.4 (D11): transcripts kept in this browser
    try { for (const h of (await mediaUi()).searchLocal(q, 6)) out.push({ ...h, score: 1 }); } catch { /* no transcripts */ }
  }
  return out.sort((a, b) => b.score - a.score).slice(0, 10);
}
function palSearchItems(q) {
  if (!palSearch || palSearch.q !== q.trim()) return semItems(q);
  const out = [];
  for (const g of palSearch.groups || []) {
    for (const r of g.results.slice(0, 6)) {
      out.push([r.snippet ? `${r.title} — ${r.snippet.slice(0, 60)}` : r.title, r.source ? `${r.type} · ${r.source}` : r.type,
        () => { palRemember(q.trim()); (PAL_OPEN[r.type_key] || (() => {}))(r); }, `${g.type} · ${g.count}`]);
    }
  }
  return out.concat(semItems(q));
}
function palRecentItems() {
  return store.json('abhify_recent_searches', []).map((q) => [q, 'Recent search', () => setTimeout(() => openPalette(q), 0), 'Recent searches']);
}
function palSearchEmptyHtml(q) {
  q = (q || '').trim();
  if (!palSearch || palSearch.q !== q || q.length < 2 || (palSearch.total || 0) > 0) return '';
  const f = [palFilter.type && 'type', palFilter.days && 'date'].filter(Boolean);
  return `<li class="pal-empty small" role="presentation">No matches for “${esc(q)}” in your chats, projects, AI tasks, document names, saved news or study.
    ${f.length ? `Try clearing the ${f.join(' and ')} filter.` : 'Try fewer or shorter words.'}${palFilter.days ? ' Items without a date (document names) are left out when a date filter is on.' : ''}</li>`;
}
function schedulePalSearch() {
  clearTimeout(palTimer); const q = $('#palQ').value.trim();
  scheduleSemSearch(q);
  if (q.length < 2 || state.apiBase === null || state.remote || state.engine === 'device') { palSearch = null; return; }
  palTimer = setTimeout(async () => {
    let d; try { d = await api(palSearchQuery(q, palFilter), { timeout: 6000 }); } catch { d = { groups: [], total: 0 }; }
    palSearch = { q, groups: d.groups || [], total: d.total || 0 };
    if ($('#palQ').value.trim() === q) renderPalette();
  }, 250);
}
let semTimer = 0;
function scheduleSemSearch(q) {
  clearTimeout(semTimer);
  if (q.length < 2) { semSearch = null; return; }
  semTimer = setTimeout(async () => {
    let d = null;
    try {
      if (consentIsLocal()) { const r = await localPersonalSearch(q); d = r ? { q, local: true, results: r } : null; }
      else if (state.apiBase !== null && !state.remote) {
        const t = palFilter.type ? `&types=${encodeURIComponent({ conversation: 'conversation', memory: 'memory', project: 'project', document: 'document' }[palFilter.type] || '')}` : '';
        const j = await api(`/search/semantic?q=${encodeURIComponent(q)}${t}`, { timeout: 20000 });
        d = j.allowed ? { q, local: false, method: j.method, results: j.results || [] } : null;
      }
    } catch { d = null; }
    semSearch = d;
    if ($('#palQ').value.trim() === q) renderPalette();
  }, 400);
}
function bindPalFilters() {
  $('#palFilters')?.addEventListener('click', (e) => {
    const b = e.target.closest('[data-pf]'); if (!b) return;
    palFilter[b.dataset.pf] = b.dataset.v;
    $$(`[data-pf="${b.dataset.pf}"]`).forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    palSel = 0; schedulePalSearch(); $('#palQ').focus();
  });
}
/* 5.2: "Continue working" + suggestions (GET /suggestions: records only; dismissed keys kept in this browser). */
async function renderHomeSuggestions() {
  const box = $('#homeCompanion'); if (!box) return;
  let d; try { d = await api('/suggestions'); } catch { box.classList.add('hidden'); return; }
  const gone = new Set(store.json('abhify_dismissed_suggestions', []));
  const sugg = (d.suggestions || []).filter((s) => !gone.has(s.key));
  const row = (glyph, title, detail, attrs, extra = '') => `<div class="row-tight comp-row"><button type="button" class="act comp-open" ${attrs}>${glyph} <b>${esc(title)}</b><br><small class="muted">${esc(detail)}</small></button>${extra}</div>`;
  $('#homeCompanionCont').innerHTML = (d.continue || []).length ? '<h3 class="set-h">Recent activity</h3>' + d.continue.map((c) =>
    row(c.kind === 'project' ? '🗂' : '✅', c.title, c.detail, `data-comp="${c.kind}" data-ref="${esc(c.ref)}"`)).join('') : '';
  $('#homeCompanionSugg').innerHTML = sugg.length ? '<h3 class="set-h">Suggestions</h3>' + sugg.map((s) =>
    row('💡', s.title, s.reason, `data-comp="${s.kind || 'project'}" data-ref="${esc(s.ref)}"`,
      `<button type="button" class="mini-btn" data-dismiss="${esc(s.key)}" aria-label="Dismiss this suggestion">✕</button>`)).join('') : '';
  box.classList.toggle('hidden', !(d.continue || []).length && !sugg.length);
}
function bindHomeSuggestions() {
  $('#homeCompanion')?.addEventListener('click', (e) => {
    const x = e.target.closest('[data-dismiss]');
    if (x) { const l = store.json('abhify_dismissed_suggestions', []); l.push(x.dataset.dismiss); store.setJson('abhify_dismissed_suggestions', l.slice(-200)); renderHomeSuggestions(); return; }
    const b = e.target.closest('[data-comp]'); if (!b) return;
    if (b.dataset.comp === 'task') openTasks(); else { openProjects(); showProject(b.dataset.ref); }
  });
}
function openConversation(id) {
  if (!id) { switchTab('chat'); return; }
  state.threadId = id; store.set(LS.thread, id); lastTurn = null;   // 10.3: follow-ups refer to the open chat only
  $('#chatLog').querySelectorAll('.msg').forEach((m, i) => { if (i > 0) m.remove(); });
  loadChatFiles(id);                                                           // 8.11
  loaded.chat = false; switchTab('chat');
}
/** 5.6 Assistant history: the recent conversations (GET /conversations, local) in a popover next to New. */
async function openChatHistory() {
  const pop = $('#historyPop'), btn = $('#chatHistoryBtn');
  if (!pop.classList.contains('hidden')) { pop.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); return; }
  pop.innerHTML = '<div class="pop-head">Recent conversations</div><div class="pad"><span class="skel-line"></span><span class="skel-line short"></span></div>';
  pop.classList.remove('hidden'); btn.setAttribute('aria-expanded', 'true');
  if (state.engine === 'device' || state.apiBase === null || state.remote) { pop.innerHTML = '<div class="pop-head">Recent conversations</div>' + stateHtml('unavailable', 'History lives on your computer', 'Open Abhify.AI on the computer to see past chats.', true); return; }
  pop.innerHTML = `<div class="pop-head">Conversations</div>
    <div class="pad"><input type="search" id="histQ" placeholder="Search chat titles" aria-label="Search chat titles" maxlength="200"></div>
    <div id="histList"></div>`;
  hist.q = ''; await loadHistoryPage(true);
}
/* 10.1 (E1, owner: "fix the Windows 50-chat limit"): every chat is reachable: pages of 30 with "Show older", and a title search. */
const hist = { q: '', next: 0, timer: null };
const histItem = (c) => `<button type="button" class="model-opt hist-item" role="option" aria-selected="${c.id === state.threadId}" data-thread="${esc(c.id)}">
      <span class="opt-main"><b>${esc(c.title)}</b><small>${esc(`${c.messages} messages · ${agoText(c.updated_at)}`)}</small></span></button>`;
async function loadHistoryPage(reset) {
  const box = $('#histList'); if (!box) return;
  if (reset) { hist.next = 0; box.innerHTML = skeleton(4, 'list'); }           // 10.4 (P1): rows like the chat list
  let r;
  try { r = await api(`/conversations?limit=30&offset=${hist.next}${hist.q ? `&q=${encodeURIComponent(hist.q)}` : ''}`, { timeout: 8000 }); }
  catch (e) { box.innerHTML = failState(e, 'Your chats', true, { label: 'Try again', attr: 'data-hist-retry' }); return; }
  const items = (r.conversations || []).filter((c) => c.messages !== 0).map(histItem).join('');
  $('#histMore')?.remove();
  if (reset) box.innerHTML = items || (hist.q ? stateHtml('nomatch', 'No chat title matches', `Nothing found for "${hist.q}".`, true)
    : stateHtml('empty', 'No chats yet', 'Your conversations will appear here.', true));
  else box.insertAdjacentHTML('beforeend', items);
  hist.next = r.next_offset;
  if (hist.next != null) box.insertAdjacentHTML('beforeend', `<button type="button" class="btn btn-ghost btn-sm" id="histMore">Show older (${r.total - hist.next} more)</button>`);
}
document.addEventListener('input', (e) => {
  if (e.target.id !== 'histQ') return;
  clearTimeout(hist.timer); hist.timer = setTimeout(() => { hist.q = e.target.value.trim(); loadHistoryPage(true); }, 250);
});
document.addEventListener('click', (e) => {
  if (e.target.id === 'histMore') { e.stopPropagation(); loadHistoryPage(false); }
  else if (e.target.closest('[data-hist-retry]')) { e.stopPropagation(); loadHistoryPage(true); }
});
function bindActions() {
  $('#chatLog').addEventListener('click', async (e) => {
    const copy = e.target.closest('[data-copy]');
    if (copy) {
      const t = copy.dataset.copy === 'code' ? copy.closest('.code-block').querySelector('code').textContent : answerStore[+copy.closest('.msg-tools').dataset.ans];
      const ok = await copyText(String(t ?? ''));
      const label = copy.querySelector('span') || copy, was = label.textContent;
      label.textContent = ok ? 'Copied' : 'Copy failed'; copy.classList.toggle('done', ok);
      setTimeout(() => { label.textContent = was; copy.classList.remove('done'); }, 1600);
      return;
    }
    const listen = e.target.closest('[data-listen]');                     // 7.1 read one answer aloud / stop it
    if (listen) {
      const i = listen.closest('.msg-tools').dataset.ans, owner = `msg:${i}`;
      if (reader.state === 'playing' && reader.owner === owner) reader.stop(); else speak(answerStore[+i], owner);
      return;
    }
    const lchip = e.target.closest('.lchip-main');
    if (lchip) { toggleLiveDetail(lchip); return; }
    if (state.busy.chat) return;
    const lr = e.target.closest('[data-live-q]');
    if (lr) {                                           // the newest answer is answered again in place; an older one as a new question
      const msg = lr.closest('.msg'), newest = msg && msg === [...$$('#chatLog .msg.bot')].pop();
      sendChat(lr.dataset.liveQ, newest && state.threadId ? { regenerate: true, reuse: msg, refreshLive: true } : { refreshLive: true });
      return;
    }
    const regen = e.target.closest('[data-regen-q]');
    if (regen) { sendChat(regen.dataset.regenQ, { regenerate: true, reuse: regen.closest('.msg') }); return; }
    const retry = e.target.closest('[data-retry]');
    if (retry) { if (!state.online) await checkConnection(); sendChat(retry.dataset.retry, { regenerate: Boolean(retry.dataset.regen), reuse: retry.closest('.msg') }); return; }
    const fu = e.target.closest('[data-fu]');
    if (fu) { sendChat(fu.dataset.fu); return; }
    const b = e.target.closest('.act'); if (!b || !b.closest('.ai-actions')) return;
    runAction(b.dataset.act, answerStore[+b.closest('.ai-actions').dataset.ans]);
  });
  $('#chatHistoryBtn').addEventListener('click', (e) => { e.stopPropagation(); openChatHistory(); });
  $('#historyPop').addEventListener('click', (e) => { const b = e.target.closest('[data-thread]'); if (!b) return; $('#historyPop').classList.add('hidden'); $('#chatHistoryBtn').setAttribute('aria-expanded', 'false'); openConversation(b.dataset.thread); });
  document.addEventListener('click', (e) => { if (!e.target.closest('#historyPop, #chatHistoryBtn')) { $('#historyPop').classList.add('hidden'); $('#chatHistoryBtn').setAttribute('aria-expanded', 'false'); } });
  $('#chatAgentBtn').addEventListener('click', () => openTasks());
  $('#openPerf').addEventListener('click', openPerf);
  $('#perfClose').addEventListener('click', () => closeSheet('perfSheet'));
}
function bindHome() {
  bindActions(); bindPalette(); bindHomeLayout(); bindTasks(); bindLauncher(); bindProjects(); bindHomeSuggestions();
  $$('.starter').forEach((b) => b.addEventListener('click', () => sendChat(b.dataset.prompt)));
  $('#homeAsk').addEventListener('submit', (e) => {
    e.preventDefault(); const t = $('#homeAskText').value.trim(); if (!t) return;
    $('#homeAskText').value = ''; newChat(); sendChat(t);
  });
  $('#homeRecent').addEventListener('click', (e) => { const b = e.target.closest('[data-thread]'); if (b) openConversation(b.dataset.thread); });
  $('#homeContinueAll').addEventListener('click', () => { switchTab('chat'); openChatHistory(); });
  $('#homeProjectsList').addEventListener('click', async (e) => { const b = e.target.closest('[data-project]'); if (b) { await openProjects(); showProject(b.dataset.project); } });
  $('#homeProjectsAll').addEventListener('click', () => openProjects());
  $('#searchTrigger')?.addEventListener('click', () => openPalette());
  $('#homeQuiz').addEventListener('click', () => switchTab('mcq'));
  $('#homeInterview').addEventListener('click', () => switchTab('interview'));
  $('#homeNewsMore').addEventListener('click', () => switchTab('news'));
  $('#homeKnowledge').addEventListener('click', () => $('#openKnowledge').click());
}

/* Full pages (dev.8): on wide screens Memory, System and Knowledge open in the main area next to the sidebar instead of
   as a bottom sheet (CSS .as-page). The same elements and IDs; phones keep the sheet. The sidebar shows which is open. */
function closePages() { $$('.sheet-backdrop.as-page').forEach((p) => p.classList.add('hidden')); }
function watchPages() {
  const map = { memorySheet: 'openMemory', systemSheet: 'openSystem', knowledgeSheet: 'openKnowledge', perfSheet: 'openPerf', tasksSheet: 'openTasks', projectsSheet: 'openProjects', calendarSheet: 'openCalendar', focusSheet: 'openFocus', hubSheet: 'openGoals', skillsSheet: 'openSkills', researchSheet: 'openResearch', actionsSheet: 'openActions', osSheet: 'openOverview', visionSheet: 'openVision', transcriptsSheet: 'openTranscripts', chartSheet: 'openChart', runningSheet: 'openRunning', intgSheet: 'openIntegrations' };   // 7.4, 7.5: full pages too
  const sync = () => {
    let any = false;
    for (const [sheet, btn] of Object.entries(map)) {
      const open = !$('#' + sheet).classList.contains('hidden'); any ||= open;
      $(`.side-btn[data-open="${btn}"]`)?.classList.toggle('active', open);
    }
    document.body.classList.toggle('page-open', any);
    $$('.tab').forEach((t) => t.classList.toggle('parent', any && t.dataset.tab === 'more'));   // 5.6: these pages live under More
  };
  const mo = new MutationObserver(sync);
  Object.keys(map).forEach((id) => mo.observe($('#' + id), { attributes: true, attributeFilter: ['class'] }));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && document.body.classList.contains('page-open')) closePages(); });
}

/* ---------- 7c. CHAT MODEL PICKER (dev.8) ----------
   The list is /models: the chat models really installed in Ollama on the computer (embedding models left out).
   The choice belongs to the conversation (kept in this browser) and is sent with each message; the backend checks it
   and answers 400 instead of quietly using another model. "Default chat model" in Settings changes the computer's
   default for new chats. Phones paired to the computer use its default (model choice is PC only). */
function rememberThreadModel() {
  if (!state.threadId) return;
  const m = store.json(LS.threadModels, {});
  if (state.chatModel) m[state.threadId] = state.chatModel; else delete m[state.threadId];
  store.setJson(LS.threadModels, m);
}
function restoreThreadModel() {
  state.chatModel = (state.threadId && store.json(LS.threadModels, {})[state.threadId]) || null;
  renderModelChip();
}
/** 7.0: model names as Ollama lists them ("qwen2.5:latest") and as settings keep them ("qwen2.5") are the same model. */
function sameModel(a, b) { return !!a && !!b && (a === b || a === `${b}:latest` || b === `${a}:latest`); }
/** 7.0: the conversation's model comes from the backend (one source of truth); null = follows the default. */
function setThreadModel(name) {
  state.chatModel = name && !sameModel(name, state.models.def) ? name : null;
  rememberThreadModel(); renderModelChip();
}
/** 7.0: the backend carried out a typed model command ("switch the model to llama3.2"): follow it here too. */
function applyModelCommand(c) {
  if (c && c.kind === 'pick') { try { openModelPop(); } catch (e) {} return; }   // 8.1.1: "change the model" opens the model menu
  if (!c || c.kind === 'which' || c.kind === 'identity') return;
  if (!c.ok) { toast(`Model not switched. Still using ${c.model || 'the previous model'}.`, 6000); return; }
  if (c.kind === 'default') { state.models.def = c.model; loadModels(); }
  setThreadModel(c.model);
  toast(`Model switched to ${c.model}`);
}

/* 8.13 the model picker opens instantly: the last list from this computer is shown at once (also right after a restart) and
   refreshed quietly; the backend answers from memory too. Choosing a model is still checked against Ollama. */
const MODELS_LS = 'abhify_models_cache_v1';
function primeModels() {
  if (state.models.loaded || state.engine === 'device' || state.apiBase === null || state.remote) return;
  const c = store.json(MODELS_LS, null);
  if (!c || c.api !== state.apiBase || !Array.isArray(c.list)) return;
  Object.assign(state.models, { list: c.list, def: c.def || null, ollama: true, error: null, locked: !!c.locked, loaded: true, forbidden: false, cloud: c.cloud || [], stale: true });
}
async function loadModels(fresh = false) {
  if (state.engine === 'device' || state.apiBase === null) { renderModelChip(); return; }
  primeModels();
  state.models.loading = true; renderModelChip();
  try {
    const r = await api(fresh ? '/models?fresh=1' : '/models', { timeout: 8000 });
    Object.assign(state.models, { list: r.models || [], def: r.default || null, ollama: r.ollama, error: r.error || null,
      locked: !!r.locked, loaded: true, forbidden: false, cloud: r.cloud || [], stale: false });     // 7.1: connected cloud models
    if (r.ollama) store.set(MODELS_LS, JSON.stringify({ api: state.apiBase, list: state.models.list, def: state.models.def, locked: state.models.locked, cloud: state.models.cloud }));
  } catch (e) {
    const forbidden = /computer|local|403|PC/i.test(e.message);
    Object.assign(state.models, { list: [], loaded: true, forbidden, error: forbidden ? null : e.message });
  } finally { state.models.loading = false; renderModelChip(); }
}

/** Pure: the chip text and state for the current engine, models and choice. */
function modelChipView(st = state) {
  if (st.engine === 'device') {
    const d = st.device;
    return { label: `On this device · ${d.modelLabel || 'Abhify Lite'}`, kind: 'device', problem: null };
  }
  const m = st.models;
  if (m.loading && !m.loaded) return { label: 'Loading models…', kind: 'loading', problem: null };
  if (m.forbidden) return { label: 'Computer\'s default model', kind: 'remote', problem: null };
  if (m.loaded && m.ollama === false) return { label: 'Ollama not reachable', kind: 'error', problem: m.error };
  const pick = st.chatModel || m.def;
  if (cloudModel(pick).cloud) {                                    // 7.1: a cloud model chosen for this chat
    const there = (m.cloud || []).some((x) => x.id === pick);
    return there || !m.loaded ? { label: modelDisplay(pick), kind: 'cloud', problem: null }
      : { label: `${modelDisplay(pick)} · not connected`, kind: 'error', problem: 'This cloud provider isn\'t connected (Settings → AI providers).' };
  }
  const installed = (n) => m.list.some((x) => x.name === n || x.name === `${n}:latest`);
  if (m.loaded && !m.list.length) return { label: 'No chat model installed', kind: 'error', problem: 'Install one in Models & setup.' };
  if (m.loaded && pick && !installed(pick)) return { label: `${pick} · not installed`, kind: 'error', problem: `${pick} is not installed in Ollama.` };
  return { label: pick ? (st.chatModel ? pick : `${pick} · default`) : 'Default model', kind: 'ok', problem: null };
}

function renderModelChip() {
  const chip = $('#modelChip'); if (!chip) return;
  const v = modelChipView();
  $('#modelLabel').textContent = v.label;
  chip.dataset.state = v.kind;
  chip.title = v.problem || 'Choose the AI model for this chat';
  chip.setAttribute('aria-label', `AI model: ${v.label}${v.problem ? '. ' + v.problem : ''}`);
  renderSideModel();
}

function renderModelPop() {
  const pop = $('#modelPop'), m = state.models;
  const cur = state.chatModel || m.def;
  let html = '<div class="pop-head">AI model for this chat</div>';
  if (state.engine === 'device') {
    html += '<p class="muted small pad">The model on this device is chosen from its memory. Change where the AI runs in Settings.</p>';
  } else if (m.forbidden) {
    html += '<p class="muted small pad">Model choice is available on the computer running Abhify.AI. This device uses the computer\'s default model.</p>';
  } else if (m.loading && !m.loaded) {
    html += '<p class="muted small pad"><span class="typing"><span></span><span></span><span></span></span> Loading models…</p>';
  } else if (m.ollama === false) {
    html += `<p class="small pad err">${esc(m.error || 'Ollama isn\'t reachable.')}</p><button type="button" class="btn btn-ghost pop-act" data-model-act="retry">Try again</button>`;
  } else if (!m.list.length) {
    html += '<p class="muted small pad">No chat model is installed in Ollama yet. Install one in Models &amp; setup (nothing is downloaded from here).</p>';
  } else {
    html += m.list.map((x) => {
      const sel = cur && (x.name === cur || x.name === `${cur}:latest`);
      const meta = [x.parameter_size, x.quantization, x.size_gb ? `${x.size_gb} GB` : null].filter(Boolean).join(' · ') + ollamaWhere(x);
      // 7.0: only what Ollama reports: in memory now (/api/ps), its capabilities (/api/show); "good for" only for known families
      const caps = (x.capabilities || []).filter((c) => ['vision', 'tools', 'thinking'].includes(c)).map((c) => `<span class="cap">${esc(c)}</span>`).join('');
      return `<button type="button" class="model-opt" role="option" aria-selected="${sel ? 'true' : 'false'}" data-model="${esc(x.name)}">
        <span class="radio" aria-hidden="true"></span><span class="opt-main"><b>${esc(x.name)}</b><small>${esc(meta || 'Local · Ollama')} · installed${x.loaded ? ' · in memory' : ''}</small>
        ${x.use || caps ? `<small class="opt-use">${x.use ? esc(x.use) : ''}${caps ? ` ${caps}` : ''}</small>` : ''}</span>
        ${sel ? '<span class="badge active">Active</span>' : ''}${x.default ? '<span class="badge">Default</span>' : ''}</button>`;
    }).join('');
    html += `<p class="muted small pad">${state.chatModel ? 'Chosen for this conversation.' : 'This conversation follows the default.'} Used for your next messages here; earlier answers keep the model that wrote them. You can also type "switch the model to …".</p>`;
  }
  if (state.engine !== 'device' && !m.forbidden && (m.cloud || []).length) {          // 7.1: connected cloud providers
    html += '<div class="pop-head">Cloud (sends this chat to the provider)</div>' + m.cloud.map((x) => {
      const sel = cur === x.id;
      return `<button type="button" class="model-opt" role="option" aria-selected="${sel}" data-model="${esc(x.id)}"><span class="radio" aria-hidden="true"></span>
        <span class="opt-main"><b>${esc(x.model)}</b><small>${esc(x.provider_title)} · cloud${x.consent ? '' : ' · asks before the first message'}</small></span>${sel ? '<span class="badge active">Active</span>' : ''}</button>`;
    }).join('');
  }
  if (!state.remote && state.engine !== 'device' && !m.forbidden && !(m.cloud || []).length)   // 7.1.0: online AI was hard to find
    html += '<div class="pop-head">Online AI (optional)</div><button type="button" class="model-opt add-online" data-model-act="providers"><span class="opt-main"><b>＋ Add Gemini, Groq or OpenRouter</b>'
      + '<small>Uses your own API key; asks before anything is sent. Local models keep working offline.</small></span></button>';
  if (!state.remote && state.engine !== 'device') html += '<button type="button" class="btn btn-ghost pop-act" data-model-act="manage">Download more models…</button>'
    + '<button type="button" class="btn btn-ghost pop-act" data-model-act="providers">Cloud AI providers…</button>';
  pop.innerHTML = html;
}

function openModelPop() {
  primeModels();                                                          // 8.13: shown at once from the last list
  if (state.engine !== 'device' && !state.models.loading && !state.models.forbidden)
    loadModels().then(() => { if (!$('#modelPop').classList.contains('hidden')) renderModelPop(); });   // refreshed behind
  renderModelPop();
  $('#modelPop').classList.remove('hidden'); $('#modelChip').setAttribute('aria-expanded', 'true');
  ($('#modelPop').querySelector('[aria-selected="true"]') || $('#modelPop').querySelector('button') || $('#modelPop')).focus();
}
function closeModelPop(focusChip = false) {
  $('#modelPop').classList.add('hidden'); $('#modelChip').setAttribute('aria-expanded', 'false');
  if (focusChip) $('#modelChip').focus();
}
async function pickChatModel(name) {
  const cloud = cloudModel(name).cloud;
  if (cloud && !(state.models.cloud || []).some((x) => x.id === name)) { toast('That cloud provider is no longer connected'); loadModels(); return; }
  if (!cloud && !state.models.list.some((x) => x.name === name)) { toast('That model is no longer installed'); loadModels(); return; }
  if (cloud && !(await cloudConsent(name))) { closeModelPop(true); return; }   // 7.1: asked once per provider
  const previous = state.chatModel, wanted = sameModel(name, state.models.def) ? null : name;
  closeModelPop(true);
  if (state.threadId) {                                     // 7.0: saved for this conversation on the backend (checked against Ollama)
    try { await api(`/models/conversation/${encodeURIComponent(state.threadId)}`, { method: 'PUT', body: { model: wanted } }); }
    catch (e) { state.chatModel = previous; renderModelChip(); toast(`Model not switched: ${e.message}`, 7000); return; }
  }
  setThreadModel(wanted);                                   // a new chat sends it with the first message, which stores it
  toast(`Model switched to ${modelDisplay(name)}`);
}
function bindModelPicker() {
  $('#modelChip').addEventListener('click', () => ($('#modelPop').classList.contains('hidden') ? openModelPop() : closeModelPop()));
  ['pointerenter', 'focus'].forEach((ev) => $('#modelChip').addEventListener(ev, () => { primeModels(); renderModelChip(); }));   // 8.13
  $('#modelPop').addEventListener('click', (e) => {
    const opt = e.target.closest('[data-model]'); if (opt) return pickChatModel(opt.dataset.model);
    const act = e.target.closest('[data-model-act]')?.dataset.modelAct;
    if (act === 'retry') loadModels().then(renderModelPop);
    if (act === 'manage') { closeModelPop(); openModelLib(); }
    if (act === 'providers') { closeModelPop(); openProviders(); }
  });
  $('#modelPop').addEventListener('keydown', (e) => {
    const opts = [...$('#modelPop').querySelectorAll('button')];
    const i = opts.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); closeModelPop(true); }
    else if (e.key === 'ArrowDown' && opts.length) { e.preventDefault(); opts[(i + 1) % opts.length].focus(); }
    else if (e.key === 'ArrowUp' && opts.length) { e.preventDefault(); opts[(i - 1 + opts.length) % opts.length].focus(); }
  });
  document.addEventListener('click', (e) => { if (!e.target.closest('#modelBar')) closeModelPop(); });
}

/* ---------- 7.0 MODEL LIBRARY ----------
   The chat models installed in Ollama (GET /models: names, sizes, parameters, quantization, in memory, Ollama's own
   capabilities), set as default (PUT /models/default), remove (DELETE /models/{name}, after confirm; the default and the
   embedding model are refused by the backend), and downloads (POST /setup/models/pull with confirm: true, progress from
   GET /setup/models/pull, Cancel: POST /setup/models/pull/cancel; Ollama resumes a cancelled download). Nothing starts
   without the user's confirmation. */
let modelLibTimer = 0;
function openModelLib() {
  closePages(); openSheet('modelLibSheet');
  loadModels().then(renderModelLib); renderModelLib(); pollModelPulls();
  api('/setup/advice', { timeout: 30000 }).then((a) => { state.advice = a; renderModelLib(); }).catch(() => {});   // 7.0.2
  api('/models/speed', { timeout: 5000 }).then((r) => { state.modelSpeed = r.models || {}; renderModelLib(); }).catch(() => {});   // 9.1: measured here
}
/** 9.1: the speed MEASURED on this computer for an installed model (numbers only), or ''. Pure (tested). */
function hubMeasured(sp) {
  if (!sp || !(sp.tps > 0)) return '';
  return `Measured here: ${sp.tps} tokens/s · first words after ${sp.first_s ?? '–'} s · ${sp.answers} answer${sp.answers === 1 ? '' : 's'}`;
}
/** 7.0.2: the hardware advice for an installed model name ("qwen2.5:latest" is the catalog's qwen2.5:7b). */
function adviceFor(name) {
  const a = state.advice; if (!a) return null;
  const all = [a.primary, ...(a.alternatives || []), ...(a.incompatible || [])].filter(Boolean);
  return all.find((r) => [r.name, ...(r.aliases || [])].some((n) => sameModel(n, name))) || null;
}
/** 7.1.0: the verified catalog's models that aren't installed, with whether each fits this computer, and a Download button. */
/* 9.0 Model Hub (Windows): search, filters and recommendation categories for THIS computer over the verified catalog. Traits
   are the publishers' (labelled), memory and speed are estimates; nothing downloads without confirmation. */
const hub = { q: '', f: new Set() };
// 9.1: the same list as backend adaptive_core._TRAITS (a test keeps them equal)
const HUB_TRAITS = [['coder', 'coding'], ['deepseek-r1', 'reasoning'], ['phi4', 'reasoning'], ['phi-4', 'reasoning'], ['qwen', 'multilingual'],
  ['gemma', 'multilingual'], ['llava', 'vision'], ['vision', 'vision'], ['qwen2.5vl', 'vision'], ['moondream', 'vision']];   // 9.9: + the image models
function hubTraits(name) { const n = String(name || '').toLowerCase(); return [...new Set(HUB_TRAITS.filter(([k]) => n.includes(k)).map(([, t]) => t))]; }
function hubMatch(r, fits) {                                             // pure (tested)
  const text = [r.name, r.family, r.use, r.license, r.parameters, r.parameter_size].filter(Boolean).join(' ').toLowerCase();
  if (hub.q && !hub.q.toLowerCase().split(/\s+/).every((w) => text.includes(w))) return false;
  if (hub.f.has('fits') && !fits) return false;
  for (const t of ['coding', 'reasoning', 'multilingual']) if (hub.f.has(t) && !hubTraits(r.name).includes(t)) return false;
  if (hub.f.has('small')) { const b = parseFloat(String(r.parameters || r.parameter_size || '').replace(/[^\d.]/g, '')); if (!(b <= 3)) return false; }
  return true;
}
function renderHubCats() {
  const box = $('#hubCats'); if (!box) return;
  const cats = state.advice?.categories || [];
  box.innerHTML = cats.length ? cats.map((c) => `<div class="hub-cat" title="${esc(c.basis)}"><small class="muted">${esc(c.label)}</small><b class="mono">${esc(c.name)}</b>
      <small>${esc(c.why)}</small><small class="muted">${c.installed ? 'Installed' : `Download ${c.download_gb} GB · about ${c.memory_required_gb} GB memory (estimate)`}</small></div>`).join('')
    : '<p class="muted small">Recommendations appear once this computer has been checked.</p>';
}
function renderModelAvail() {
  const box = $('#modelLibAvail'); if (!box) return;
  const a = state.advice;
  renderHubCats();                                                       // 9.0
  if (!a) { box.innerHTML = '<p class="muted small">Checking this computer…</p>'; return; }
  const installed = (r) => r.installed || state.models.list.some((x) => [r.name, ...(r.aliases || [])].some((n) => sameModel(n, x.name)));
  const fits = [a.primary, ...(a.alternatives || [])].filter((r) => r && !installed(r) && hubMatch(r, true));
  const too = (a.incompatible || []).filter((r) => !installed(r) && hubMatch(r, false));
  const row = (r, ok) => `<div class="lib-row${ok ? '' : ' dim'}" data-avail="${esc(r.name)}">
      <div class="lib-main"><span class="lib-title"><b class="mono">${esc(r.name)}</b>${a.primary && r.name === a.primary.name ? '<span class="badge rec">Recommended for this computer</span>' : ''}
        ${ok ? `<span class="badge">${esc(r.mode || '')}${r.comfortable ? '' : ' · may be slow'}</span>` : '<span class="badge">Too large here</span>'}</span>
        <small class="muted">${esc(r.parameters)} · ${esc(r.quantization)} · download ${r.download_gb} GB · needs about ${r.memory_required_gb} GB memory · ${esc(r.license)}</small>
        <small class="opt-use">${esc(r.use || '')}${hubTraits(r.name).length ? ` · ${esc(hubTraits(r.name).join(', '))} (publisher)` : ''}${ok ? '' : ` · ${esc((r.reasons || []).join('; '))}`}</small></div>
      <div class="lib-acts">${ok ? `<button type="button" class="btn btn-primary btn-sm" data-avail-act="pull">Download ${r.download_gb} GB…</button>` : ''}</div></div>`;
  box.innerHTML = (fits.map((r) => row(r, true)).join('') || `<p class="muted small">${hub.q || hub.f.size ? 'No model matches this search or filter.' : 'Every catalog model that fits this computer is already installed.'}</p>`)
    + (too.length ? `<details><summary class="small">Too large for this computer (${too.length})</summary>${too.map((r) => row(r, false)).join('')}</details>` : '');
}

/** 10.3 (P8): the best installed model for each kind of work (GET /models/advice). Shown, never applied: Use picks it for this chat. */
async function renderTaskAdvice() {
  const box = $('#taskAdviceBody'); if (!box) return;
  if (PLATFORM === 'web' || state.apiBase === null || state.remote) { $('#taskAdvice')?.classList.add('hidden'); return; }
  box.innerHTML = '<p class="muted small">Checking your models…</p>';
  let a; try { a = await api('/models/advice', { timeout: 10000 }); } catch (e) { box.innerHTML = `<p class="muted small">Couldn't check your models: ${esc(e.message)}</p>`; return; }
  box.innerHTML = (a.tasks || []).map((t) => `<div class="lib-row"><div class="lib-main"><span class="lib-title"><b>${esc(t.label)}</b>
      ${t.pick ? `<span class="mono">${esc(t.pick.name)}</span>` : '<span class="muted">No installed model suits this</span>'}</span>
      ${t.pick ? `<small class="muted">${esc((t.pick.reasons || []).join(' · '))}</small>` : ''}
      ${t.not_installed ? `<small class="muted">Not installed: ${esc(t.not_installed.name)} (download ${t.not_installed.download_gb} GB) · ${esc(t.not_installed.reason || '')}</small>` : ''}
      ${t.note ? `<small class="muted">${esc(t.note)}</small>` : ''}</div>
      <div class="lib-acts">${t.pick ? `<button type="button" class="btn btn-ghost btn-sm" data-advice-use="${esc(t.pick.name)}" aria-label="Use ${esc(t.pick.name)} for this chat">Use</button>` : ''}</div></div>`).join('')
    || '<p class="muted small">No local models are installed yet.</p>';
  box.querySelectorAll('[data-advice-use]').forEach((b) => b.addEventListener('click', () => pickChatModel(b.dataset.adviceUse)));
}

function renderModelLib() {
  renderModelAvail();
  const m = state.models, list = $('#modelLibList'); if (!list) return;
  $('#modelLibStatus').textContent = m.ollama === false ? (m.error || 'Ollama isn\'t reachable.')
    : m.loading && !m.loaded ? 'Loading…' : `${m.list.length} chat model${m.list.length === 1 ? '' : 's'} installed in Ollama on this computer · default: ${m.def || '–'}`;
  if (m.ollama === false) { list.innerHTML = '<p class="small err">Start Ollama, then press Refresh.</p>'; return; }
  if (m.loaded && !m.list.length) { list.innerHTML = '<p class="muted small">No chat model installed yet. Download one below.</p>'; return; }
  list.innerHTML = m.list.map((x) => {
    const meta = [x.parameter_size, x.quantization, x.family, x.size_gb ? `${x.size_gb} GB` : null].filter(Boolean).join(' · ');
    const caps = (x.capabilities || []).map((c) => `<span class="cap">${esc(c)}</span>`).join('');
    const active = sameModel(x.name, state.chatModel || m.def);
    const adv = adviceFor(x.name), recHere = adv && state.advice.primary && adv.name === state.advice.primary.name;
    return `<div class="lib-row" data-lib="${esc(x.name)}">
      <div class="lib-main"><span class="lib-title"><b class="mono">${esc(x.name)}</b>
        ${x.default ? '<span class="badge">Default</span>' : ''}${active ? '<span class="badge active">Active in this chat</span>' : ''}${x.loaded ? '<span class="badge live">In memory</span>' : ''}${recHere ? '<span class="badge rec">Recommended for this computer</span>' : ''}${adv && adv.mode ? `<span class="badge">${esc(adv.mode)}</span>` : adv && !adv.compatible ? '<span class="badge">Too large here</span>' : ''}</span>
        <small class="muted">${esc(meta || 'Local · Ollama')}${hubTraits(x.name).length ? ` · ${esc(hubTraits(x.name).join(', '))} (publisher)` : ''}</small>
        ${hubMeasured((state.modelSpeed || {})[x.name]) ? `<small class="hub-measured">${esc(hubMeasured(state.modelSpeed[x.name]))}</small>` : ''}
        ${x.use || caps ? `<small class="opt-use">${x.use ? esc(x.use) : ''} ${caps}</small>` : ''}</div>
      <div class="lib-acts">
        ${x.default ? '' : `<button type="button" class="btn btn-ghost btn-sm" data-lib-act="default"${m.locked ? ' disabled' : ''}>Make default</button>`}
        ${x.default ? '' : '<button type="button" class="btn btn-ghost btn-sm danger" data-lib-act="remove">Remove…</button>'}
      </div></div>`;
  }).join('');
}
async function pollModelPulls() {
  clearTimeout(modelLibTimer);
  if ($('#modelLibSheet').classList.contains('hidden')) return;
  let pulls = {};
  try { pulls = (await api('/setup/models/pull', { timeout: 8000 })).pulls || {}; } catch { /* backend busy: try again */ }
  const rows = Object.values(pulls);
  $('#modelLibPulls').innerHTML = rows.map((p) => {
    const pct = p.total ? Math.floor((p.completed / p.total) * 100) : 0;
    const gb = p.total ? ` · ${(p.completed / 1e9).toFixed(2)} / ${(p.total / 1e9).toFixed(2)} GB` : '';
    return `<div class="lib-row" data-pull="${esc(p.model)}"><div class="lib-main"><b class="mono">${esc(p.model)}</b>
      <small class="muted">${esc(p.status)}${p.status === 'downloading' ? ` · ${pct}%${gb}` : ''} · ${esc(p.message || '')}</small>
      ${p.status === 'downloading' ? `<div class="lib-bar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="Download ${esc(p.model)}"><span style="width:${pct}%"></span></div>` : ''}</div>
      <div class="lib-acts">${p.status === 'downloading' ? '<button type="button" class="btn btn-ghost btn-sm" data-pull-act="cancel">Cancel</button>' : ''}</div></div>`;
  }).join('');
  if (rows.some((p) => p.status === 'done' && !state.models.list.some((x) => sameModel(x.name, p.model)))) loadModels().then(renderModelLib);
  if (rows.some((p) => p.status === 'downloading')) modelLibTimer = setTimeout(pollModelPulls, 1500);
}
/* 9.0 Model Hub: online discovery (read-only). Community models from Hugging Face; Download uses the normal confirmed pull. */
async function hubOnlineSearch(q) {
  const box = $('#hubOnline'); box.innerHTML = '<p class="muted small">Searching…</p>';
  try {
    const r = await api(`/models/discover?q=${encodeURIComponent(q)}`, { timeout: 20000 });
    box.innerHTML = r.results.length ? r.results.map((m) => `<div class="lib-row" data-hf="${esc(m.repo)}"><div class="lib-main"><b class="mono">${esc(m.repo)}</b>
      <small class="muted">${esc(m.license || 'licence not stated')} · ${Number(m.downloads || 0).toLocaleString()} downloads · ${esc(m.trust)}</small></div>
      <div class="lib-acts"><button type="button" class="btn btn-ghost btn-sm" data-hf-act="files">Files…</button></div></div>`).join('')
      : '<p class="muted small">No GGUF models match.</p>';
  } catch (e) { box.innerHTML = `<p class="small err">${esc(e.message)}</p>`; }
}
async function hubOnlineFiles(row) {
  const repo = row.dataset.hf; let out = row.querySelector('.hf-files');
  if (!out) { out = document.createElement('div'); out.className = 'hf-files'; row.querySelector('.lib-main').appendChild(out); }
  out.innerHTML = '<small class="muted">Reading the files…</small>';
  try {
    const r = await api(`/models/discover/files?repo=${encodeURIComponent(repo)}`, { timeout: 20000 });
    out.innerHTML = r.files.map((f) => `<div class="hf-file"><small class="mono">${esc(f.file)}</small> <small class="muted">${f.size_gb} GB · ${esc(f.why)}${f.sha256 ? ` · sha256 ${esc(f.sha256.slice(0, 12))}…` : ''}</small>
      ${f.ollama_name ? `<button type="button" class="btn btn-ghost btn-sm" data-hf-pull="${esc(f.ollama_name)}" data-hf-gb="${f.size_gb}" ${f.fits ? '' : 'disabled title="Too large for this computer"'}>Download ${f.size_gb} GB…</button>` : ''}</div>`).join('')
      || '<small class="muted">No single-file GGUF models here.</small>';
  } catch (e) { out.innerHTML = `<small class="err">${esc(e.message)}</small>`; }
}

function bindModelLib() {
  $('#hubOnlineForm')?.addEventListener('submit', (e) => { e.preventDefault(); const q = $('#hubOnlineQ').value.trim(); if (q) hubOnlineSearch(q); });   // 9.0
  $('#hubOnline')?.addEventListener('click', async (e) => {
    const f = e.target.closest('[data-hf-act="files"]'); if (f) { hubOnlineFiles(f.closest('[data-hf]')); return; }
    const p = e.target.closest('[data-hf-pull]'); if (!p) return;
    const name = p.dataset.hfPull;
    if (!confirm(`Download ${name}?\n\nAbout ${p.dataset.hfGb} GB from Hugging Face (a community upload, not verified by Abhify). Ollama checks each file's digest. Your installed models are kept.`)) return;
    try { await api('/setup/models/pull', { method: 'POST', body: { model: name, confirm: true }, timeout: 20000 }); toast(`Downloading ${name}…`, 5000, 'info'); pollModelPulls(); }
    catch (err) { toast(`Not started: ${err.message}`, 8000, 'err'); }
  });
  $('#hubSearch')?.addEventListener('input', (e) => { hub.q = e.target.value.trim(); renderModelAvail(); });   // 9.0 Model Hub
  $$('[data-hub-f]').forEach((b) => b.addEventListener('click', () => {
    const f = b.dataset.hubF; hub.f.has(f) ? hub.f.delete(f) : hub.f.add(f); b.setAttribute('aria-pressed', String(hub.f.has(f))); b.classList.toggle('active', hub.f.has(f)); renderModelAvail();
  }));
  $('#modelLibRefresh').addEventListener('click', () => loadModels(true).then(() => { renderModelLib(); toast('Model list refreshed'); }));
  $('#taskAdvice')?.addEventListener('toggle', (e) => { if (e.target.open) renderTaskAdvice(); });   // 10.3 (P8): checked when opened
  $('#modelLibSetup').addEventListener('click', () => { closeSheet('modelLibSheet'); $('#rerunSetup').click(); });
  $('#modelLibList').addEventListener('click', async (e) => {
    const act = e.target.closest('[data-lib-act]')?.dataset.libAct, name = e.target.closest('[data-lib]')?.dataset.lib;
    if (!act || !name) return;
    if (act === 'default') {
      try {
        const r = await api('/models/default', { method: 'PUT', body: { model: name } });
        Object.assign(state.models, { list: r.models || [], def: r.default }); renderModelChip(); renderModelLib();
        toast(`Default model switched to ${r.default}. New chats use it.`);
      } catch (err) { toast(`Default not changed: ${err.message}`, 7000); }
    } else if (act === 'remove') {
      if (!confirm(`Remove ${name} from Ollama on this computer?\n\nIt frees its disk space; you can download it again later. Chats that used it switch to the default model.`)) return;
      try {
        const r = await api(`/models/${encodeURIComponent(name)}?confirm=true`, { method: 'DELETE', timeout: 60000 });
        Object.assign(state.models, { list: r.models || [], def: r.default });
        if (sameModel(state.chatModel, name)) setThreadModel(null);
        renderModelChip(); renderModelLib(); toast(`Removed ${r.deleted}`);
      } catch (err) { toast(`Not removed: ${err.message}`, 7000); }
    }
  });
  $('#modelLibAvail')?.addEventListener('click', async (e) => {
    if (!e.target.closest('[data-avail-act="pull"]')) return;
    const name = e.target.closest('[data-avail]').dataset.avail;
    const r = [state.advice?.primary, ...(state.advice?.alternatives || [])].find((x) => x && x.name === name);
    if (!r || !confirm(`Download ${name} (${r.download_gb} GB) with Ollama?\n\nIt needs about ${r.memory_required_gb} GB of memory when used and is stored by Ollama on this computer. Licence: ${r.license}.\nYou can cancel; a cancelled download resumes later.`)) return;
    try { await api('/setup/models/pull', { method: 'POST', body: { model: name, confirm: true } }); toast(`Downloading ${name}…`); pollModelPulls(); }
    catch (err) { toast(`Download not started: ${err.message}`, 8000); }
  });
  $('#modelLibPull').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = $('#modelLibName').value.trim();
    if (!/^[A-Za-z0-9._:\-/]+$/.test(name)) { toast('Type an Ollama model name, e.g. llama3.2:3b'); return; }
    if (!confirm(`Download ${name} with Ollama?\n\nIt can be several GB and is stored by Ollama on this computer. You can cancel; a cancelled download resumes later.`)) return;
    try {
      await api('/setup/models/pull', { method: 'POST', body: { model: name, confirm: true } });
      $('#modelLibName').value = ''; toast(`Downloading ${name}…`); pollModelPulls();
    } catch (err) { toast(`Download not started: ${err.message}`, 8000); }
  });
  $('#modelLibPulls').addEventListener('click', async (e) => {
    if (!e.target.closest('[data-pull-act="cancel"]')) return;
    const name = e.target.closest('[data-pull]').dataset.pull;
    try { await api('/setup/models/pull/cancel', { method: 'POST', body: { model: name } }); toast(`Stopped ${name}. Download again to resume.`); }
    catch (err) { toast(`Couldn't stop it: ${err.message}`); }
    setTimeout(pollModelPulls, 400);
  });
}

/** Settings → Default chat model (PC only): the installed chat models, saved with PUT /models/default. */
function renderDefaultModelSetting() {
  const f = $('#defaultModelField'), m = state.models;
  const show = state.engine !== 'device' && !state.remote && m.loaded && !m.forbidden;
  f.classList.toggle('hidden', !show);
  if (!show) return;
  const sel = $('#setModel');
  sel.innerHTML = m.list.map((x) => `<option value="${esc(x.name)}" ${x.default ? 'selected' : ''}>${esc(x.name)}${x.parameter_size ? ` · ${esc(x.parameter_size)}` : ''}${ollamaWhere(x)}</option>`).join('');
  sel.disabled = !m.list.length || m.locked;
  $('#setModelInfo').textContent = m.ollama === false ? (m.error || 'Ollama isn\'t reachable.')
    : !m.list.length ? 'No chat model installed. Install one in Models & setup.'
    : m.locked ? 'Set by the LLM_MODEL environment variable on this computer.' : 'Used when you start a new chat. Each chat can pick another model from the chat.';
  renderModelRecommendation();                                          // 9.0 (owner): a better model for this computer, if any
}
/** 9.0: under the default model, the best model for this computer when it isn't installed yet (from the verified catalog and
 *  the hardware rules; estimates, never benchmarks). Shown whenever a newer catalog or a hardware change makes one available. */
async function renderModelRecommendation() {
  const info = $('#setModelInfo'); if (!info || state.engine === 'device' || state.remote) return;
  if (!state.advice) { try { state.advice = await api('/setup/advice', { timeout: 30000 }); } catch { return; } }
  const best = (state.advice.categories || []).find((c) => c.category === 'best');
  $('#modelRecNote')?.remove();
  if (!best || best.installed) return;
  const p = document.createElement('small'); p.id = 'modelRecNote'; p.className = 'muted model-rec';
  p.innerHTML = `💡 A better model for this computer is available: <b class="mono">${esc(best.name)}</b> (${esc(best.why)}; download ${best.download_gb} GB). <a href="#" id="modelRecOpen">Open AI models</a>`;
  info.after(p);
  $('#modelRecOpen').addEventListener('click', (e) => { e.preventDefault(); openModelLib(); });
}
async function saveDefaultModel() {
  const sel = $('#setModel'), m = state.models;
  if ($('#defaultModelField').classList.contains('hidden') || sel.disabled || !sel.value) return;
  if (m.list.find((x) => x.default)?.name === sel.value) return;
  try {
    const r = await api('/models/default', { method: 'PUT', body: { model: sel.value } });
    Object.assign(state.models, { list: r.models || [], def: r.default });
    renderModelChip(); toast(`Default chat model: ${r.default}`);
  } catch (e) { toast(`Default model not changed: ${e.message}`); }
}

async function loadChatHistory() {
  await state.ready;                       // the tab can open before the first connection check finishes
  restoreThreadModel();                    // dev.8: this chat's model choice (kept in this browser)
  try { const p = JSON.parse(store.get('abhify_project') || 'null'); if (p?.id && state.threadId) setChatProject(p); } catch { /* none */ }
  if (state.engine === 'device') return loadDeviceHistory();
  if (!state.threadId || state.apiBase === null) return;
  try {
    const conv = await api(`/conversations/${encodeURIComponent(state.threadId)}?limit=50`), { messages } = conv;
    if ('model' in conv) setThreadModel(conv.model);        // 7.0: switching conversations restores their model (from the backend)
    messages.forEach((m, i) => {
      const last = i === messages.length - 1, q = i > 0 && messages[i - 1].role === 'user' ? messages[i - 1].content : '';
      const by = m.model && m.model !== 'abhify' ? m.model : null;   // the model that wrote it (7.0); app replies have none
      addMsg(m.role === 'user' ? 'user' : 'bot', m.role === 'user' ? esc(m.content)
        : m.model === 'abhify' ? `<div class="app-reply" role="status">${md(m.content)}</div>`
        : botHtml(m.content, m.tools, m.sources, by) + msgTools(m.content, { text: q, regen: last }));
    });
  } catch { /* offline: keep the welcome message only */ }
}

function newChat(project = null) {
  lastTurn = null;                                                     // 10.3: follow-ups refer to this chat only
  state.threadId = null; store.set(LS.thread, ''); store.set(LS.deviceThread, '');
  state.chatModel = null; renderModelChip();                                   // new chats start on the default model
  clearChatFiles();                                                            // 8.11: a new chat starts without files
  setChatProject(project?.id ? project : null);                               // a new chat is outside any project unless started from one
  $('#chatLog').querySelectorAll('.msg').forEach((m, i) => { if (i > 0) m.remove(); });   // keep the welcome bubble
  toast('New conversation started');
}

async function loadPreferences() {
  if (state.apiBase === null) return;
  try {
    const p = await api('/preferences');
    if (p.user_name && !displayName() && !['there', 'Abhi'].includes(p.user_name)) { state.userName = p.user_name; setNameUI(); if (current === 'home') renderHome(); }
  } catch { /* keep local name */ }
}

/* -- sheet helpers -- */
/* 10.0 dev.5 (approved plan 2.6): every sheet is a real dialog: it is marked modal, focus moves into it when it opens,
   Tab and Shift+Tab stay inside the top one, and focus returns to where you were when it closes. */
const SHEET_RETURN = new Map();
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type=hidden]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
function openSheet(id) {
  const el = $(`#${id}`); if (!el) return;
  if (el.classList.contains('hidden')) SHEET_RETURN.set(id, document.activeElement);
  el.classList.remove('hidden');
  const dlg = el.querySelector('[role="dialog"]') || el;
  dlg.setAttribute('aria-modal', 'true');
  setTimeout(() => {
    if (dlg.contains(document.activeElement)) return;
    const head = dlg.querySelector('h2'), first = [...dlg.querySelectorAll(FOCUSABLE)].find((x) => x.offsetParent !== null);
    if (head) { head.setAttribute('tabindex', '-1'); head.focus({ preventScroll: true }); } else first?.focus({ preventScroll: true });
  }, 0);
}
function closeSheet(id) {
  const el = $(`#${id}`); if (!el) return;
  el.classList.add('hidden');
  const back = SHEET_RETURN.get(id); SHEET_RETURN.delete(id);
  if (back && document.contains(back) && back.offsetParent !== null) back.focus({ preventScroll: true });
}
document.addEventListener('keydown', (e) => {                       // keep Tab inside the open dialog on top
  if (e.key !== 'Tab') return;
  const open = [...document.querySelectorAll('.sheet-backdrop:not(.hidden)')].pop(); if (!open) return;
  const items = [...open.querySelectorAll(FOCUSABLE)].filter((x) => x.offsetParent !== null); if (!items.length) return;
  const first = items[0], last = items[items.length - 1];
  if (!open.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
  else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
});
function adminError(e) {
  return /only allowed from the computer/i.test(e.message)
    ? 'This action only works on the computer running Abhify.AI.' : e.message;
}
const gb = (n) => (n == null ? '?' : `${n} GB`);
const stat = (k, v, cls = '') => `<div class="stat ${cls}"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`;

/* -- first-run setup wizard -- */
const setup = { diag: null, profiles: null, polling: null, pullStatus: {}, testMsg: '', autoPlan: null, autoTimer: null };

async function openSetup() {
  if (sessionStorage.getItem('abhify_setup_skipped')) return;
  openSheet('setupSheet');
  $('#setupBody').innerHTML = skeleton(2) + '<p class="empty">Checking this computer…</p>';
  await refreshSetup();
}

async function refreshSetup() {
  try {
    [setup.diag, setup.profiles, setup.advice] = await Promise.all([api('/system/diagnostics'), api('/setup/profiles'),
      api('/setup/advice', { timeout: 30000 }).catch(() => null)]);       // 7.0.2: hardware-aware recommendation (read-only)
  } catch (e) {
    $('#setupBody').innerHTML = `<p class="empty">⚠️ Can't reach the Abhify.AI backend (${esc(e.message)}).<br>Start it with start.bat, then reopen this window.</p>`;
    return;
  }
  renderSetup();
}

function renderSetup() {
  const d = setup.diag, P = setup.profiles, rec = d.recommended_profile.profile;
  const gpu = d.gpus.length ? d.gpus.map((g) => `${g.name} (${g.vram_gb} GB)`).join(', ') : 'No NVIDIA GPU, CPU mode';
  const ol = d.ollama;
  const active = P.profiles[P.active] || P.profiles.balanced;
  const pulling = Object.values(setup.pullStatus).find((p) => p.status === 'downloading');

  let dl = '';
  if (!ol.reachable) {
    dl = `<p>⚠️ <b>Ollama isn't running.</b> ${ol.installed ? 'Start the Ollama app' : 'Install it from <a href="https://ollama.com/download" target="_blank" rel="noopener">ollama.com/download</a>, then start it'} and press Re-check.</p>
          <button class="btn btn-ghost" data-setup="recheck">↻ Re-check</button>`;
  } else if (active.missing.length) {
    dl = active.disk.map((c) => (c.ok
      ? `<div class="row"><span class="grow">${esc(c.model)}: about <b>${c.estimated_download_gb} GB</b> download (${c.free_gb} GB free)</span>
         <button class="btn btn-primary btn-sm" data-setup="pull" data-model="${esc(c.model)}" ${pulling ? 'disabled' : ''}>Download</button></div>`
      : `<p class="stat bad">❌ ${esc(c.model)} needs about ${c.required_free_gb} GB free in ${esc(c.models_dir)}, but only ${c.free_gb} GB is available. Free up space or choose a smaller profile.</p>`)).join('');
    if (pulling) {
      const pct = pulling.total ? Math.round((100 * pulling.completed) / pulling.total) : 0;
      dl += `<p class="small">Downloading ${esc(pulling.model)}: ${esc(pulling.message)} ${pct ? pct + '%' : ''}</p>
             <div class="progress-line"><span style="width:${pct}%"></span></div>`;
    }
  } else {
    dl = `<p>✅ All models for <b>${esc(active.label)}</b> are installed.</p>`;
  }

  $('#setupBody').innerHTML = `
    <div class="step"><h3>⚡ Set up automatically</h3>
      <p class="small">Abhify.AI picks the AI that fits this computer, downloads it once, checks that it really works, and then runs without internet.</p>
      <div class="row"><button class="btn btn-primary btn-sm" data-setup="auto-plan">See what will be installed</button></div>
      <div id="autoBox"></div></div>
    <div class="step"><h3>1 · This computer</h3><div class="stats">
      ${stat('System', `${d.os.system} ${d.os.release} (${d.os.arch})`)}
      ${stat('CPU', `${d.cpu.logical_cores} threads`)}
      ${stat('RAM', d.ram.total_gb ? `${d.ram.total_gb} GB (${d.ram.available_gb} free)` : 'unknown')}
      ${stat('GPU', gpu, d.gpus.length ? 'ok' : 'warn')}
      ${stat('Free disk (models)', gb(d.disk.models_free_gb), d.disk.models_free_gb < 6 ? 'warn' : 'ok')}
      ${stat('Ollama', ol.reachable ? `running ${ol.version || ''}` : 'not running', ol.reachable ? 'ok' : 'bad')}
    </div></div>
    ${adviceHtml(setup.advice)}
    <div class="step"><h3>2b · Or choose a preset</h3>
      <p class="muted small">Preset: <b>${esc(P.profiles[rec].label)}</b> (${esc(d.recommended_profile.reason)}). You can change this later.</p>
      <div class="profiles">${Object.entries(P.profiles).map(([k, p]) => `
        <button class="profile ${k === P.active ? 'active' : ''}" data-setup="profile" data-profile="${k}">
          <b>${esc(p.label)}</b>${k === rec ? '<span class="badge rec">Recommended</span>' : ''}${p.installed ? '<span class="badge">Installed</span>' : ''}
          <div class="small muted">${esc(p.llm)} + ${esc(p.embed)} · ~${p.download_gb.toFixed(1)} GB</div>
          <div class="small">${esc(p.note)}</div>
        </button>`).join('')}</div></div>
    <div class="step"><h3>3 · Download</h3>${dl}
      <p class="muted small">Models download once and then work offline. Nothing downloads unless you click.</p></div>
    <div class="step hidden" id="setupProvidersStep"><h3>5 · Cloud AI (optional)</h3>
      <p class="small">Abhify.AI works fully with your local models. If you also have a Gemini, Groq or OpenRouter key, add it here: it is tested before it is saved. You can skip this and add one later in Settings → AI providers.</p>
      <div id="setupProviders"></div>
      <div class="row"><button type="button" class="btn btn-ghost btn-sm" id="setupProvidersSkip">Skip: use only local AI</button></div></div>
    <div class="step"><h3>4 · Test</h3>
      <button class="btn btn-ghost" data-setup="test" ${!ol.reachable || active.missing.length ? 'disabled' : ''}>▶ Run a quick test</button>
      <span class="small" id="setupTest">${setup.testMsg}</span></div>`;
  $('#setupFinish').disabled = !(ol.reachable && !active.missing.length);
  renderSetupProviders();                                           // 7.1: optional, skippable
}

/* 7.0.2: "Your computer is ready. We recommend this AI model for your hardware." Facts are labelled verified / estimate /
   not available (backend hardware_advisor.py); nothing downloads or changes until the user chooses. */
function adviceHtml(a) {
  if (!a) return '';
  const SRC = { verified: 'verified', estimate: 'estimate', unavailable: 'not available' };
  const facts = (a.device || []).map((f) => `<li><span class="muted">${esc(f.label)}:</span> ${esc(String(f.value))} <span class="fact-src ${esc(f.source)}">${esc(SRC[f.source] || f.source)}</span></li>`).join('');
  const card = (r, primary) => `<div class="lib-row${primary ? ' rec-primary' : ''}"><div class="lib-main">
      <span class="lib-title"><b class="mono">${esc(r.name)}</b>${primary ? '<span class="badge rec">Recommended</span>' : ''}${r.installed ? '<span class="badge">Installed</span>' : ''}${r.mode ? `<span class="badge live">${esc(r.mode)}</span>` : ''}</span>
      <small class="muted">${esc(r.parameters)} · ${esc(r.quantization)} · ${r.installed ? 'already installed, no download' : `${esc(r.download_gb)} GB download`} · needs about ${esc(r.memory_required_gb)} GB of memory · ${esc(r.license)}</small>
      <small class="opt-use">${esc(r.use)}${primary && a.primary.why ? ` · ${esc(a.primary.why)}` : ''}</small></div>
      <div class="lib-acts">${r.installed
        ? `<button type="button" class="btn ${primary ? 'btn-primary' : 'btn-ghost'} btn-sm" data-setup="use-model" data-model="${esc(r.name)}">Use this model</button>`
        : `<button type="button" class="btn ${primary ? 'btn-primary' : 'btn-ghost'} btn-sm" data-setup="advice-pull" data-model="${esc(r.name)}" data-gb="${esc(r.download_gb)}">Download…</button>`}</div></div>`;
  const emb = a.embedding && !a.embedding.installed
    ? `<p class="small">Document search also needs <b>${esc(a.embedding.name)}</b> (${esc(a.embedding.download_gb)} GB). <button type="button" class="btn btn-ghost btn-sm" data-setup="advice-pull" data-model="${esc(a.embedding.name)}" data-gb="${esc(a.embedding.download_gb)}">Download…</button></p>` : '';
  return `<div class="step" id="adviceStep"><h3>2 · Recommended AI model for this computer</h3>
      <details class="device-facts"><summary class="small">What Abhify.AI found on this computer</summary><ul class="facts">${facts}</ul></details>
      ${a.primary ? `<p class="small"><b>Your computer is ready.</b> We recommend this model for your hardware:</p>${card(a.primary, true)}`
        : `<p class="small err">No catalog model fits this computer: ${esc((a.incompatible[0] || {}).reasons?.join('; ') || 'not enough memory or disk')}.</p>`}
      ${!a.ollama.reachable ? `<p class="small">⚠️ Ollama isn't running, so downloads and the test need it first (see Download below).</p>` : ''}
      ${emb}
      ${(a.alternatives || []).length ? `<details><summary class="small">Other compatible models (${a.alternatives.length})</summary>${a.alternatives.map((r) => card(r, false)).join('')}</details>` : ''}
      ${(a.incompatible || []).length ? `<details><summary class="small">Not suitable here (${a.incompatible.length})</summary><ul class="facts">${a.incompatible.map((r) => `<li><b class="mono">${esc(r.name)}</b>: ${esc(r.reasons.join('; '))}</li>`).join('')}</ul></details>` : ''}
      <p class="muted small">${esc(a.note)} "Use this model" first runs a real test answer on this computer; only if it answers does it become your default.</p>
      <span class="small" id="adviceMsg">${setup.adviceMsg || ''}</span></div>`;
}

async function setupAction(el) {
  const a = el.dataset.setup;
  try {
    if (a === 'use-model') {
      const m = el.dataset.model;
      setup.adviceMsg = `Testing ${m} with a real answer on this computer…`; renderSetup();
      const r = await api('/setup/use-model', { method: 'POST', body: { model: m }, timeout: 240000 });
      setup.adviceMsg = r.ok ? `✅ ${r.model} answered in ${r.test.seconds} s and is now your default model.` : `❌ ${r.model} didn't pass the test: ${r.test?.error || r.error}. Your default is still ${r.default}.`;
      if (r.ok) { toast(`Model switched to ${r.model}`); loadModels(); }
      await refreshSetup(); return;
    }
    if (a === 'advice-pull') {
      const m = el.dataset.model;
      if (!confirm(`Download ${m}?

About ${el.dataset.gb} GB, downloaded once from the Ollama registry and stored by Ollama on this computer. You can cancel; a cancelled download resumes later.`)) return;
      await api('/setup/models/pull', { method: 'POST', body: { model: m, confirm: true } });
      setup.adviceMsg = `Downloading ${m}… (progress below)`; pollPull(); renderSetup(); return;
    }
    if (a === 'recheck') await refreshSetup();
    else if (a === 'profile') {
      await api('/setup/profile', { method: 'POST', body: { profile: el.dataset.profile } });
      setup.testMsg = ''; await refreshSetup();
    } else if (a === 'pull') {
      const m = el.dataset.model;
      const c = setup.profiles.profiles[setup.profiles.active].disk.find((x) => x.model === m);
      if (!confirm(`Download ${m}?\n\nAbout ${c.estimated_download_gb} GB will be downloaded once and stored by Ollama in:\n${c.models_dir}`)) return;
      await api('/setup/models/pull', { method: 'POST', body: { model: m, confirm: true } });
      pollPull();
    } else if (a === 'auto-plan') {
      renderAutoPlan(await api('/setup/plan'));
    } else if (a === 'auto-start') {
      const p = setup.autoPlan;
      if (!confirm(`Start automatic setup?\n\nAbout ${p.download_gb} GB will be downloaded once:\n${p.components.filter((c) => c.action !== 'ok').map((c) => `• ${c.label}`).join('\n')}\n\nYou can pause or cancel at any time; nothing already downloaded is lost.`)) return;
      await api('/setup/auto', { method: 'POST', body: { confirm: true } });
      pollAuto();
    } else if (a === 'auto-pause' || a === 'auto-cancel') {
      await api(`/setup/auto/${a === 'auto-pause' ? 'pause' : 'cancel'}`, { method: 'POST' });
    } else if (a === 'test') {
      $('#setupTest').textContent = ' Testing… (the first run loads the model and can take a minute)';
      const r = await api('/setup/test', { method: 'POST', timeout: 200000 });
      setup.testMsg = r.ok ? ` ✅ Working: answered in ${r.seconds}s` : ` ❌ ${esc(r.error)}`;
      $('#setupTest').innerHTML = setup.testMsg;
    }
  } catch (e) { toast(adminError(e)); }
}

function renderAutoPlan(p) {
  setup.autoPlan = p;
  const rows = p.components.map((c) => `<li>${c.action === 'ok' ? '✅' : '⬇️'} ${esc(c.label)}${c.download_gb ? ` · ~${c.download_gb} GB` : ''}${c.action === 'start' ? ' · will be started' : ''}</li>`).join('');
  const disk = p.disk.models ? `Models need ~${p.disk.models.required_free_gb} GB free (${p.disk.models.free_gb} GB free).` : '';
  $('#autoBox').innerHTML = `
    <p class="small">Recommended for this computer: <b>${esc(p.profile_label)}</b> (${esc(p.reason)}).</p>
    <ul class="small">${rows}</ul>
    <p class="small">${p.nothing_to_do ? 'Everything is already installed.' : `Download: about <b>${p.download_gb} GB</b>, once. ${esc(disk)} Internet is needed only for this step.`}</p>
    ${p.problems.length ? `<p class="small bad">⚠️ ${p.problems.map(esc).join('<br>⚠️ ')}</p>` : ''}
    <div class="row"><button class="btn btn-primary btn-sm" data-setup="auto-start" ${p.ready_to_start ? '' : 'disabled'}>${p.nothing_to_do ? 'Check and finish' : 'Start automatic setup'}</button>
      <button class="btn btn-ghost btn-sm" data-setup="auto-plan">↻ Re-check</button></div>`;
}

function pollAuto() {
  clearInterval(setup.autoTimer);
  const tick = async () => {
    let j;
    try { j = await api('/setup/auto'); } catch { return; }
    const pct = j.progress && j.progress.total ? Math.round((100 * j.progress.done) / j.progress.total) : null;
    const running = j.status === 'running';
    $('#autoBox').innerHTML = `
      <p class="small"><b>${esc(j.status === 'done' ? '✅ Done' : j.status === 'failed' ? '❌ Stopped' : j.status === 'paused' ? '⏸ Paused' : j.status === 'cancelled' ? '⏹ Cancelled' : '⏳ Working')}</b> · ${esc(j.message || '')}</p>
      ${pct !== null && running ? `<div class="progress-line"><span style="width:${pct}%"></span></div><p class="small">${pct}%</p>` : ''}
      ${j.error ? `<p class="small bad">${esc(j.error)}</p>` : ''}
      <div class="row">${running ? '<button class="btn btn-ghost btn-sm" data-setup="auto-pause">⏸ Pause</button><button class="btn btn-ghost btn-sm danger" data-setup="auto-cancel">Cancel</button>'
        : j.status === 'done' ? '' : '<button class="btn btn-primary btn-sm" data-setup="auto-plan">↻ Resume / retry</button>'}</div>`;
    if (!running) { clearInterval(setup.autoTimer); if (j.status === 'done') { toast('✅ Setup complete'); refreshSetup(); checkConnection(); } }
  };
  tick(); setup.autoTimer = setInterval(tick, 1500);
}

function pollPull() {
  clearInterval(setup.polling);
  setup.polling = setInterval(async () => {
    try {
      setup.pullStatus = (await api('/setup/models/pull')).pulls;
      const list = Object.values(setup.pullStatus);
      if (!list.some((p) => p.status === 'downloading')) {
        clearInterval(setup.polling);
        const failed = list.find((p) => p.status === 'failed');
        if (failed) toast(`Download failed: ${failed.message}`);
        await refreshSetup();
      } else renderSetup();
    } catch { clearInterval(setup.polling); }
  }, 1500);
}

async function finishSetup() {
  try { await api('/setup/complete', { method: 'POST' }); } catch (e) { toast(adminError(e)); return; }
  closeSheet('setupSheet'); toast('🎉 Abhify.AI is ready!');
  state.apiBase = null; await checkConnection();
}

/* -- 7.3 M1: Privacy Center (unified consent) -- */
let consentModule = null;
async function consentMod() { consentModule ??= await import('./consent.js'); return consentModule; }
/** The Web app and on-device mode keep their choices in this browser; the Windows app keeps them on the computer. */
function consentIsLocal() { return PLATFORM === 'web' || state.engine === 'device'; }
async function consentView() {
  if (consentIsLocal()) return (await consentMod()).view();
  return api('/privacy/consent');
}
async function openPrivacy() {
  closeSheet('settingsSheet'); closePages(); openSheet('privacySheet');
  $('#privacyWhere').textContent = consentIsLocal()
    ? 'What each part of Abhify.AI may use. Saved in this browser only; changes apply to the next answer.'
    : 'What each part of Abhify.AI may use. Saved on this computer; changes apply to the next answer.';
  $('#privacyBody').innerHTML = skeleton(1);
  try { renderPrivacy(await consentView()); }
  catch (e) { $('#privacyBody').innerHTML = stateHtml('error', 'Privacy Center needs the Abhify.AI app', esc(e.message)); }
}
const CONSENT_MODULE_ICON = { Assistant: '💬', Study: '🎓', Tasks: '✅', 'Online AI': '🌐', Search: '🔍', Backups: '💾', Voice: '🎙' };
/** 7.3.2: "Set by: you · 26 Nov 2026, 14:05" (who set the current value, and when). */
function consentOrigin(c) {
  const when = c.changed_at ? ' · ' + new Date(c.changed_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '';
  return `Set by: ${c.set_by || 'kept from the previous version'}${when}`;
}
/** 7.3.2 permission review: on / off / sensitive / recent changes. Pure (from a consent view). */
function privacyReviewHtml(v) {
  const on = v.cells.filter((c) => c.value === true), off = v.cells.filter((c) => c.value === false), open = v.cells.filter((c) => c.value === null);
  const sens = on.filter((c) => c.sensitive);
  const title = (id) => { const c = v.cells.find((x) => x.id === id); return c ? `${c.module}: ${c.title}` : id; };
  const recent = (v.recent_changes || []).map((e) => `<li>${esc(new Date(e.t).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }))}: ${e.action === 'grant' ? 'allowed' : 'turned off'} ${esc(title(e.cell))}</li>`).join('');
  return `<div class="consent-review" role="region" aria-label="Review your permissions"><h3 class="set-h">🔎 Review your permissions</h3>
    <p>On: ${on.length} · Off: ${off.length}${open.length ? ` · Not decided: ${open.length}` : ''}</p>
    ${sens.length ? `<p class="muted small">Sensitive and on: ${sens.map((c) => esc(`${c.module}: ${c.title}`)).join(', ')}</p>` : ''}
    ${recent ? `<ul class="consent-never">${recent}</ul>` : '<p class="muted small">No changes in the last 30 days.</p>'}</div>`;
}
/** Pure: the Privacy Center from a consent view ({status, cells, undecided, memory_on, never_online}). */
function privacyHtml(v) {
  if (v.status !== 'ok') return `<div class="ctx-line ctx-warn" role="alert">⚠️ Your privacy settings couldn't be read, so none of your personal data is used anywhere until you reset them.
    <button type="button" class="btn btn-sm btn-primary" data-consent-reset="1">Reset to safe defaults</button></div>`;
  const groups = {};
  for (const c of v.cells) (groups[c.module] ||= []).push(c);
  const rows = privacyReviewHtml(v) + Object.entries(groups).map(([mod, cells]) => `<h3 class="set-h">${CONSENT_MODULE_ICON[mod] || ''} ${esc(mod)}</h3>` + cells.map((c) => {
    const off = (c.needs_memory_switch && !v.memory_on ? '<small class="muted"> · not used while long-term memory is off (Memory &amp; history)</small>' : '')
      + `<br><small class="muted">${c.sensitive ? 'Sensitive · ' : ''}${esc(consentOrigin(c))}</small>`;
    if (c.value === null) {
      return `<div class="field consent-ask" role="group" aria-label="${esc(c.title)}"><span><strong>${esc(c.title)}</strong>: not decided yet, so it isn't used.<br><small class="muted">${esc(c.detail)}</small>${off}</span>
        <div class="row"><button type="button" class="btn btn-sm btn-primary" data-consent-choose="${esc(c.id)}" data-value="1">Allow</button>
        <button type="button" class="btn btn-sm btn-ghost" data-consent-choose="${esc(c.id)}" data-value="0">Don't allow</button></div></div>`;
    }
    return `<label class="field check"><input type="checkbox" data-consent="${esc(c.id)}"${c.value ? ' checked' : ''}><span><strong>${esc(c.title)}</strong><br><small class="muted">${esc(c.detail)}</small>${off}</span></label>`;
  }).join('')).join('');
  const never = (v.never_online || []).map((x) => `<li>🔒 ${esc(x)}</li>`).join('');
  const info = (v.info || []).map((r) => `<li>${CONSENT_MODULE_ICON[r.module] || 'ℹ'} <strong>${esc(r.title)}</strong>: ${esc(r.detail)}</li>`).join('');
  return rows + (info ? `<h3 class="set-h">ℹ Not a switch</h3><ul class="consent-never">${info}</ul>` : '') + `<h3 class="set-h">🌐 Never sent online</h3><ul class="consent-never">${never}</ul>`
    + (v.platform === 'web' ? '' : '<p class="muted small">Online AI providers (if you add one) receive only your question, earlier answers from online models and public live information (news, web, weather, exchange rates).</p>');
}
function renderPrivacy(v) { $('#privacyBody').innerHTML = privacyHtml(v); }
async function changeConsent(cell, value) {
  try {
    const v = consentIsLocal() ? (await consentMod()).setGrant(cell, value)
      : await api('/privacy/consent', { method: 'PUT', body: { cell, value } });
    renderPrivacy(v);
    toast(value ? '✅ Allowed. It applies to the next answer.' : '🔒 Not allowed any more. It applies to the next answer.');
  } catch (e) { toast(adminError(e)); try { renderPrivacy(await consentView()); } catch { /* shown on next open */ } }
}
async function resetConsent() {
  try {
    const v = consentIsLocal() ? (await consentMod()).reset() : await api('/privacy/consent/reset?confirm=true', { method: 'POST' });
    renderPrivacy(v); toast('Privacy choices reset to safe defaults.');
  } catch (e) { toast(adminError(e)); }
}

/* -- memory & history manager -- */
async function openMemory() {
  closeSheet('settingsSheet'); closePages(); openSheet('memorySheet');
  $('#memoryList').innerHTML = skeleton(4, 'list');
  const local = consentIsLocal();
  ['#prefMemory', '#prefHistory', '#prefRetention'].forEach((s) => { const l = $(s)?.closest('label'); if (l) l.hidden = local; });
  if (local && $('#prefEarlierChats')) $('#prefEarlierChats').checked = store.get(LS.earlierChats) !== '0';     // 9.6 dev.2: this browser's
  if (local && $('#prefUnusedReview')) $('#prefUnusedReview').value = String(Number(store.get(LS.unusedReview) || 0));   // 9.6 dev.3
  try {
    if (!local) {
      const prefs = await api('/preferences');
      $('#prefMemory').checked = prefs.memory_enabled;
      $('#prefEarlierChats').checked = prefs.earlier_chats_context !== false;
      if ($('#prefUnusedReview')) $('#prefUnusedReview').value = String(prefs.memory_unused_review_days || 0);
      $('#prefHistory').checked = prefs.save_history;
      $('#prefRetention').value = String(prefs.history_retention_days);
    }
    await refreshMemories();
  } catch (e) { $('#memoryList').innerHTML = failState(e, 'Memory', false, { label: 'Try again', attr: 'data-mem-retry' }); }   // 10.4.0-dev.2: offline or an error, with Try again
}

/* -- 7.3.3 personal memory management: one adapter (the computer's API, or this browser's store for the Web app) -- */
let memoryCoreModule = null;
async function memCore() { memoryCoreModule ??= await import('./memory-core.js'); return memoryCoreModule; }
const MEM_EVENTS = 'abhify_memory_events', MEM_REVIEW = 'abhify_memory_review_closed';
function localMemEvent(action, id, module = 'settings') {
  const list = store.json(MEM_EVENTS, []); list.push({ t: Date.now(), action, id, module }); store.setJson(MEM_EVENTS, list.slice(-500));
}
function localMemDetails(m) {
  const created = m.created_at ?? m.at ?? 0;
  return { id: m.id, content: m.content, category: m.category || 'general', pinned: false, purpose: m.purpose || '', expires_at: m.expires_at ?? null,
    last_used_at: m.last_used_at ?? null, use_count: m.use_count || 0, source_detail: m.source_detail || 'saved from chat when you asked',
    created_ms: created, updated_ms: m.updated_at ?? created };
}
async function memStore() {
  if (!consentIsLocal()) return {
    local: false,
    list: async () => (await api('/memory')).memories,
    add: (content, category) => api('/memory', { method: 'POST', body: { content, category } }),
    update: (id, body) => api(`/memory/${id}`, { method: 'PATCH', body }),
    remove: (id) => api(`/memory/${id}`, { method: 'DELETE' }),
    review: () => api('/memory/review'),
    closeReview: () => api('/memory/review/done', { method: 'POST' }),
    keep: (key) => api('/memory/review/keep', { method: 'POST', body: { key } }),
    history: async (id) => (await api(`/memory/${id}/history`)).events,
  };
  const od = await onDevice(), mc = await memCore(), mk = await import('./memory-checks.js');
  const list = async () => ((await od.local.memories()) || []).map(localMemDetails).map((m) => ({ ...m, why: mk.whyUseful(m) }));
  return {
    local: true, list,
    add: async (content, category) => { const id = await od.local.addMemory(content, { category, source_detail: 'added by you' }); localMemEvent('created', id); },
    update: async (id, body) => {
      const f = {};
      if (body.content !== undefined) f.content = body.content;
      if (body.category !== undefined) f.category = body.category;
      if (body.purpose !== undefined) f.purpose = String(body.purpose).trim().slice(0, 200);
      if (body.keep_days !== undefined) { const cur = (await list()).find((m) => m.id === id); f.expires_at = mc.retention(cur?.expires_at ?? null, body.keep_days, Date.now()); }
      await od.local.updateMemory(id, f); localMemEvent(body.content !== undefined ? 'edited' : 'details', id);
    },
    remove: async (id) => { await od.local.deleteMemory(id); localMemEvent('deleted', id); },
    review: async () => {
      const ms = await list();
      const r = mc.review(ms.map((m) => ({ id: m.id, content: m.content, created_at: m.created_ms, updated_at: m.updated_ms, expires_at: m.expires_at, last_used_at: m.last_used_at })),
        Number(store.get(MEM_REVIEW) || 0), Date.now());
      const by = new Map(ms.map((m) => [m.id, m]));
      const pick = (ids) => ids.map((i) => by.get(i)).filter(Boolean);
      // 9.6 dev.3: possible contradictions, near-duplicates and (when turned on) never-used memories; suggestions only
      const found = mk.findings(ms.map((m) => ({ id: m.id, content: m.content, created_at: m.created_ms, updated_at: m.updated_ms, expires_at: m.expires_at,
        last_used_at: m.last_used_at, use_count: m.use_count })), Date.now(), new Set(store.json(LS.memDismissed, [])), Number(store.get(LS.unusedReview) || 0));
      return { ...r, learned_items: pick(r.learned), expiring_items: pick(r.expiring), expired_items: pick(r.expired), stale_items: pick(r.stale), duplicate_items: r.duplicates.map(pick),
        findings: found.map((f) => ({ ...f, items: pick(f.ids) })) };
    },
    closeReview: async () => store.set(MEM_REVIEW, String(Date.now())),
    keep: async (key) => store.setJson(LS.memDismissed, [...store.json(LS.memDismissed, []).filter((k) => k !== key), key].slice(-500)),
    history: async (id) => store.json(MEM_EVENTS, []).filter((e) => e.id === id),
  };
}
async function refreshMemories() {
  const s = await memStore();
  const [list, review] = await Promise.all([s.list(), s.review().catch(() => null)]);
  renderMemoryReview(review); renderMemories(list, s.local);
}
function memWhen(ms) { return ms ? new Date(ms).toLocaleDateString([], { dateStyle: 'medium' }) : ''; }
/** 7.3.3 weekly card: "What Abhi learned about you this week" (at most once in 7 days, only with something to show). */
function renderMemoryReview(r) {
  const box = $('#memoryReview'); if (!box) return;
  const found = memFindingsHtml(r?.findings || []);
  if (!r || !r.due) { box.innerHTML = found; return; }
  const li = (m) => `<li>${esc(m.content)}</li>`;
  const sec = (title, items) => items.length ? `<p class="muted small">${esc(title)}</p><ul class="consent-never">${items.map(li).join('')}</ul>` : '';
  box.innerHTML = `<div class="consent-review" role="region" aria-label="What Abhi learned about you this week"><h3 class="set-h">🧠 What Abhi learned about you this week</h3>
    ${r.learned_items.length ? `<ul class="consent-never">${r.learned_items.slice(0, 8).map(li).join('')}</ul>` : '<p class="muted small">Nothing new was saved.</p>'}
    ${sec('Expiring within 14 days', r.expiring_items)}${sec('Expired (kept, but no longer used)', r.expired_items)}
    ${sec('Not used for 90 days', r.stale_items.slice(0, 5))}${r.duplicate_items.length ? `<p class="muted small">${r.duplicate_items.length} possible duplicate(s): edit or delete one below.</p>` : ''}
    <p class="muted small">Only what you asked Abhi to remember is here. Edit, change how long it is kept, or delete anything below.</p>
    <button type="button" class="btn btn-sm btn-ghost" data-mem-review-done="1">Done for this week</button></div>` + found;
}
/** 9.6 dev.3: what may need a look (contradictions, near-duplicates, never used). Suggestions only: edit or delete below, or keep. */
function memFindingsHtml(list) {
  if (!list.length) return '';
  const title = { conflict: '⚠️ Possible contradiction', duplicate: '♊ Almost the same', unused: '💤 Never used' };
  const keep = { conflict: 'Keep both', duplicate: 'Keep both', unused: 'Keep it' };
  return `<div class="consent-review" role="region" aria-label="Memories that may need a look"><h3 class="set-h">🔍 Memories that may need a look</h3>
    ${list.slice(0, 8).map((f) => `<div class="list-item"><div class="text"><b>${esc(title[f.kind] || f.kind)}</b>
      <ul class="consent-never">${(f.items || []).map((m) => `<li>${esc(m.content)}</li>`).join('')}</ul><div class="meta">${esc(f.reason)}</div></div>
      <div class="actions"><button type="button" class="btn btn-sm btn-ghost" data-mem-finding-keep="${esc(f.key)}">${keep[f.kind] || 'Keep'}</button></div></div>`).join('')}
    <p class="muted small">Nothing is changed for you: edit or delete a memory in the list below, or keep it as it is.</p></div>`;
}

function renderMemories(list, local = false) {
  const now = Date.now();
  $('#memoryList').innerHTML = list.length ? list.map((m) => {
    const kept = m.expires_at ? (m.expires_at < now ? `expired ${memWhen(m.expires_at)} (kept, not used)` : `kept until ${memWhen(m.expires_at)}`) : 'kept until you delete it';
    const used = m.last_used_at ? `last used ${memWhen(m.last_used_at)} (${m.use_count}×)` : 'not used yet';
    return `
    <div class="list-item" data-id="${m.id}">
      <div class="text"><span class="mem-text">${esc(m.content)}</span>
        <div class="meta">${esc(String(m.category || 'general').replace('_', ' '))} · ${local ? esc(m.source_detail || '') : (m.source === 'assistant' ? 'saved from chat' : 'added by you')} · ${esc(m.updated_at || memWhen(m.updated_ms))}</div>
        <div class="meta">Added ${esc(memWhen(m.created_ms))} · ${esc(used)} · ${esc(kept)}</div>
        ${m.purpose ? `<div class="meta">Purpose: ${esc(m.purpose)}</div>` : ''}
        ${m.why && !m.purpose ? `<div class="meta">💡 ${esc(m.why)}</div>` : ''}
        <div class="meta mem-history" hidden></div></div>
      <div class="actions">
        ${local ? '' : `<button class="mini-btn ${m.pinned ? 'on' : ''}" data-mem="pin" title="Pin: always use" aria-label="Pin" aria-pressed="${Boolean(m.pinned)}">📌</button>`}
        <button class="mini-btn" data-mem="edit" title="Edit" aria-label="Edit memory">✏️</button>
        <button class="mini-btn" data-mem="purpose" title="Purpose: why it is kept" aria-label="Set purpose">🎯</button>
        <select class="select mem-keep" data-mem-keep="1" aria-label="How long to keep this memory">
          <option value="">Keep…</option><option value="0">Forever</option><option value="30">30 days</option><option value="90">90 days</option><option value="365">1 year</option></select>
        <button class="mini-btn" data-mem="history" title="History" aria-label="Show history">🕘</button>
        <button class="mini-btn" data-mem="delete" title="Delete" aria-label="Delete memory">🗑️</button>
      </div>
    </div>`; }).join('') : stateHtml('empty', 'No memories yet', 'Add one above, or say "remember that…" in chat.');   // 10.4.0-dev.2: the shared empty state
}

async function memoryAction(el) {
  const item = el.closest('[data-id]'), s = await memStore(), id = s.local ? Number(item.dataset.id) : item.dataset.id;
  try {
    if (el.dataset.mem === 'delete') {
      if (!confirm('Delete this memory?')) return;
      await s.remove(id);
    } else if (el.dataset.mem === 'pin') {
      // 10.4 (P2): the pin flips at once; a failed save flips it back and says so
      const on = el.classList.contains('on'), flip = (v) => { el.classList.toggle('on', v); el.setAttribute('aria-pressed', String(v)); };
      if (!await optimistic({ key: `mem-pin:${id}`, el, apply: () => flip(!on), revert: () => flip(on), commit: () => s.update(id, { pinned: !on }), failText: "Couldn't pin that memory" })) return;
    } else if (el.dataset.mem === 'edit') {
      const cur = item.querySelector('.mem-text').textContent;
      const next = prompt('Edit memory', cur);
      if (!next || next === cur) return;
      await s.update(id, { content: next });
    } else if (el.dataset.mem === 'purpose') {
      const next = prompt('Why should Abhi keep this? (optional, e.g. "for interview practice")', '');
      if (next === null) return;
      await s.update(id, { purpose: next });
    } else if (el.dataset.mem === 'history') {
      const box = item.querySelector('.mem-history');
      const ev = await s.history(id);
      box.textContent = ev.length ? 'History: ' + ev.slice(-8).map((e) => `${e.action} ${memWhen(e.t)}${e.module ? ` (${e.module})` : ''}`).join(' · ') : 'History: nothing recorded yet.';
      box.hidden = false; return;
    }
    await refreshMemories();
  } catch (e) { toast(e.message); }
}
async function memoryKeep(sel) {
  if (sel.value === '') return;
  const item = sel.closest('[data-id]'), s = await memStore(), id = s.local ? Number(item.dataset.id) : item.dataset.id;
  try { await s.update(id, { keep_days: Number(sel.value) }); toast(sel.value === '0' ? 'Kept until you delete it.' : `Kept for ${sel.value} days.`); await refreshMemories(); }
  catch (e) { toast(e.message); }
}

async function savePref(body) {
  try { await api('/preferences', { method: 'PUT', body }); toast('Saved'); } catch (e) { toast(e.message); }
}

/* -- system & data -- */
async function openSystem() {
  closeSheet('settingsSheet'); closePages(); openSheet('systemSheet');
  $('#systemInfo').innerHTML = skeleton(4, 'stats');
  if (state.remote) {
    $('#systemInfo').innerHTML = '<p class="empty">System details, backups and model setup are only available on the computer running Abhify.AI. Your AI runs there; this device only shows the app.</p>';
    $('#dataRoot').textContent = ''; $('#backupList').innerHTML = '';
    return;
  }
  try {
    const [d, b, integ] = await Promise.all([api('/system/diagnostics'), api('/backup'), api('/system/integrity').catch(() => null)]);
    const gpu = d.gpus.length ? d.gpus.map((g) => `${g.name} · ${g.vram_gb} GB`).join(', ') : 'none (CPU mode)';
    $('#systemInfo').innerHTML = [
      stat('Abhify.AI', `v${d.app.version} · schema v${d.app.schema_version}`),
      stat('Models', `${d.settings.models.llm} + ${d.settings.models.embed}`),
      stat('Profile', d.settings.model_profile),
      stat('Ollama', d.ollama.reachable ? 'running' : 'not running', d.ollama.reachable ? 'ok' : 'bad'),
      stat('Internet', d.internet ? 'connected' : 'offline', d.internet ? 'ok' : 'warn'),
      stat('GPU', gpu, d.gpus.length ? 'ok' : 'warn'),
      stat('RAM', d.ram.total_gb ? `${d.ram.total_gb} GB` : '?'),
      stat('Data size', `${d.disk.data_used_mb ?? '?'} MB · ${d.disk.data_free_gb ?? '?'} GB free`),
      // 10.2 (P4): GPU and sizes are re-measured at most once a minute; say how old they are
      ...(d.hardware_age_s != null ? [stat('Hardware checked', d.hardware_age_s < 5 ? 'just now' : `${Math.round(d.hardware_age_s)} s ago`)] : []),
      // 9.6 dev.4: the start-up integrity check (read-only report; nothing is repaired or deleted)
      ...(integ ? [stat('Integrity', integ.ok ? 'all checks passed' : integ.items.filter((i) => !i.ok).map((i) => `${i.name}: ${i.detail}`).join(' · '), integ.ok ? 'ok' : 'bad')] : []),
    ].join('');
    $('#dataRoot').textContent = `📁 ${b.data_root}`;
    renderBackups(b.backups, b.last_restore);
  } catch (e) {
    $('#systemInfo').innerHTML = stateHtml('error', "Couldn't read this computer's details", e.message === 'offline' ? 'The Abhify.AI app on this computer is not reachable. Backups and setup need it.' : e.message);
    $('#dataRoot').textContent = '–'; $('#backupList').innerHTML = '';
  }
}

/* 10.1 (owner decision): safety copies are encrypted for this Windows account; copies made by earlier versions are labelled
   as not encrypted (they are never changed or deleted on their own). */
const backupTag = (b) => b.kind === 'safety copy'
  ? (b.encrypted ? 'safety copy · 🔒 encrypted for this Windows account · stays on this computer' : 'safety copy · ⚠ not encrypted (made by an earlier version) · stays on this computer')
  : (b.encrypted ? '🔒 encrypted' : '⚠ not encrypted');
const restorableHere = (b) => b.kind === 'safety copy' && /\.(abz|zip)$/i.test(b.name || '');
function renderBackups(list, last) {
  const note = last && last.applied === false && last.error ? `<p class="small warn" role="status">⚠ ${esc(last.error)}</p>` : '';
  $('#backupList').innerHTML = note + (list.slice(0, 5).map((b) =>
    `<div class="list-item"><div class="text">${esc(b.name)}<div class="meta">${(b.size / 1048576).toFixed(1)} MB · ${esc(b.created)} · ${esc(backupTag(b))}</div></div>`
    + (restorableHere(b) ? `<div class="actions"><button type="button" class="btn btn-ghost btn-sm" data-bk="local" data-name="${esc(b.name)}">Check &amp; restore…</button></div>` : '')
    + '</div>').join('')
    || '<p class="muted small">No backups yet.</p>');
  loadStorage();                                                            // 9.6 dev.5
}

/* 9.6 dev.5 Storage: sizes per category, every backup with its size (deleted one at a time, after you confirm), and the only two
   cleanups offered, each previewed first. The database, documents, memories, settings, index, privacy log and models are shown only. */
const mb = (n) => `${(n / 1048576).toFixed(n < 10485760 ? 1 : 0)} MB`;
async function loadStorage() {
  const box = $('#storageInfo'); if (!box || state.remote) return;
  try {
    const s = await api('/storage');
    const rows = s.categories.filter((c) => c.bytes > 0 || c.id === 'database').map((c) =>
      `<div class="list-item"><div class="text">${c.protected ? '🔒 ' : ''}${esc(c.label)} · <b>${mb(c.bytes)}</b><div class="meta">${esc(c.what)}</div></div></div>`).join('');
    const models = s.models ? `<div class="list-item"><div class="text">🔒 ${esc(s.models.label)} · <b>${mb(s.models.bytes)}</b><div class="meta">${esc(s.models.what)}</div></div></div>` : '';
    const clean = s.cleanups.map((p) => `<div class="list-item"><div class="text">${esc(p.title)}: ${p.files} file${p.files === 1 ? '' : 's'}, ${mb(p.bytes)}<div class="meta">${esc(p.keeps)}</div></div>
      <div class="actions"><button type="button" class="btn btn-sm btn-ghost" data-storage-clean="${esc(p.kind)}" ${p.files ? '' : 'disabled'}>Clean…</button></div></div>`).join('');
    const backups = s.backups.map((b) => `<div class="list-item"><div class="text">${esc(b.name)}<div class="meta">${mb(b.size)} · ${esc(b.created)}${b.kind ? ` · ${esc(backupTag(b))}` : ''}</div></div>
      <div class="actions"><button type="button" class="mini-btn" data-backup-delete="${esc(b.name)}" aria-label="Delete backup ${esc(b.name)}">🗑️</button></div></div>`).join('');
    box.innerHTML = `<p class="muted small">Total ${mb(s.total)} in the data folder. 🔒 = shown only, never deleted from here.</p>${rows}${models}`
      + `<h4 class="set-h">Safe cleanups</h4>${clean}<h4 class="set-h">Backups (${s.backups.length})</h4>${backups || '<p class="muted small">No backups yet.</p>'}`;
  } catch (e) { box.innerHTML = `<p class="muted small">Storage couldn't be read (${esc(e.message)}).</p>`; }
}
async function storageAction(el) {
  try {
    if (el.dataset.storageClean) {
      const p = (await api('/storage')).cleanups.find((x) => x.kind === el.dataset.storageClean);
      if (!p || !p.files) { toast('Nothing to clean.'); return loadStorage(); }
      if (!confirm(`${p.title}: delete ${p.files} file(s), ${mb(p.bytes)}?\n\n${p.keeps}${p.sample.length ? `\n\nFor example:\n${p.sample.join('\n')}` : ''}`)) return;
      const r = await api(`/storage/clean/${p.kind}`, { method: 'POST', body: { confirm: true } });
      toast(`Cleaned ${r.deleted} file(s), ${mb(r.bytes)} freed.`);
    } else if (el.dataset.backupDelete) {
      if (!confirm(`Delete the backup "${el.dataset.backupDelete}"?\n\nThis can't be undone. Your current data isn't affected.`)) return;
      await api(`/backup/${encodeURIComponent(el.dataset.backupDelete)}?confirm=true`, { method: 'DELETE' });
      toast('Backup deleted.');
      renderBackups((await api('/backup')).backups); return;
    }
    loadStorage();
  } catch (e) { toast(e.message); }
}
document.addEventListener('click', (e) => { const el = e.target.closest('[data-storage-clean],[data-backup-delete]'); if (el) storageAction(el); });

async function systemAction(id) {
  try {
    if (id === 'backupNow' || id === 'exportBackup') {
      backupForm(id === 'exportBackup' ? 'export' : 'save');
    } else if (id === 'moveData') {
      const path = prompt('Move your Abhify.AI data to which folder? (absolute path, e.g. E:\\AbhifyData)\nYour current data is copied, not deleted.');
      if (!path) return;
      const r = await api('/system/data-location', { method: 'POST', body: { path }, timeout: 600000 });
      alert(`Data copied to:\n${r.new_root}\n\nRestart Abhify.AI to start using it. The old folder is kept; delete it yourself once everything works.`);
    }
  } catch (e) { toast(adminError(e)); }
}

/* 10.1 (owner): backups are encrypted with your passphrase (AES-256-GCM, a key from PBKDF2 with 600,000 rounds), checked
   by reading the whole file back before "saved" is shown, and never written over an existing file. A backup without
   encryption is a separate, explicit choice after a warning. Restoring shows what the file holds before anything changes. */
const BACKUP_MIN = 10;
function backupPanel(html) { const p = $('#backupPanel'); p.innerHTML = html; p.classList.toggle('hidden', !html); }
function backupForm(mode) {
  const what = mode === 'export' ? 'Export a backup file' : 'Back up now';
  backupPanel(`<form id="backupPassForm" class="stack" data-mode="${mode}">
    <h4 class="set-h">${what}: encrypted with your passphrase</h4>
    <p class="muted small">Everything in Abhify.AI on this computer (chats, memories, documents, study, projects and settings), encrypted on this computer. Keep the passphrase safe: <b>if you forget it, nobody can open this backup</b>, not even Abhify.AI.</p>
    <label class="small" for="bkPass1">Passphrase (at least ${BACKUP_MIN} characters)</label>
    <input type="password" id="bkPass1" autocomplete="new-password" minlength="${BACKUP_MIN}" required>
    <label class="small" for="bkPass2">Repeat the passphrase</label>
    <input type="password" id="bkPass2" autocomplete="new-password" minlength="${BACKUP_MIN}" required>
    <div class="row-tight"><button type="submit" class="btn btn-primary btn-sm">${mode === 'export' ? 'Export encrypted' : 'Save encrypted'}</button>
      <button type="button" class="btn btn-ghost btn-sm" data-bk="plain">Save without encryption…</button>
      <button type="button" class="btn btn-ghost btn-sm" data-bk="close">Cancel</button></div>
    <p class="small" id="bkStatus" role="status"></p></form>`);
  $('#bkPass1').focus();
}
async function downloadBackup(body) {
  const res = await fetch(`${state.apiBase}/backup/export`, { method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }), body: JSON.stringify(body) });
  if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || `HTTP ${res.status}`); }
  const name = (res.headers.get('content-disposition') || '').match(/filename="?([^";]+)"?/)?.[1] || 'abhify-backup';
  const url = URL.createObjectURL(await res.blob());
  Object.assign(document.createElement('a'), { href: url, download: name }).click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
  return name;
}
async function runBackup(mode, body) {
  const st = $('#bkStatus'); if (st) st.textContent = 'Making the backup and checking it… (this can take a few minutes)';
  $$('#backupPassForm button').forEach((b) => { b.disabled = true; });
  try {
    if (mode === 'export') toast(`⬇ Backup checked and exported: ${await downloadBackup(body)}`);
    else { const r = await api('/backup', { method: 'POST', body, timeout: 900000 }); toast(`💾 Backup saved and checked: ${r.file}${r.encrypted ? ' (encrypted)' : ' (not encrypted)'}`); }
    backupPanel(''); renderBackups((await api('/backup')).backups);
  } catch (e) {
    if (st) st.textContent = `Nothing was saved: ${adminError(e)}`;
    $$('#backupPassForm button').forEach((b) => { b.disabled = false; });
  }
}
document.addEventListener('submit', (e) => {
  if (e.target.id !== 'backupPassForm') return;
  e.preventDefault();
  const p1 = $('#bkPass1').value, p2 = $('#bkPass2').value, st = $('#bkStatus');
  if (p1.length < BACKUP_MIN) { st.textContent = `Choose a passphrase of at least ${BACKUP_MIN} characters.`; return; }
  if (p1 !== p2) { st.textContent = "The two passphrases don't match."; return; }
  runBackup(e.target.dataset.mode, { passphrase: p1 });
});
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-bk]'); if (!b) return;
  if (b.dataset.bk === 'close') { backupPanel(''); return; }
  if (b.dataset.bk === 'plain') {
    if (!confirm('Save a backup WITHOUT encryption?\n\nAnyone who gets this file can read your chats, memories and documents. Use this only if you keep the file somewhere only you can reach.')) return;
    runBackup($('#backupPassForm').dataset.mode, { plaintext: true, confirm_plaintext: true });
  } else if (b.dataset.bk === 'restore') {
    if (!confirm('Restore this backup?\n\nOn the next restart your current data is first saved as an encrypted safety copy on this PC, then replaced by this backup.')) return;
    api('/backup/restore', { method: 'POST', body: { token: b.dataset.token, confirm: true }, timeout: 600000 })
      .then(() => { backupPanel('<p class="small">✅ The backup is ready to apply. <b>Restart Abhify.AI</b> to restore it; your current data is first saved as an encrypted safety copy (abhify-backup-pre-restore-…).</p>'); })
      .catch((err) => toast(adminError(err)));
  } else if (b.dataset.bk === 'check') {
    checkRestore(restoreFileHeld, $('#bkRestorePass')?.value || '');
  } else if (b.dataset.bk === 'local') {
    checkLocal(b.dataset.name);
  }
});
/* 10.1: a safety copy already on this PC opens with this Windows account: checked first, restored only after you confirm. */
async function checkLocal(name) {
  backupPanel('<p class="small" id="bkStatus" role="status">Checking the safety copy…</p>');
  try {
    showRestorePreview(await api('/backup/restore/preview-local', { method: 'POST', body: { name }, timeout: 600000 }), name);
  } catch (e) { const st = $('#bkStatus'); if (st) st.textContent = adminError(e); else toast(adminError(e)); }
}
let restoreFileHeld = null;
async function checkRestore(file, pass) {
  const form = new FormData(); form.append('file', file); form.append('passphrase', pass);
  const st = $('#bkStatus'); if (st) st.textContent = 'Checking the backup…';
  try {
    showRestorePreview(await api('/backup/restore/preview', { method: 'POST', form, timeout: 600000 }), file.name);
  } catch (e) { if (st) st.textContent = adminError(e); else toast(adminError(e)); }
}
function showRestorePreview(p, name) {
  const n = (v) => v == null ? '–' : v;
  const how = p.protection === 'windows' ? '🔒 Safety copy made by this PC, opened with your Windows account and checked.'
    : p.encrypted ? '🔒 Encrypted backup, opened with your passphrase and checked.' : '⚠ This backup is not encrypted (made by an earlier version or saved without encryption).';
  backupPanel(`<h4 class="set-h">Restore "${esc(name)}"?</h4>
    <p class="small">${how}</p>
    <ul class="small"><li>Made ${esc(p.created || 'at an unknown time')} by Abhify.AI ${esc(p.app_version || '?')}</li>
    ${p.scope === 'database' ? '<li>Database only (chats, memories, settings in the database). Documents and other files are left as they are.</li>' : ''}
    <li>${n(p.conversations)} chats, ${n(p.messages)} messages, ${n(p.memories)} memories, ${p.documents} document files</li>
    <li>${p.files} files, ${(p.bytes / 1048576).toFixed(1)} MB</li></ul>
    <p class="muted small">Nothing has changed yet. Restoring replaces the current data on the next start; the current data is first saved as an encrypted safety copy on this PC.</p>
    <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-bk="restore" data-token="${esc(p.token)}">Restore on next start</button>
    <button type="button" class="btn btn-ghost btn-sm" data-bk="close">Cancel</button></div>`);
}
async function restoreBackup(file) {
  if (!file) return;
  restoreFileHeld = file;
  if (/\.abz$/i.test(file.name)) {
    backupPanel(`<h4 class="set-h">Open "${esc(file.name)}"</h4>
      <label class="small" for="bkRestorePass">The backup's passphrase (leave it empty for a safety copy made by this PC)</label><input type="password" id="bkRestorePass" autocomplete="current-password">
      <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" data-bk="check">Check the backup</button>
      <button type="button" class="btn btn-ghost btn-sm" data-bk="close">Cancel</button></div><p class="small" id="bkStatus" role="status"></p>`);
    $('#bkRestorePass').focus();
  } else {
    backupPanel('<p class="small" id="bkStatus" role="status"></p>');
    checkRestore(file, '');
  }
}

function bindV2Events() {
  $('#newChat').addEventListener('click', newChat);
  $('#openMemory').addEventListener('click', openMemory);
  $('#openPrivacy').addEventListener('click', openPrivacy);
  document.addEventListener('click', (e) => { if (e.target.closest('[data-open-privacy]')) openPrivacy(); });
  document.addEventListener('click', (e) => { if (e.target.closest('[data-open-memory]')) openMemory(); });   // 9.6 dev.3
  document.addEventListener('click', (e) => {                                                                // 9.6 dev.4 (D4): one tap
    const b = e.target.closest('[data-use-model]'); if (b) pickChatModel(b.dataset.useModel).then(() => toast(`Using ${b.dataset.useModel} for your next message.`));
  });
  $('#privacyBody').addEventListener('change', (e) => { const el = e.target.closest('[data-consent]'); if (el) changeConsent(el.dataset.consent, el.checked); });
  $('#privacyBody').addEventListener('click', (e) => {
    const el = e.target.closest('[data-consent-choose]'); if (el) changeConsent(el.dataset.consentChoose, el.dataset.value === '1');
    if (e.target.closest('[data-consent-reset]')) resetConsent();
  });
  $('#openSystem').addEventListener('click', openSystem);
  $$('[data-close]').forEach((b) => b.addEventListener('click', () => closeSheet(b.dataset.close)));
  ['memorySheet', 'systemSheet', 'privacySheet'].forEach((id) =>
    $(`#${id}`).addEventListener('click', (e) => { if (e.target.id === id) closeSheet(id); }));

  // setup wizard
  $('#setupBody').addEventListener('click', (e) => { const el = e.target.closest('[data-setup]'); if (el) setupAction(el); });
  $('#setupSkip').addEventListener('click', () => {
    sessionStorage.setItem('abhify_setup_skipped', '1'); closeSheet('setupSheet');
    toast('Limited mode: news, quizzes and saved content still work. Finish setup any time in Settings → System.');
  });
  $('#setupFinish').addEventListener('click', finishSetup);

  // memory
  $('#memoryList').addEventListener('click', (e) => {
    if (e.target.closest('[data-mem-retry]')) { e.stopPropagation(); openMemory(); return; }       // 10.4.0-dev.2
    const el = e.target.closest('[data-mem]'); if (el) memoryAction(el);
  });
  $('#memoryForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const content = $('#memoryText').value.trim(); if (!content) return;
    try {
      await (await memStore()).add(content, $('#memoryCat').value);
      $('#memoryText').value = ''; await refreshMemories();
    } catch (err) { toast(err.message); }
  });
  $('#memoryList').addEventListener('change', (e) => { const sel = e.target.closest('[data-mem-keep]'); if (sel) memoryKeep(sel); });
  $('#memorySheet').addEventListener('click', async (e) => {
    const keep = e.target.closest('[data-mem-finding-keep]');               // 9.6 dev.3: "Keep both" / "Keep it": not suggested again
    if (keep) { try { await (await memStore()).keep(keep.dataset.memFindingKeep); await refreshMemories(); } catch (err) { toast(err.message); } return; }
    if (!e.target.closest('[data-mem-review-done]')) return;
    try { await (await memStore()).closeReview(); await refreshMemories(); toast('See you next week.'); } catch (err) { toast(err.message); }
  });
  $('#prefMemory').addEventListener('change', (e) => savePref({ memory_enabled: e.target.checked }));
  // 9.6 dev.2 (D2): the computer's setting, or this browser's when the in-browser AI is used
  $('#prefEarlierChats')?.addEventListener('change', (e) => (consentIsLocal() ? store.set(LS.earlierChats, e.target.checked ? '1' : '0')
    : savePref({ earlier_chats_context: e.target.checked })));
  // 9.6 dev.3: the "never used" review (a suggestion only)
  $('#prefUnusedReview')?.addEventListener('change', async (e) => {
    const days = Number(e.target.value) || 0;
    if (consentIsLocal()) store.set(LS.unusedReview, String(days)); else await savePref({ memory_unused_review_days: days });
    refreshMemories().catch(() => {});
  });
  [['#setDetail', 'answer_detail'], ['#setDepth', 'answer_depth'], ['#setStyle', 'answer_style'], ['#setPersona', 'persona']].forEach(([sel, key]) =>
    $(sel)?.addEventListener('change', (e) => savePref({ [key]: e.target.value })));
  $('#setLanguage')?.addEventListener('change', (e) => {
    const v = e.target.value.trim();
    if (v && !/^[\p{L}]+(?:[ -][\p{L}]+)*$/u.test(v)) { toast('Use a language name only, e.g. Hindi.'); return; }
    savePref({ answer_language: v });
  });
  $('#prefHistory').addEventListener('change', (e) => savePref({ save_history: e.target.checked }));
  if (PLATFORM === 'web') $('#adaptiveBox')?.remove();                 // 8.8: the Windows app's local models
  else {
    $('#prefAdaptiveModel')?.addEventListener('change', (e) => savePref({ adaptive_model: e.target.checked }));
    $('#prefAdaptiveCtx')?.addEventListener('change', (e) => savePref({ adaptive_context: e.target.checked }));
    $('#prefOnlineFallback')?.addEventListener('change', (e) => savePref({ online_fallback: e.target.checked }));
  }
  $('#prefRetention').addEventListener('change', (e) => savePref({ history_retention_days: +e.target.value }));
  $('#clearHistory').addEventListener('click', async () => {
    if (!confirm('Delete ALL saved chat conversations on this computer?')) return;
    try { const r = await api('/conversations?confirm=true', { method: 'DELETE' }); newChat(); toast(`Deleted ${r.deleted} conversations`); }
    catch (e) { toast(e.message); }
  });
  $('#clearMemories').addEventListener('click', async () => {
    if (!confirm('Delete ALL personal memories? This cannot be undone unless you have a backup.')) return;
    try { await api('/memory?confirm=true', { method: 'DELETE' }); renderMemories([]); } catch (e) { toast(e.message); }
  });

  // system & data
  $('#backupNow').addEventListener('click', () => systemAction('backupNow'));
  $('#exportBackup').addEventListener('click', () => systemAction('exportBackup'));   // 10.1: asks for the passphrase
  $('#moveData').addEventListener('click', () => systemAction('moveData'));
  $('#restoreFile').addEventListener('change', (e) => { restoreBackup(e.target.files[0]); e.target.value = ''; });
  $('#rerunSetup').addEventListener('click', () => { closeSheet('systemSheet'); sessionStorage.removeItem('abhify_setup_skipped'); openSetup(); });
  bindM2Events();
}

/* ---------- 12. M2: KNOWLEDGE FOLDER, COMPANION ACCESS, UPDATES ---------- */
const knowledgeUI = { timer: null, filter: '' };
const STATUS_ICON = { indexed: '✅', pending: '⏳', failed: '❌', skipped: '⏭️', removed: '🗑️' };
const ago = (ts) => (ts ? timeAgo(ts * 1000) : 'never');

async function openKnowledge() {
  closeSheet('settingsSheet'); closePages(); openSheet('knowledgeSheet');
  await refreshKnowledge();
  clearInterval(knowledgeUI.timer);
  knowledgeUI.timer = setInterval(() => {
    if ($('#knowledgeSheet').classList.contains('hidden')) { clearInterval(knowledgeUI.timer); return; }
    refreshKnowledge(true);
  }, 2000);
}

async function refreshKnowledge(quiet = false) {
  let st;
  try { st = await api('/knowledge/status'); } catch (e) {
    if (!quiet) $('#kStats').innerHTML = `<p class="empty">Needs the Abhify.AI backend on this computer (${esc(e.message)}).</p>`;
    return;
  }
  const c = st.counts;
  $('#kFolder').textContent = `📁 ${st.folder}`;
  $('#kStats').innerHTML = [
    stat('Status', st.running ? (st.paused ? 'Paused' : st.scanning ? 'Scanning…' : 'Watching') : 'Stopped', st.running && !st.paused ? 'ok' : 'warn'),
    stat('Discovered', c.discovered), stat('Indexed', c.indexed, 'ok'),
    stat('Skipped', c.skipped), stat('Failed', c.failed, c.failed ? 'bad' : ''), stat('Pending', c.pending, c.pending ? 'warn' : ''),
    stat('Last indexed', ago(st.last_success_at)), stat('Search index', `${st.chunks} chunks · ${st.index_embed_model || st.configured_embed_model}`),
  ].join('');
  const pct = st.batch_total ? Math.round((100 * st.batch_done) / st.batch_total) : 0;
  $('#kBar').style.width = `${st.current_file || st.queued ? pct : 0}%`;
  $('#kNow').textContent = st.current_file ? `Indexing ${st.current_file}… (${st.batch_done}/${st.batch_total})`
    : st.queued ? `${st.queued} file(s) waiting (files still being copied are indexed once they stop changing)` : (st.last_error ? `Last problem: ${st.last_error}` : '');
  $('#kStartStop').textContent = st.running ? 'Stop watching' : 'Start watching';
  $('#kStartStop').className = `btn btn-sm ${st.running ? 'btn-ghost' : 'btn-primary'}`;
  $('#kPause').textContent = st.paused ? 'Resume' : 'Pause';
  $('#kPause').disabled = $('#kRescan').disabled = !st.running;

  // embedding-model change workflow
  const rb = st.rebuild || {};
  $('#kRebuild').innerHTML = rb.status === 'running'
    ? `<div class="step"><b>Rebuilding the index with ${esc(rb.model)}…</b> ${rb.done}/${rb.total} documents. The old index keeps working until the new one is ready.</div>`
    : st.rebuild_required
      ? `<div class="step"><b>⚠️ Rebuild required.</b> Your documents were indexed with <b>${esc(st.index_embed_model)}</b>, but the configured embedding model is <b>${esc(st.configured_embed_model)}</b>. Their vectors are incompatible, so document search is paused until you rebuild. The current index is kept until the new one is validated.
         <div class="row"><button class="btn btn-primary btn-sm" data-k="rebuild">Rebuild index</button></div></div>`
      : rb.status === 'failed' ? `<div class="step">❌ Last rebuild failed (${esc(rb.error || '')}). The previous index is still active.</div>`
      : st.previous_collections && st.previous_collections.length
        ? `<div class="step small">An older index (${st.previous_collections.length}) is kept as a fallback. <button class="link-btn" data-k="cleanup">Delete old index to free space</button></div>` : '';

  if (!quiet || knowledgeUI.lastCount !== c.discovered + c.failed + c.indexed) {
    knowledgeUI.lastCount = c.discovered + c.failed + c.indexed;
    const { files } = await api(`/knowledge/files${knowledgeUI.filter ? `?status=${knowledgeUI.filter}` : ''}`);
    $('#kListInfo').textContent = `${files.length} file(s)`;
    $('#kFiles').innerHTML = files.map((f) => `
      <div class="list-item" data-doc="${f.id}">
        <div class="text">${STATUS_ICON[f.status] || ''} ${esc(f.path)}
          <div class="meta">${esc(f.status)}${f.chunks ? ` · ${f.chunks} chunks` : ''}${f.error ? ` · ${esc(f.error)}` : ''}</div></div>
        ${f.status === 'failed' ? '<div class="actions"><button class="mini-btn" data-k="retry-one" title="Retry">↻</button></div>' : ''}
      </div>`).join('') || `<p class="muted small">${st.running ? 'No files yet. Drop PDFs or notes into the folder.' : 'Start watching to index this folder.'}</p>`;
  }
  renderUploads();
}

/* 7.2.1: documents added through the app (chat upload): listed here so they can be deleted. */
async function renderUploads() {
  const box = $('#kUploads'); if (!box) return;
  let files = [];
  try { ({ files } = await api('/knowledge/files?source=upload')); } catch { box.innerHTML = ''; return; }
  box.innerHTML = files.length ? `<h4 class="set-h">Uploaded documents (${files.length})</h4>${files.map((f) => `
      <div class="list-item" data-upload="${esc(f.path)}">
        <div class="text">${STATUS_ICON[f.status] || ''} ${esc(f.path)}<div class="meta">${esc(f.status)}${f.chunks ? ` · ${f.chunks} chunks` : ''}</div></div>
        <div class="actions"><button class="mini-btn" data-k="delete-upload" aria-label="Delete ${esc(f.path)}" title="Delete">🗑</button></div>
      </div>`).join('')}` : '';
}

async function knowledgeAction(action, el) {
  try {
    if (action === 'startstop') {
      const running = $('#kStartStop').textContent.startsWith('Stop');
      await api(`/knowledge/watcher/${running ? 'stop' : 'start'}`, { method: 'POST' });
    } else if (action === 'pause') {
      await api(`/knowledge/watcher/${$('#kPause').textContent === 'Resume' ? 'resume' : 'pause'}`, { method: 'POST' });
    } else if (action === 'rescan') await api('/knowledge/rescan', { method: 'POST' });
    else if (action === 'retry') { const r = await api('/knowledge/retry', { method: 'POST' }); toast(`Retrying ${r.reset} file(s)`); }
    else if (action === 'retry-one') await api(`/knowledge/retry?doc_id=${el.closest('[data-doc]').dataset.doc}`, { method: 'POST' });
    else if (action === 'delete-upload') {
      const name = el.closest('[data-upload]').dataset.upload;
      if (!confirm(`Delete "${name}"?\n\nIt's removed from search and answers now. The file is kept in Trash for 7 days, then removed.`)) return;
      const r = await api(`/knowledge/documents/${encodeURIComponent(name)}?confirm=true`, { method: 'DELETE' });
      toast(`Deleted "${name}"${r.projects_updated ? ` and removed it from ${r.projects_updated} project(s)` : ''}`);
    }
    else if (action === 'change') {
      const cur = $('#kFolder').textContent.replace('📁 ', '');
      const path = prompt('Folder to watch (absolute path). Whole drives, your entire user folder and system folders are not allowed.', cur);
      if (!path || path === cur) return;
      const r = await api('/knowledge/folder', { method: 'PUT', body: { path } });
      toast(`Now using ${r.folder}${r.removed_from_old_folder ? ` · removed ${r.removed_from_old_folder} file(s) from the old folder` : ''}`);
    } else if (action === 'rebuild') {
      if (!confirm('Rebuild the document index with the new embedding model?\n\nEvery document is embedded again (this can take a while). The current index stays active until the new one is complete and validated.')) return;
      await api('/knowledge/rebuild', { method: 'POST', body: { confirm: true } });
    } else if (action === 'cleanup') {
      if (!confirm('Delete the old index kept from before the last rebuild?')) return;
      await api('/knowledge/rebuild/cleanup', { method: 'POST' });
    } else if (action === 'help') {
      alert('How the knowledge folder works\n\n• New, changed, renamed and deleted files are picked up automatically.\n• Files still being copied are indexed once they stop changing.\n• A changed file replaces its old version only after the new version is indexed.\n• Deleted files are removed from search.\n• Skipped: unsupported types, empty files, and anything that looks like a password, key or token.\n• Nothing outside this folder is ever read.');
      return;
    }
    await refreshKnowledge();
  } catch (e) { toast(adminError(e)); }
}

/* -- companion access (Mode B) -- */
const ROLE_LABEL = { owner_device: 'Your device', member: 'Guest' };
const fmtTime = (t) => (t ? esc(String(t).replace('T', ' ').slice(0, 16)) + ' UTC' : '—');

async function renderCompanion() {
  const box = $('#companionBox');
  try {
    const st = await api('/companion');
    if (!st.this_device_is_host) {
      box.innerHTML = `<p class="small">This device${st.device_name ? ` (<b>${esc(st.device_name)}</b>)` : ''} is connected to Abhify.AI on another computer${st.authorized ? ` as ${st.role === 'member' ? '<b>a guest</b>: news, quizzes and guest chat only' : '<b>one of the owner\'s devices</b>'} ✅` : ' (not paired)'}. Membership and companion settings can only be changed on that computer.</p>`;
      return;
    }
    if (!st.enabled) {
      box.innerHTML = '<div class="row"><button class="btn btn-ghost btn-sm" data-c="on">Turn on companion access</button></div>';
      return;
    }
    const a = await api('/companion/admin');
    const pub = a.registration_mode === 'public';
    const devices = a.members.filter((m) => m.status === 'active');
    const stopped = a.members.filter((m) => m.status !== 'active').slice(0, 10);          // 10.1 (C4)
    const openInv = a.invitations.filter((i) => i.status === 'active' && i.label !== 'Pairing code');
    const cert = a.lan_certificate;                                                        // 10.1 (C1)
    const lanInfo = a.lan_access ? `<div class="step small"><b>Local network (HTTPS with this computer's own certificate)</b><br>
        ${a.lan_error ? `⚠️ ${esc(a.lan_error)}<br>` : ''}${(a.lan_urls || []).map((u) => `<code class="break">${esc(u)}</code>`).join(' ') || 'Restart Abhify.AI to start it.'}
        ${cert ? `<br>Certificate fingerprint (SHA-256): <code class="break">${esc(cert.fingerprint)}</code><br>The phone's browser warns ("not private"). Open the browser's certificate details and compare every group with this fingerprint. <b>Continue only if they match exactly; if they differ, or you can't see the fingerprint, don't continue.</b> With this certificate the microphone and a full app install may not work; Tailscale has a valid certificate and no warning.` : ''}
        ${a.repair_note ? `<br><span class="muted">${esc(a.repair_note)}</span>` : ''}
        <div class="row"><button class="btn btn-ghost btn-sm" data-c="new-cert">Make a new certificate…</button></div></div>` : '';
    box.innerHTML = `
      <p class="small">✅ On · port <b>${esc(a.port)}</b> · ${a.listening_on_lan ? '⚠️ listening on your local network' : 'this computer only (use Tailscale)'}${a.lan_access !== a.listening_on_lan ? ' · <b>restart Abhify.AI to apply the network setting</b>' : ''}</p>
      <p class="small">Phone over HTTPS (recommended): install Tailscale on this computer and the phone, then run <code class="break">${esc(a.tailscale_command)}</code></p>
      ${lanInfo}
      <div class="row"><button class="btn btn-primary btn-sm" data-c="pair">Pair one of my devices</button></div><div id="pairResult"></div>
      <div class="step small"><b>Registration: ${pub ? '⚠️ Public' : '🔒 Invite-only'}</b><br>
        ${pub ? 'Anyone who can reach this computer can join as a <b>guest</b> (news, quizzes, guest chat; never your data).'
              : 'Only devices with an invitation you create here can connect.'}
        <div class="row"><button class="btn btn-ghost btn-sm ${pub ? '' : 'danger'}" data-c="${pub ? 'mode-invite' : 'mode-public'}">${pub ? 'Return to invite-only' : 'Enable public registration…'}</button></div></div>
      <div class="step small"><b>Invite a device</b>
        <div class="row"><input id="invLabel" placeholder="Name (e.g. Asha's phone)" maxlength="40">
          <select id="invRole"><option value="member">Guest (no access to your data)</option><option value="owner_device">My own device (my chats, memories, documents)</option></select>
          <select id="invHours"><option value="24">valid 1 day</option><option value="72" selected>valid 3 days</option><option value="168">valid 7 days</option></select>
          <button class="btn btn-primary btn-sm" data-c="invite">Create invitation</button></div>
        <div id="invResult"></div></div>
      <div class="small"><b>Devices (${devices.length})</b>${devices.map((m) => `
        <div class="list-item"><div class="text">${esc(m.name)} <span class="muted">· ${ROLE_LABEL[m.role] || esc(m.role)}${m.origin === 'legacy' ? ' · paired before 2.0.0-dev.6' : ''}</span>
          <div class="meta">added ${fmtTime(m.created_at)} · last used ${fmtTime(m.last_seen_at)}${m.expires_at ? ` · access ends ${fmtTime(m.expires_at)}` : ''}${m.inactive_after ? ` · stops if unused until ${fmtTime(m.inactive_after)}` : ''}</div></div>
          <div class="actions"><button class="mini-btn" data-c="rev-member" data-id="${m.id}" title="Revoke this device">Revoke</button></div></div>`).join('') || '<p class="muted">No devices yet.</p>'}</div>
      ${stopped.length ? `<div class="small"><b>Expired or revoked (${stopped.length})</b>${stopped.map((m) => `
        <div class="list-item"><div class="text">${esc(m.name)} <span class="muted">· ${ROLE_LABEL[m.role] || esc(m.role)}</span>
          <div class="meta">stopped: ${esc(m.stopped_because || m.status)}${m.last_seen_at ? ` · last used ${fmtTime(m.last_seen_at)}` : ''}</div></div>
          <div class="actions"><button class="mini-btn" data-c="${m.role === 'member' ? 'repair-guest' : 'pair'}" title="Make a new code to pair it again">Pair again</button></div></div>`).join('')}</div>` : ''}
      ${openInv.length ? `<div class="small"><b>Open invitations (${openInv.length})</b>${openInv.map((i) => `
        <div class="list-item"><div class="text">${esc(i.label || 'Invitation')} <span class="muted">· ${ROLE_LABEL[i.role]}</span><div class="meta">expires ${fmtTime(i.expires_at)}</div></div>
          <div class="actions"><button class="mini-btn" data-c="rev-inv" data-id="${i.id}">Cancel</button></div></div>`).join('')}</div>` : ''}
      <div class="row">
        <button class="btn btn-ghost btn-sm" data-c="${a.lan_access ? 'lan-off' : 'lan-on'}">${a.lan_access ? 'Stop local-network access' : 'Allow local-network access (HTTPS)…'}</button>
        <button class="btn btn-ghost btn-sm danger" data-c="off">Turn off (revokes all devices)</button></div>`;
  } catch (e) { box.innerHTML = `<p class="muted small">${esc(e.message)}</p>`; }
}

async function companionAction(a, el) {
  try {
    if (a === 'off') {
      if (!confirm('Turn off companion access?\n\nEvery paired device and open invitation is revoked. Your chats, memories and documents are not affected.')) return;
      await api('/companion/disable', { method: 'POST' }); return renderCompanion();
    }
    if (a === 'mode-public') {
      if (!confirm('Enable PUBLIC registration?\n\nAnyone who can reach this computer (for example through your Tailscale network or local network) can register a device WITHOUT an invitation.\n\nThey join as GUESTS only: news, interview questions, quizzes and a guest chat. Guests never see your chats, memories or documents, and can never change settings.\n\nThis is not a hosted website: it only affects people who can already reach this computer.\n\nYou can return to invite-only at any time; existing guest devices stay until you revoke them.')) return;
      await api('/companion/registration-mode', { method: 'POST', body: { mode: 'public', confirm: true } }); return renderCompanion();
    }
    if (a === 'mode-invite') { await api('/companion/registration-mode', { method: 'POST', body: { mode: 'invite_only' } }); toast('Registration is invite-only again'); return renderCompanion(); }
    if (a === 'lan-on') {
      if (!confirm('Allow access from your local network?\n\nAfter a restart, Abhify.AI also listens on your network, ONLY over HTTPS (port 8443 or the next free one), with a certificate this computer makes for itself. The phone warns once; you compare the fingerprint shown here. Plain HTTP stays on this computer only. Paired-device checks still apply.\n\nPhones paired over the old http:// address need to pair again once.\n\nTailscale does NOT need this. Use it only on a trusted home network.')) return;
      await api('/companion/lan-access', { method: 'POST', body: { enabled: true, confirm: true } }); toast('Restart Abhify.AI to apply'); return renderCompanion();
    }
    if (a === 'lan-off') { await api('/companion/lan-access', { method: 'POST', body: { enabled: false } }); toast('Restart Abhify.AI to apply'); return renderCompanion(); }
    if (a === 'rev-member') {
      if (!confirm('Revoke this device? It loses access immediately.')) return;
      await api(`/companion/members/${el.dataset.id}/revoke`, { method: 'POST' }); return renderCompanion();
    }
    if (a === 'rev-inv') { await api(`/companion/invitations/${el.dataset.id}/revoke`, { method: 'POST' }); return renderCompanion(); }
    if (a === 'repair-guest') { $('#invRole').value = 'member'; $('#invLabel').focus(); toast('Create a new invitation for this guest below'); return; }
    if (a === 'new-cert') {
      if (!confirm('Make a new certificate for the local network?\n\nAfter a restart the fingerprint changes, so each phone sees the browser warning once more. Paired devices stay paired.')) return;
      const r = await api('/companion/certificate/renew', { method: 'POST' }); toast(`New certificate: ${r.fingerprint.slice(0, 19)}… Restart Abhify.AI to use it.`, 6000); return renderCompanion();
    }
    if (a === 'pair') {
      const r = await api('/companion/pair', { method: 'POST' });
      $('#pairResult').innerHTML = pairCodeHtml(r);
      $('#pairResult').scrollIntoView({ block: 'nearest' });
      return;
    }
    if (a === 'invite') {
      const r = await api('/companion/invitations', { method: 'POST', body: { label: $('#invLabel').value.trim(), role: $('#invRole').value, hours: +$('#invHours').value } });
      const lan = (r.lan_urls || [])[0];
      $('#invResult').innerHTML = `<p class="small"><b>Invitation code (shown once, single use, expires ${fmtTime(r.expires_at)}):</b><br><code class="break">${esc(r.code)}</code></p>
        <p class="small">On the phone, open <code class="break">https://&lt;your-pc&gt;.&lt;tailnet&gt;.ts.net/#invite=${esc(r.code)}</code> (after <code>${esc(r.tailscale_command)}</code>)${lan ? `, or on your local network <code class="break">${esc(lan)}/#invite=${esc(r.code)}</code>` : ''}. Send it privately.</p>`;
      return;
    }
    if (a === 'on' && !confirm('Turn on companion access?\n\nYour phone will be able to use Abhify.AI through this computer with an access token. Admin actions (backups, moving data, model downloads) stay limited to this computer. Never forward this port to the internet; use your home network or a private tunnel such as Tailscale.')) return;
    const r = await api('/companion/enable', { method: 'POST' });
    $('#companionBox').innerHTML = `${pairCodeHtml(r)}<p class="small">${esc(r.next_steps)}</p>
      <div class="row"><button class="btn btn-ghost btn-sm" data-c="done">Done</button></div>`;
  } catch (e) { toast(adminError(e)); }
}

/** 10.1 (C2): a one-time pairing code (15 minutes, single use). The device's real key is only in the redeem response, never
 *  in a link; the code in the link is useless once used or after 15 minutes. */
function pairCodeHtml(r) {
  const base = (r.lan_urls || [])[0] || 'https://<your-pc>.<tailnet>.ts.net';
  const link = `${base}/#invite=${r.pair_code}`;
  return `<div class="step small"><b>Pairing code (single use, valid until ${fmtTime(r.pair_expires_at)}):</b><br><code class="break">${esc(r.pair_code)}</code><br><br>
    On your phone, open <code class="break">${esc(link)}</code> within 15 minutes (it pairs the phone as one of your devices). Send it privately.</div>`;
}

/** Invitation link: https://pc-address/#invite=<code>. The code is redeemed ONCE for this device's own
 *  credential; the code is removed from the address bar immediately. */
async function readInviteLink() {
  const m = location.hash.match(/invite=([A-Za-z0-9_\-]{16,64})/);
  if (!m) return false;
  history.replaceState(null, '', location.pathname + location.search);
  await state.ready;
  const guess = /iphone/i.test(navigator.userAgent) ? 'iPhone' : /ipad/i.test(navigator.userAgent) ? 'iPad' : /android/i.test(navigator.userAgent) ? 'Android phone' : 'Browser';
  const name = (prompt('Name this device (shown to the computer\'s owner):', guess) || guess).slice(0, 40);
  try {
    const r = await api('/companion/redeem', { method: 'POST', body: { code: m[1], device_name: name } });
    store.set(LS.token, r.token);
    await checkConnection();
    toast(r.role === 'member' ? '✅ Joined as a guest' : '✅ Paired with your computer');
  } catch (e) { toast(`❌ ${e.message}`); }
  return true;
}

async function joinAsGuest() {
  const guess = /iphone/i.test(navigator.userAgent) ? 'iPhone' : /android/i.test(navigator.userAgent) ? 'Android phone' : 'Browser';
  try {
    const r = await api('/companion/register', { method: 'POST', body: { device_name: guess } });
    store.set(LS.token, r.token);
    await checkConnection();
    toast('✅ Joined as a guest');
  } catch (e) { toast(`❌ ${e.message}`); }
}

/** Phone pairing: https://pc-address/#pair=<token> stores the token and removes it from the URL.
 *  Runs at start-up AND on hashchange, so a link opened while the app is already open works too.
 *  Other open windows of the app pick the token up through the `storage` event. The fragment is never
 *  sent to the server, and the "Paired" message is only shown after the computer accepts the token. */
function readPairingLink() {
  const m = location.hash.match(/pair=([A-Za-z0-9_\-]{16,})/);
  if (!m) return false;
  store.set(LS.token, m[1]);
  history.replaceState(null, '', location.pathname + location.search);
  state.ready.then(() => setTimeout(() => {
    const h = state.health;
    toast(!h ? '🔗 Token saved. Your computer isn\'t reachable yet.'
      : h.authorized === false ? '❌ Your computer rejected this pairing link. Create a new one there.'
      : '✅ Paired with your computer');
  }, 300));
  return true;
}

async function checkUpdates() {
  $('#updateResult').textContent = 'Checking…';
  try {
    const r = await api('/updates/check', { method: 'POST' });
    const when = r.last_check_at ? ` · checked ${timeAgo(r.last_check_at * 1000)}` : '';
    $('#updateResult').innerHTML = r.error ? esc(r.error)
      : !r.configured ? `v${esc(r.current)} · no update source configured`
      : r.update_available ? `🎉 v${esc(r.latest)} available (signed by your trusted publisher)${!r.upgrade_supported ? ' · ⚠️ needs an intermediate version first' : ''}. <button class="btn btn-sm btn-primary" data-u="download">Download</button>`
      : `✅ Up to date (v${esc(r.current)})${when}`;
  } catch (e) { $('#updateResult').textContent = e.message; }
}

async function updateAction(a) {
  try {
    if (a === 'download') {
      $('#updateResult').textContent = 'Downloading and verifying…';
      const r = await api('/updates/download', { method: 'POST', timeout: 3600000 });
      $('#updateResult').innerHTML = `✅ v${esc(r.version)} downloaded and verified (size and SHA-256 match the signed manifest). <button class="btn btn-sm btn-primary" data-u="install">Install…</button>`;
    } else if (a === 'install') {
      if (!confirm('Install the update now?\n\nThe installer stops Abhify.AI, backs up your data and keeps it. No administrator rights are needed. The previous installer is kept so you can go back if needed.\n\nStart Abhify.AI again when the installer finishes.')) return;
      const r = await api('/updates/install', { method: 'POST', body: { confirm: true } });
      $('#updateResult').textContent = r.note;
    }
  } catch (e) { $('#updateResult').textContent = e.message; }
}

function bindM2Events() {
  $('#openKnowledge').addEventListener('click', openKnowledge);
  $('#kbInfo').addEventListener('click', openKnowledge);
  $('#knowledgeSheet').addEventListener('click', (e) => {
    if (e.target.id === 'knowledgeSheet') closeSheet('knowledgeSheet');
    const el = e.target.closest('[data-k]'); if (el) knowledgeAction(el.dataset.k, el);
  });
  const map = { kStartStop: 'startstop', kPause: 'pause', kRescan: 'rescan', kRetry: 'retry', kChange: 'change', kOpenHelp: 'help' };
  Object.entries(map).forEach(([id, a]) => $(`#${id}`).addEventListener('click', () => knowledgeAction(a)));
  $('#kFilter').addEventListener('change', (e) => { knowledgeUI.filter = e.target.value; refreshKnowledge(); });
  $('#companionBox').addEventListener('click', (e) => {
    const el = e.target.closest('[data-c]'); if (!el) return;
    if (el.dataset.c === 'done') renderCompanion(); else companionAction(el.dataset.c === 'new' ? 'on' : el.dataset.c, el);
  });
  $('#openSystem').addEventListener('click', renderCompanion);
  $('#checkUpdates').addEventListener('click', checkUpdates);
  $('#updateResult').addEventListener('click', (e) => { const el = e.target.closest('[data-u]'); if (el) updateAction(el.dataset.u); });
}

document.addEventListener('DOMContentLoaded', boot);

/* 9.0 UI audit: on a narrow phone the chat box sits between five buttons, so its hint is shortened to stay on one line */
document.addEventListener('DOMContentLoaded', () => {
  const t = document.getElementById('chatText'); if (!t || !window.matchMedia) return;
  const mq = window.matchMedia('(max-width: 420px)');
  const set = () => { t.placeholder = mq.matches ? 'Ask…' : 'Ask a question…'; };
  set(); if (mq.addEventListener) mq.addEventListener('change', set);
});
