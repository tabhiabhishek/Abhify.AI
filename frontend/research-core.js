/* research-core.js: 7.7 Knowledge & Research Intelligence rules (pure). Same rules as backend/research_core.py and Android
   workspace/ResearchCore.kt; shared cases in backend/tests/data/research_cases.json. */
import { pct } from './hub-core.js';

export const KINDS = ['document', 'memory', 'lesson', 'story', 'conversation', 'project', 'note', 'transcript', 'video_scene', 'image_text'];   // 9.9 dev.4
export const KIND_TEXT = { document: 'document', memory: 'memory', lesson: 'lesson', story: 'STAR story', conversation: 'chat', project: 'project', note: 'note',
  transcript: 'transcript', video_scene: 'video scene', image_text: 'image text' };   // 9.9 dev.4
export const MAX_PINS = 30, MAX_EXCERPT = 1200, MAX_NOTES = 10000, MAX_NOTEBOOKS = 100, CLAIM_WORDS = 4;
const CITE = /\[S(\d{1,3}(?:\s*,\s*S?\d{1,3})*)\]/g;
const SPLIT = /(?<=[.!?])\s+|\n+/;
const squash = (s) => String(s ?? '').split(/\s+/).filter(Boolean).join(' ');

export function validatePin(p) {
  const kind = String(p.kind ?? '');
  if (!KINDS.includes(kind)) throw new Error('Unknown source type.');
  const ref = squash(p.ref).slice(0, 200);
  if (!ref) throw new Error('A source needs a reference.');
  const day = typeof p.day === 'number' && Number.isFinite(p.day) ? Math.trunc(p.day) : null;
  return { kind, ref, title: squash(p.title).slice(0, 160) || KIND_TEXT[kind], excerpt: String(p.excerpt ?? '').trim().slice(0, MAX_EXCERPT), day };
}

export function addPin(pins, pin) {
  const p = validatePin(pin);
  if (pins.some((x) => x.kind === p.kind && x.ref === p.ref)) return { pins: [...pins], added: false };
  if (pins.length >= MAX_PINS) throw new Error(`A notebook holds up to ${MAX_PINS} sources.`);
  return { pins: [...pins, p], added: true };
}

export function validateNotebook(nb) {
  const title = squash(nb.title);
  if (!title) throw new Error('Give the notebook a title.');
  const pins = nb.pins || [];
  if (pins.length > MAX_PINS) throw new Error(`A notebook holds up to ${MAX_PINS} sources.`);
  return { ...nb, title: title.slice(0, 120), question: String(nb.question ?? '').trim().slice(0, 500), notes: String(nb.notes ?? '').slice(0, MAX_NOTES), pins: pins.map(validatePin) };
}

export function freshness(day, today) {
  if (day === null || day === undefined) return 'date unknown';
  const n = today - Math.trunc(day);
  if (n <= 0) return 'today';
  if (n === 1) return 'yesterday';
  if (n < 14) return `${n} days ago`;
  if (n < 60) return `${Math.floor(n / 7)} weeks ago`;
  if (n < 365) return `${Math.floor(n / 30)} months ago`;
  return 'over a year ago';
}

export function prompt(question, pins, notes = '') {
  const lines = ['Answer the question using ONLY the numbered sources below. After every sentence that uses a source, cite it '
    + "with its number in square brackets, like [S1] or [S1, S2]. If the sources don't answer the question, say so "
    + 'plainly. Do not use outside knowledge. Keep it under 250 words.', '', `Question: ${squash(question)}`, '', 'Sources:'];
  pins.forEach((p, i) => lines.push(`[S${i + 1}] (${KIND_TEXT[p.kind] || p.kind}) ${p.title}: ${squash(p.excerpt)}`));
  if (squash(notes)) lines.push('', "My notes (not a source, don't cite):", String(notes).trim().slice(0, 2000));
  return lines.join('\n');
}

export function sentences(text) { return String(text ?? '').split(SPLIT).map((s) => s.trim()).filter(Boolean); }

export function check(text, nSources) {
  const cited = new Set(), invalid = new Set(), uncited = [];
  let claims = 0;
  sentences(text).forEach((s, i) => {
    const nums = [...s.matchAll(CITE)].flatMap((m) => (m[1].match(/\d+/g) || []).map(Number));
    const words = s.replace(CITE, ' ').split(/\s+/).filter(Boolean).length;
    for (const n of nums) (n >= 1 && n <= nSources ? cited : invalid).add(n);
    if (words >= CLAIM_WORDS) { claims += 1; if (!nums.some((n) => n >= 1 && n <= nSources)) uncited.push(i); }
  });
  const num = (a, b) => a - b;
  const unused = []; for (let n = 1; n <= nSources; n++) if (!cited.has(n)) unused.push(n);
  return { cited: [...cited].sort(num), invalid: [...invalid].sort(num), uncited, claims, coverage: claims ? pct(claims - uncited.length, claims) : 100,
    unused, ok: !invalid.size && !uncited.length && claims > 0 };
}
