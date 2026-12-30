/*
 * 9.6 dev.2 unified personal context (Web app, in-browser AI): the same rules as Android's chat/PersonalContext.kt and the
 * Windows backend/personal_context.py.
 *  - Home's goals, today's agenda, habits, study and focus lines (hub-core sections), when the question is about them;
 *  - the best-matching question and answer from the user's other chats in this browser (owner decision D2: on by default).
 * Ranking: relevance x recency x reliability (the user's words count fully, a model's answer at 0.6); one budget.
 * Local only: it is added to the in-browser model's prompt, never to anything sent anywhere; each part used is listed
 * under the answer. Keyword matching only (there is no embedding model in the browser).
 */

export const MAX_BUDGET = 900;
export const HEADER = '[Personal context from this browser: use it only if it helps answer this question]';
export const LANGUAGE_NOTE = 'Reply in the same language and mix the user writes in (Hindi, English or Hinglish; Hindi typed in English letters stays in English letters).';

const STOP = new Set(['the', 'a', 'an', 'and', 'or', 'of', 'to', 'in', 'is', 'are', 'was', 'were', 'what', 'how', 'why', 'when', 'for', 'on',
  'with', 'my', 'me', 'i', 'it', 'this', 'that', 'you', 'your', 'do', 'does', 'did', 'can', 'about', 'tell', 'please', 'kya',
  'hai', 'ka', 'ki', 'ke', 'ko', 'se', 'mein', 'aur', 'tha', 'thi', 'क्या', 'है', 'का', 'की', 'के', 'को', 'से', 'में', 'और']);

/** Words of 3+ letters (Devanagari marks included, 9.6 B2/B3), without common question words. */
export function terms(s) {
  return new Set((String(s || '').toLowerCase().match(/[\p{L}\p{M}\p{N}]{3,}/gu) || []).filter((w) => !STOP.has(w)));
}

/* ---------------------------------------------------------------- Home topics */
const B = '(?<![\\p{L}\\p{M}])', E = '(?![\\p{L}\\p{M}])';
const PERSONAL = new RegExp(B + "(my|mine|i|i'm|i've|am i|do i|have i|mera|meri|mere|mujhe|maine|मेरा|मेरी|मेरे|मुझे|मैंने)" + E, 'iu');
const TOPICS = {
  agenda: new RegExp(B + '(agenda|schedule|calendar|meetings?|appointments?|events? today|plans? (for )?today|आज का (प्लान|शेड्यूल))' + E, 'iu'),
  goals: new RegExp(B + '(goals?|targets?|milestones?|lakshya|लक्ष्य)' + E, 'iu'),
  habits: new RegExp(B + '(habits?|streaks?|routines?|aadat|आदत|आदतें)' + E, 'iu'),
  study: new RegExp(B + '(study|studies|studying|courses?|lessons?|syllabus|padhai|पढ़ाई)' + E, 'iu'),
  focus: new RegExp(B + '(focus (time|sessions?|minutes)|pomodoros?)' + E, 'iu'),
};
const ALWAYS_PERSONAL = new Set(['agenda', 'focus']);

export function topics(q) {
  const personal = PERSONAL.test(q || '');
  return new Set(Object.keys(TOPICS).filter((k) => TOPICS[k].test(q || '') && (personal || ALWAYS_PERSONAL.has(k))));
}

export function hubParts(sections, wanted) {
  return (sections || []).filter((s) => wanted.has(s.id) && s.items?.length)
    .map((s) => [`your ${s.title.toLowerCase()} (Home, in this browser)`, s.items.map((i) => '- ' + i.text).join('\n')]);
}

/* ---------------------------------------------------------------- other chats */
const REMEMBER = /^\s*(please\s+)?remember( that)?\b/i;

export function age(ms) {
  const d = Math.floor(ms / 86400000);
  return ms < 3600000 ? 'just now' : d < 1 ? 'today' : d === 1 ? 'yesterday' : d < 30 ? `${d} days ago` : `${Math.floor(d / 30)} month${d >= 60 ? 's' : ''} ago`;
}

/** Question/answer pairs from stored messages ({cid, role, content, at}, any order) of chats other than [cid]. */
export function pairs(messages, cid) {
  const byChat = new Map();
  for (const m of messages || []) if (m.cid !== cid) (byChat.get(m.cid) || byChat.set(m.cid, []).get(m.cid)).push(m);
  const out = [];
  for (const [c, ms] of byChat) {
    ms.sort((a, b) => (a.id ?? a.at) - (b.id ?? b.at));
    const title = String(ms.find((m) => m.role === 'user')?.content || 'Chat').split('\n')[0].slice(0, 60);
    for (let i = 0; i + 1 < ms.length; i++) {
      if (ms[i].role === 'user' && ms[i + 1].role !== 'user') out.push({ cid: c, title, at: ms[i].at || 0, question: ms[i].content, answer: ms[i + 1].content });
    }
  }
  return out;
}

export function rankChats(question, hits, now, limit = 2) {
  const q = terms(question);
  if (!q.size) return [];
  const floor = Math.min(2, q.size);
  const ranked = [];
  for (const h of hits) {
    if (!String(h.question || '').trim() || !String(h.answer || '').trim() || REMEMBER.test(h.question)) continue;
    const tq = terms(h.question);
    let inQ = 0, inA = 0;
    for (const w of tq) if (q.has(w)) inQ++;
    for (const w of terms(h.answer)) if (!tq.has(w) && q.has(w)) inA++;
    if (inQ + inA < floor) continue;
    const days = Math.max(0, now - h.at) / 86400000;
    ranked.push({ ...h, score: (inQ + 0.6 * inA) / q.size / (1 + days / 30) });
  }
  ranked.sort((a, b) => b.score - a.score);
  const seen = new Set(), out = [];
  for (const r of ranked) { if (seen.has(r.cid)) continue; seen.add(r.cid); out.push(r); if (out.length >= limit) break; }
  return out;
}

export function chatPart(r, now) {
  const one = (s, n) => String(s).replace(/\s+/g, ' ').trim().slice(0, n);
  return [`earlier chat "${r.title.slice(0, 40)}" (${age(now - r.at)})`, `The user asked: ${one(r.question, 200)}\nThe answer then: ${one(r.answer, 360)}`];
}

/* ---------------------------------------------------------------- one budget */
export function assemble(hub, chats, budget = MAX_BUDGET, cap = 420) {
  const b = Math.min(budget, MAX_BUDGET), out = [], used = [];
  let size = 0;
  for (const [label, text] of [...hub, ...chats]) {
    const room = Math.min(cap, b - size - label.length - 8);
    if (room <= 40) break;
    const body = text.length <= room ? text : text.slice(0, room).replace(/\n[^\n]*$/, '') + '…';
    out.push(`[${label}]\n${body}`); used.push(label); size += label.length + body.length + 6;
  }
  if (!out.length) return { text: '', labels: [] };
  return { text: '\n\n' + HEADER + '\n\n' + out.join('\n\n'),
    labels: used.map((l) => (l.startsWith('earlier chat ') ? 'Earlier chat: ' + l.slice(13) : 'Home: ' + l.split(' (Home')[0].replace(/^your /, ''))) };
}

/* ---------------------------------------------------------------- D3: reply in the user's language */
const HINGLISH = /(?<![\p{L}])(hai|hain|kya|kyun|kyon|kaise|kaisa|nahi|nahin|mujhe|mera|meri|mere|aap|tum|batao|bataiye|karo|kar|raha|rahi|tha|thi|kuch|accha|acha|matlab|samjhao|chahiye|hoga|wala|wali)(?![\p{L}])/giu;
/** Devanagari, or two or more common Hinglish words ("abhi" is left out: it's the assistant's name). Null for English. */
export function languageNote(q) {
  const s = String(q || '');
  if (/[ऀ-ॿ]/.test(s)) return LANGUAGE_NOTE;
  return new Set((s.match(HINGLISH) || []).map((w) => w.toLowerCase())).size >= 2 ? LANGUAGE_NOTE : null;
}

/**
 * The whole step for one answer. [src]: { messages(): Promise<list>, sections(): Promise<list>, earlierChats, homeTopics }.
 * Never throws; a failure adds nothing.
 */
export async function gather(question, cid, src, now = Date.now()) {
  try {
    const wanted = src.homeTopics ? topics(question) : new Set();
    const hub = wanted.size ? hubParts(await src.sections(), wanted) : [];
    const chats = src.earlierChats ? rankChats(question, pairs(await src.messages(), cid), now).map((r) => chatPart(r, now)) : [];
    return assemble(hub, chats);
  } catch { return { text: '', labels: [] }; }
}
