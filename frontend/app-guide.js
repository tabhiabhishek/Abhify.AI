/* 8.9 app guide for the Web app's on-device AI: same rule as backend/app_guide.py and Android intel/AppGuide.kt
   (tests: backend/tests/data/guide_cases.json). A question about the app gets the 1-2 best-matching sections of
   app-guide.md (the same file on every platform) added to the prompt. Pure functions; loading the file is the caller's. */
export const MAX_SECTIONS = 2;
export const MAX_CHARS = 1800;
export const INTENT = ['abhify', 'what can you do', 'this app', 'the app', 'app me', 'app mein', 'in the app', 'setting', 'settings', 'feature',
  'how do i', 'how to', 'how can i', 'where is', 'where do i', 'where can i', 'turn on', 'turn off', 'enable', 'disable', 'kaise', 'kahan',
  'kahaan', 'kaha', 'chalu'];
const norm = (s) => (String(s ?? '').toLowerCase().match(/[a-z0-9]+/g) || []).join(' ');

export function parse(md) {
  const out = []; let cur = null;
  for (const line of String(md || '').split(/\r?\n/)) {
    if (line.startsWith('## ')) { cur = { title: line.slice(3).trim(), keys: [], text: '' }; out.push(cur); }
    else if (cur && line.startsWith('keys:')) cur.keys = line.slice(5).split(',').map((k) => k.trim().toLowerCase()).filter(Boolean);
    else if (cur && line.trim()) cur.text = `${cur.text} ${line.trim()}`.trim();
  }
  return out;
}
function has(q, words, phrase) { return phrase.includes(' ') ? ` ${q} `.includes(` ${phrase} `) : words.has(phrase); }

export function match(question, sections) {
  const q = norm(question), words = new Set(q.split(' ').filter(Boolean));
  const intent = INTENT.some((w) => has(q, words, w));
  const scored = [];
  sections.forEach((s, i) => {
    const score = s.keys.filter((k) => has(q, words, norm(k))).length;
    if (score >= (intent ? 1 : 2)) scored.push([score, i, s]);
  });
  scored.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  return scored.slice(0, MAX_SECTIONS).map((x) => x[2]);
}

export function block(question, sections, state = '') {
  const hits = match(question, sections);
  if (!hits.length) return '';
  const body = hits.map((s) => `## ${s.title}\n${s.text}`).join('\n');
  const text = ('\n\nAbout this app (the Abhify.AI guide; use it for questions about the app and point to where things are):\n' + body).slice(0, MAX_CHARS);
  return text + (state ? `\nCurrent settings on this device: ${state}` : '');
}
