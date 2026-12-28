/* 10.0 dev.1: the command center's intent rules (port of backend/intent_core.py; backend/tests/data/intent_cases.json
   pins Python, JS and Kotlin). classify(text, destinations) → { intent: 'open', target } | { intent: 'search', query, scope }
   | { intent: 'task', request } | { intent: 'project', name } | { intent: 'study_plan', topic, days } | null.
   Fixed rules only; nothing is sent anywhere. Questions are never commands. */

export const MAX_LEN = 200, PLAN_DAYS = 30;
const PUNCT = /[\s.!?,;:]+$/;
const POLITE = /^(?:(?:hey |hi |ok |okay )?abhi[, ]+)?(?:please |pls |kindly )?(?:can you |could you |would you |will you )?(?:please )?/;
const QUESTION = /^(?:how|what|why|when|which|who|is|are|does|do|did|should|can i|could i|where (?:is|are|can|do))\b/;
const OPEN = /^(?:open|show(?: me)?|go to|goto|take me to|launch|switch to|bring up)\s+(?:my |the |me )?(.+?)(?:\s+(?:page|screen|tab|section))?$/;
const OPEN_HI = /^(?:mera |meri |mere )?(.+?)\s+(?:kholo|khol do|dikhao|dikha do|par jao|pe jao)$/;
const SEARCH = /^(?:find|search(?: for)?|look for|look up)\s+(.+)$/;
const WHERE = /^where did i (?:note|save|write|put|keep)\s+(.+)$/;
const SCOPE = /^(?:(?:my |the )?(documents?|files?|pdfs?|notes?)\s+(?:about|on|for|with|mentioning)\s+)(.+)$/;
const TASK = /^(?:start|run|create|make|begin)\s+(?:an? )?(?:new )?(?:ai )?task(?:\s+(?:to|that|for)\s+|\s*:\s*)(.+)$/;
const PROJECT = /^(?:create|start|make|new|add)\s+(?:a |an )?(?:new )?project(?:\s+(?:called|named|for|:))?\s+(.+)$/;
const PLAN = /^(?:create|make|build|give me|prepare)\s+(?:me )?(?:a |an )?(?:new )?(?:learning|study)\s+plan\s+(?:for|on|about|to learn)\s+(.+)$/;
const SPAN = /^(.+?)\s+(?:for|over|in)\s+(?:the\s+)?(?:next\s+)?(a|one|two|three|four|six|\d{1,3})?\s*(day|days|week|weeks|month|months)$/;
const NUM = { a: 1, one: 1, two: 2, three: 3, four: 4, six: 6 };
const UNIT = { day: 1, days: 1, week: 7, weeks: 7, month: 30, months: 30 };

const ws = (s) => String(s ?? '').split(/\s+/).filter(Boolean).join(' ');
function norm(text) {
  const t = ws(String(text ?? '').toLowerCase().replace(/’/g, "'")).replace(PUNCT, '');
  return t.replace(POLITE, '').trim();
}
function target(words, destinations) {
  const w = words.trim().replace(/^(?:my|the|me)\s+/, '');
  let best = null, size = 0;
  for (const d of destinations || []) {
    const names = [String(d.id ?? '').replace(/_/g, ' '), String(d.label ?? '').toLowerCase(), ...(d.words || []).map((x) => String(x).toLowerCase())];
    for (const n of names) if (n && n === w && n.length > size) { best = d.id; size = n.length; }
  }
  return best;
}
const clean = (s) => ws(s.trim().replace(/^["']+|["']+$/g, ''));

/** The user's own capitals for a part of the message (see intent_core.raw_case). */
export function rawCase(raw, lowered) {
  const i = raw.toLowerCase().lastIndexOf(lowered);
  return i >= 0 ? raw.slice(i, i + lowered.length) : lowered;
}

export function classify(text, destinations) {
  const raw = String(text ?? '');
  if (!raw.trim() || raw.length > MAX_LEN || raw.trim().includes('\n')) return null;
  const t = norm(raw);
  if (!t || QUESTION.test(t)) return null;
  let m = OPEN.exec(t) || OPEN_HI.exec(t);
  if (m) { const id = target(m[1], destinations); if (id) return { intent: 'open', target: id }; }
  m = WHERE.exec(t);
  if (m) return { intent: 'search', query: clean(rawCase(raw, m[1])), scope: 'notes' };
  m = SEARCH.exec(t);
  if (m) {
    let q = m[1], scope = 'all';
    const s = SCOPE.exec(q);
    if (s) { q = s[2]; scope = s[1].startsWith('note') ? 'notes' : 'documents'; }
    q = clean(rawCase(raw, q));
    return q ? { intent: 'search', query: q, scope } : null;
  }
  m = TASK.exec(t);
  if (m && clean(m[1])) return { intent: 'task', request: clean(rawCase(raw, m[1])) };
  m = PROJECT.exec(t);
  if (m && clean(m[1])) return { intent: 'project', name: clean(rawCase(raw, m[1])) };
  m = PLAN.exec(t);
  if (m) {
    let topic = m[1], days = PLAN_DAYS;
    const s = SPAN.exec(topic);
    if (s) {
      const n = s[2];
      const count = n && /^\d+$/.test(n) ? Number(n) : (NUM[n || 'a'] ?? 1);
      topic = s[1]; days = Math.max(1, Math.min(365, count * UNIT[s[3]]));
    }
    topic = clean(rawCase(raw, topic));
    return topic ? { intent: 'study_plan', topic, days } : null;
  }
  return null;
}

const GUIDE = /^(?:how (?:do|can|should) i|how to|where (?:is|are|do i find|can i find)|where's|what is|what's|what does)\b/;
const plain = (s) => String(s).replace(/[^a-z0-9& ]+/g, ' ').split(/\s+/).filter(Boolean).join(' ');
/** The page a question about using the app is about (see intent_core.guide_target). */
export function guideTarget(text, destinations) {
  const raw = String(text ?? '');
  if (!raw.trim() || raw.length > MAX_LEN) return null;
  const t = norm(raw);
  if (!GUIDE.test(t)) return null;
  const padded = ` ${plain(t)} `;
  let best = null, size = 0;
  for (const d of destinations || []) {
    for (const x of [String(d.label ?? '').toLowerCase(), ...(d.words || []).map((w) => String(w).toLowerCase())]) {
      const n = plain(x);
      if (n.length >= 4 && padded.includes(` ${n} `) && n.length > size) { best = d.id; size = n.length; }
      else if (n.length >= 4 && n.endsWith('s') && padded.includes(` ${n.slice(0, -1)} `) && n.length - 1 > size) { best = d.id; size = n.length - 1; }
    }
  }
  return best;
}
