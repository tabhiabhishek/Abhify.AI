/* 9.6 dev.3 memory intelligence for the Web app: same rules as backend/memory_checks.py and Android's MemoryKit/MemoryReview
   (shared cases in backend/tests/data/memory_checks_cases.json). Pure: no storage, no network. Everything only SUGGESTS:
   nothing is merged, replaced, deleted or saved without the user's choice. */

export const DAY = 86400000;
const STOP = new Set(['the', 'a', 'an', 'and', 'or', 'of', 'to', 'in', 'is', 'are', 'i', 'me', 'my', 'you', 'your', 'what', 'how', 'why', 'it',
  'for', 'on', 'with', 'this', 'that', 'be', 'do', 'does', 'can', 'should', 'about', 'please']);

export function terms(s) {
  return new Set((String(s || '').toLowerCase().match(/[\p{L}\p{M}\p{N}+#]+/gu) || []).filter((w) => w.length >= 2 && !STOP.has(w)));
}

/** 10.4.0-dev.2 (B7): the memories a question needs, the same rule as Windows (memory_service.memory_context): with up to
 *  [small] memories all of them; otherwise the pinned ones (up to [pinned]) plus the [limit] that share the most words with the
 *  question (any script: Hindi words stay whole). Before, the last 20 memories went into every answer. */
export function relevantMemories(question, mems, { small = 8, limit = 4, pinned = 5 } = {}) {
  const all = mems || [];
  if (all.length <= small) return all;
  const q = terms(question);
  const pins = all.filter((m) => m.pinned).slice(-pinned);
  const scored = all.filter((m) => !m.pinned).map((m) => {
    const t = terms(m.content); let n = 0;
    for (const w of q) if (t.has(w)) n++;
    return [n, m];
  }).filter(([n]) => n > 0)
    .sort((a, b) => b[0] - a[0] || (b[1].importance || 2) - (a[1].importance || 2) || (b[1].updated_at || b[1].created_at || 0) - (a[1].updated_at || a[1].created_at || 0))
    .slice(0, limit).map(([, m]) => m);
  return [...pins, ...scored];
}
const bare = (s) => String(s || '').toLowerCase().trim().replace(/[.।]+$/u, '');

export function similar(a, b) {
  const na = bare(a), nb = bare(b);
  if (na === nb || (na.length > 12 && nb.includes(na)) || (nb.length > 12 && na.includes(nb))) return true;
  const ta = terms(a), tb = terms(b);
  if (!ta.size || !tb.size) return false;
  const inter = [...ta].filter((w) => tb.has(w)).length;
  return inter / new Set([...ta, ...tb]).size >= 0.7;
}
export const duplicateOf = (content, items) => items.find((m) => similar(content, m.content)) || null;

// ------------------------------------------------------------------ contradictions
function norm(v) {
  let s = String(v || '').toLowerCase().trim().replace(/^[.,;!"'।]+|[.,;!"'।]+$/gu, '');
  for (const p of ['a ', 'an ', 'the ']) if (s.startsWith(p)) s = s.slice(p.length);
  return s.trim();
}
const LEAD = /^(?:the user(?:'s)?|user(?:'s)?|i am|i'm|i|my|he|she|they)\s+/i;
const HI_TAIL = '(?:\\s+(?:hoon|hun|hu|hoo|hai|h|हूँ|हूं|हैं|है))?';
const PATTERNS = [
  [/^(preferred|favou?rite|main|primary|current|target|dream|native) ([a-z][a-z ]{1,30}?)\s*(?:is|:|=|-)\s*(.+)$/i,
    (m) => [`${m[1].toLowerCase().replace('favourite', 'favorite')} ${m[2].toLowerCase().trim()}`, norm(m[3]), null]],
  [/^(?:lives|live|living|is based|based) in (.+)$/i, (m) => ['lives in', norm(m[1]), null]],
  [/^(?:works|work|working) (?:at|for) (.+)$/i, (m) => ['works at', norm(m[1]), null]],
  [/^(?:is |am )?(?:works|work|working) as (.+)$/i, (m) => ['works as', norm(m[1]), null]],
  [/^name is (.+)$/i, (m) => ['name', norm(m[1]), null]],
  [/^uses (.+?) for (.+)$/i, (m) => [`uses for ${norm(m[2])}`, norm(m[1]), null]],
  [new RegExp('^(?:main|mai|mein|मैं)\\s+(.+?)\\s+(?:mein|me|mai|में)\\s+(?:rehta|rehti|rahta|rahti|रहता|रहती)' + HI_TAIL + '$', 'iu'),
    (m) => ['lives in', norm(m[1]), null]],
  [new RegExp('^(?:main|mai|mein|मैं)\\s+(.+?)\\s+(?:mein|me|mai|par|pe|में|पर)\\s+(?:kaam|kam|naukri|काम|नौकरी)\\s+(?:karta|karti|करता|करती)' + HI_TAIL + '$', 'iu'),
    (m) => ['works at', norm(m[1]), null]],
  [/^(?:mera|meri|मेरा)\s+(?:naam|नाम)\s+(.+?)\s+(?:hai|h|है)$/iu, (m) => ['name', norm(m[1]), null]],
  [/^(?:mera|meri|मेरा|मेरी)\s+(?:favourite|favorite|pasandida|pasandeeda|पसंदीदा)\s+(\S+)\s+(.+?)\s+(?:hai|h|है)$/iu,
    (m) => [`favorite ${m[1].toLowerCase()}`, norm(m[2]), null]],
  [/^(?:prefers|prefer|likes|like) (.+?)(?: (?:over|to|rather than|instead of) (.+))?$/i, (m) => ['prefers', norm(m[1]), m[2] ? norm(m[2]) : null]],
];

export function slot(content) {
  const c = String(content || '').trim().replace(/[.।]+$/u, '').replace(LEAD, '').trim();
  for (const [rx, f] of PATTERNS) { const m = c.match(rx); if (m) return f(m); }
  return null;
}
const deva = (v) => /[ऀ-ॿ]/u.test(v);
export function contradicts(a, b, related = () => false) {
  const x = slot(a), y = slot(b);
  if (!x || !y || x[0] !== y[0] || x[1] === y[1] || similar(x[1], y[1])) return false;
  if (deva(x[1]) !== deva(y[1])) return false;                   // "Pune" vs "पुणे": never flagged
  if (x[0] !== 'prefers') return true;
  return x[1] === y[2] || y[1] === x[2] || related(x[1], y[1]);
}
export const conflictWith = (content, items) => items.find((m) => contradicts(content, m.content)) || null;

// ------------------------------------------------------------------ sensitive content
function luhn(s) {
  const d = [...s].filter((c) => /\d/.test(c)).map(Number);
  if (d.length < 13 || d.length > 19) return false;
  let sum = 0, alt = false;
  for (let i = d.length - 1; i >= 0; i--) { let n = d[i]; if (alt) { n *= 2; if (n > 9) n -= 9; } sum += n; alt = !alt; }
  return sum % 10 === 0;
}
export function sensitive(text) {
  const t = String(text || ''), out = [];
  if (/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/.test(t)) out.push('email address');
  if ([...t.matchAll(/(?<!\d)(\+?\d[\d\s-]{8,}\d)(?!\d)/g)].some((m) => { const n = (m[1].match(/\d/g) || []).length; return n >= 10 && n <= 13 && !luhn(m[1]); })) out.push('phone number');
  if ([...t.matchAll(/(?<!\d)(?:\d[ -]?){13,19}(?!\d)/g)].some((m) => luhn(m[0]))) out.push('card number');
  if (/(?<!\d)\d{4}\s?\d{4}\s?\d{4}(?!\d)/.test(t)) out.push('ID number (12 digits)');
  if (/\b[A-Z]{5}\d{4}[A-Z]\b/.test(t)) out.push('PAN number');
  if (/\b(password|passcode|pin|otp|cvv)\b/i.test(t)) out.push('password or PIN');
  if (/\b(diagnos|medical|disease|medication|religion|caste|sexual|bank account|account number|ifsc)/i.test(t)) out.push('health/financial/personal-category detail');
  return out;
}

export function rememberBlock(content, items) {
  const sens = sensitive(content);
  if (sens.length) return `Not saved to memory: it seems to contain a sensitive detail (${sens.join(', ')}). Add it in Memory yourself if you really want to.`;
  const d = duplicateOf(content, items);
  if (d) return `Already in memory: "${String(d.content).slice(0, 80)}". Nothing new was saved.`;
  const c = conflictWith(content, items);
  if (c) return `Not saved to memory: it may contradict "${String(c.content).slice(0, 80)}". Open Memory to keep both or replace it.`;
  return null;
}

// ------------------------------------------------------------------ review findings
export const pairKey = (kind, ids) => kind + ':' + ids.map(String).sort().join('|');

export function findings(items, now, dismissed = new Set(), unusedDays = 0) {
  const out = [];
  const ms = [...items].sort((a, b) => (b.updated_at ?? b.created_at ?? 0) - (a.updated_at ?? a.created_at ?? 0));
  for (let i = 0; i < ms.length; i++) for (let j = i + 1; j < ms.length; j++) {
    const a = ms[i], b = ms[j];
    if (contradicts(a.content, b.content)) out.push({ kind: 'conflict', ids: [a.id, b.id], reason: `Same topic (${slot(a.content)[0]}), different answers.` });
    else if (similar(a.content, b.content)) out.push({ kind: 'duplicate', ids: [a.id, b.id], reason: 'Almost the same text.' });
  }
  if (unusedDays > 0) for (const m of ms) {
    const gone = m.expires_at !== null && m.expires_at !== undefined && m.expires_at < now;
    const created = m.created_at ?? now;
    if (!gone && !m.use_count && !m.last_used_at && created < now - unusedDays * DAY)
      out.push({ kind: 'unused', ids: [m.id], reason: `Never used in an answer in ${unusedDays}+ days. Keep it, or delete it if it no longer helps.` });
  }
  const order = { conflict: 0, duplicate: 1, unused: 2 };
  return out.map((f) => ({ ...f, key: pairKey(f.kind, f.ids) })).filter((f) => !dismissed.has(f.key)).sort((a, b) => order[a.kind] - order[b.kind]);
}

// ------------------------------------------------------------------ why it's useful
const CATEGORY_WHY = {
  preference: 'Shapes how Abhi answers you.', preferences: 'Shapes how Abhi answers you.',
  goal: 'Keeps answers aimed at your goals.', 'learning goals': 'Keeps answers aimed at your goals.', 'career goals': 'Keeps answers aimed at your goals.',
  weak_topic: 'Lets Abhi spend more time on topics you find hard.',
  fact: 'Saves you repeating it.', 'personal facts': 'Saves you repeating it.',
  'professional profile': 'Helps with job, interview and CV answers.',
  'technical skills': 'Lets Abhi match explanations to what you already know.',
  'active projects': 'Gives answers about your projects the right background.',
  corrections: 'Stops Abhi repeating a mistake you corrected.',
};
export function whyUseful(m) {
  if (String(m.purpose || '').trim()) return 'Why: ' + String(m.purpose).trim();
  const n = Number(m.use_count || 0);
  if (n) return `Helped ${n} answer${n !== 1 ? 's' : ''}.`;
  return CATEGORY_WHY[String(m.category || '').toLowerCase()] || 'Not used in an answer yet.';
}

// ------------------------------------------------------------------ in-chat corrections
const CORRECTION = [
  /^\s*(?:(?:no|nope|nah|sorry|oops)[\s,.!]+(?:actually[\s,]+)?(?:i\s+meant|i\s+mean)|(?:actually[\s,]+)?i\s+meant|what\s+i\s+meant\s+(?:was|is)|correction\s*:)\s+([\s\S]+)$/i,
  /^\s*(?:(?:nahi|nahin|nai|na)[\s,.!]+(?:mera\s+)?|mera\s+)matlab\s+([\s\S]+?)(?:\s+(?:tha|thi|hai|h))?\s*[.!?]*$/i,
  /^\s*(?:(?:नहीं|ना)[\s,.!।]+(?:मेरा\s+)?|मेरा\s+)मतलब\s+([\s\S]+?)(?:\s+(?:था|थी|है))?\s*[.!?।]*$/u,
];
export const CORRECTION_NOTE = "The user is correcting something said earlier in this chat. Use the corrected version from now on, say "
  + "briefly that you've taken it into account, and don't repeat the earlier mistake.";

export function correction(text) {
  for (const rx of CORRECTION) {
    const m = String(text || '').match(rx);
    if (m && m[1].trim().length >= 2) return m[1].trim().replace(/[.!?।]+$/u, '').trim();
  }
  return null;
}
export const correctionNote = (text) => (correction(text) ? CORRECTION_NOTE : null);

export function correctionOffer(text, previousUser, items) {
  const fixed = correction(text);
  if (!fixed) return null;
  for (const m of items) if (contradicts(fixed, m.content)) return m;
  const nw = terms(fixed), old = new Set([...terms(previousUser || '')].filter((w) => !nw.has(w)));
  for (const m of items) {
    const mt = terms(m.content);
    if (!mt.size) continue;
    const shared = [...old].filter((w) => mt.has(w)).length;
    if (shared / mt.size >= 0.5 && ![...nw].every((w) => mt.has(w))) return m;
  }
  return null;
}
export const offerNote = (m) => `You corrected something that your memory still has: "${String(m.content).slice(0, 80)}". `
  + 'Edit it in Memory, or say "remember that …" with the right version. Nothing was changed.';
