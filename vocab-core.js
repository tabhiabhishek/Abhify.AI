/* 10.3 P1: Personal Vocabulary rules (port of backend/vocab_core.py; backend/tests/data/vocab_cases.json pins Python, JS
   and Kotlin). An entry: { term, sounds_like: [..], lang: 'en' | 'hi' | 'hinglish' }. Used as a hint where a recognizer
   accepts one, and as an explained correction after recognition: whole words only, ambiguous phrases left as heard,
   every change listed. Stays on this device. */

export const MAX_ENTRIES = 200, MAX_TEXT = 60, MAX_SOUNDS = 5, MAX_WORDS = 6, HINT_LIMIT = 30;
export const LANGS = ['en', 'hi', 'hinglish'];
export const COMMON = new Set(`
a an the and or but if so to of in on at by for with from up down out over into is am are was were be been being do does
did have has had i me my mine you your he she it its we us our they them their this that these those what which who whom
whose when where why how not no yes ok okay please thanks thank hi hello hey open close show find search play stop start
go get make take call send note notes task tasks one two three four five six seven eight nine ten all any some more most
very just only also then there here now today tomorrow yesterday time new old good bad
hai hain tha thi the ho hoga kya kyun kaise kab kahan kaun ka ki ke ko se me mein main mera meri mere tum aap hum yeh ye
woh wo vo aur ya par pe na nahi nahin haan ji abhi bas kuch sab ek do teen karo kar kare raha rahi
है हैं था थी का की के को से में मैं मेरा मेरी तुम आप हम यह वह और या पर नहीं हाँ जी अभी कुछ सब एक दो
`.split(/\s+/).filter(Boolean));

const WORD = /[\p{L}\p{M}\p{N}]/u;
const squash = (s) => String(s ?? '').split(/\s+/).filter(Boolean).join(' ');
const cut = (s, n) => Array.from(s).slice(0, n).join('');
const lowerKey = (a, b) => { const x = a.toLowerCase(), y = b.toLowerCase(); return x < y ? -1 : x > y ? 1 : 0; };

/** The text as alternating runs: [run, isWord]. */
export function segments(text) {
  const out = [];
  for (const ch of String(text ?? '')) {
    const w = WORD.test(ch);
    if (out.length && out[out.length - 1][1] === w) out[out.length - 1][0] += ch;
    else out.push([ch, w]);
  }
  return out;
}
export const words = (text) => segments(text).filter(([, w]) => w).map(([s]) => s.toLowerCase());

/** [clean entry, null] or [null, a reason the user can act on]. */
export function validate(entry) {
  const term = cut(squash(entry?.term), MAX_TEXT);
  if (!words(term).length) return [null, 'Type the word or phrase as it should be written.'];
  let raw = entry?.sounds_like || [];
  if (typeof raw === 'string') raw = raw.split(',');
  const sounds = [];
  const termKey = words(term).join(' ');
  for (const s0 of raw) {
    const s = cut(squash(s0), MAX_TEXT);
    const w = words(s);
    if (!w.length) continue;
    if (w.length > MAX_WORDS) return [null, `"${s}" is too long: use at most ${MAX_WORDS} words.`];
    if (w.join(' ') === termKey) continue;
    if (w.every((x) => COMMON.has(x))) return [null, `"${s}" is a common word, so correcting it could change what you meant.`];
    if (!sounds.map((x) => words(x).join(' ')).includes(w.join(' '))) sounds.push(s);
  }
  const lang = LANGS.includes(entry?.lang) ? entry.lang : 'en';
  return [{ term, sounds_like: sounds.slice(0, MAX_SOUNDS), lang }, null];
}

export function cleanList(entries) {
  const out = [], seen = new Set();
  for (const e of entries || []) {
    if (!e || typeof e !== 'object' || Array.isArray(e)) continue;
    const [c] = validate(e);
    const key = c ? words(c.term).join(' ') : null;
    if (c && !seen.has(key)) { seen.add(key); out.push(c); }
    if (out.length >= MAX_ENTRIES) break;
  }
  return out;
}

export const hintTerms = (entries, limit = HINT_LIMIT) => cleanList(entries).map((e) => e.term).slice(0, limit);

export function correct(text, entries) {
  const heard = String(text ?? '');
  const es = cleanList(entries);
  const result = { text: heard, heard, changes: [], skipped: [] };
  if (!es.length || !heard.trim()) return result;
  const sounds = new Map(), terms = new Map();
  for (const e of es) {
    const tk = words(e.term).join('\u0000');
    if (!terms.has(tk)) terms.set(tk, e.term);
    for (const s of e.sounds_like) {
      const k = words(s).join('\u0000');
      if (!sounds.has(k)) sounds.set(k, new Set());
      sounds.get(k).add(e.term);
    }
  }
  const klen = (k) => k.split('\u0000').length;
  const longest = Math.max(1, ...[...sounds.keys()].map(klen), ...[...terms.keys()].map(klen));
  const segs = segments(heard);
  const widx = segs.map((s, i) => (s[1] ? i : -1)).filter((i) => i >= 0);
  const out = [];
  let pos = 0, i = 0;
  while (i < widx.length) {
    let hit = null;
    for (let n = Math.min(longest, widx.length - i); n > 0; n--) {
      const span = widx.slice(i, i + n);
      let gap = false;
      for (let j = 0; j + 1 < span.length && !gap; j++) for (let k = span[j] + 1; k < span[j + 1]; k++) if (!/^\s+$/.test(segs[k][0])) gap = true;
      if (gap) continue;
      const key = span.map((k) => segs[k][0].toLowerCase()).join('\u0000');
      if (sounds.has(key) || terms.has(key)) { hit = [n, span, key]; break; }
    }
    if (!hit) { i += 1; continue; }
    const [n, span, key] = hit;
    const said = segs.slice(span[0], span[span.length - 1] + 1).map(([s]) => s).join('');
    const options = new Set(sounds.get(key) || []);
    if (terms.has(key)) options.add(terms.get(key));
    if (options.size > 1) result.skipped.push({ from: said, options: [...options].sort(lowerKey) });
    else {
      const to = [...options][0];
      if (said !== to) {
        out.push(segs.slice(pos, span[0]).map(([s]) => s).join(''));
        out.push(to);
        pos = span[span.length - 1] + 1;
        result.changes.push({ from: said, to, kind: terms.has(key) ? 'case' : 'sounds_like' });
      }
    }
    i += n;
  }
  out.push(segs.slice(pos).map(([s]) => s).join(''));
  result.text = out.join('');
  return result;
}

/** One line for the screen, or null. */
export function explain(result) {
  const parts = (result?.changes || []).map((c) => `"${c.from}" → "${c.to}"`);
  const skips = (result?.skipped || []).map((s) => `"${s.from}" (could be ${s.options.join(' or ')})`);
  if (!parts.length && !skips.length) return null;
  let line = parts.length ? `Corrected after recognition with your vocabulary: ${parts.join(', ')}.` : '';
  if (skips.length) line += (line ? ' ' : '') + `Left as heard: ${skips.join(', ')}.`;
  return line;
}
