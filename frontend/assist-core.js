/* 10.3 P5-P7: what a request means, how sure the app is, what it will do, and what a follow-up refers to (port of
   backend/assist_core.py; backend/tests/data/assist_cases.json pins Python, JS and Kotlin). Typed and spoken text use the
   same rules. Fixed rules only, nothing is sent anywhere. The assistant never deletes anything (it finds the item and
   opens it); actions that change data are shown for confirmation first. */
import { classify, rawCase } from './intent-core.js';

export const CLARIFY_BELOW = 0.6, MAX_LEN = 200;

const SMALL = /^(?:hi|hello|hey|namaste|good (?:morning|afternoon|evening|night)|thanks|thank you(?: so much)?|ok|okay|cool|great|nice|bye|see you)$/;
const PERSONAL = /\b(?:my|mine|our|i (?:saved|wrote|noted|stored|uploaded|added|kept)|notes?|documents?|docs|files?|pdfs?|chats?|conversations?|memories|memory|transcripts?|projects?|meri|mera|mere)\b/;
const WEB = /\b(?:latest|today'?s?|news|currently|current|right now|live|prices?|weather|scores?|stocks?|on the (?:web|internet)|online|google|internet|this week'?s?|yesterday'?s?)\b/;
const KNOW = /^(?:what|who|how|why|when|which|the meaning of|meaning of|definition of|define)\b|\b(?:capital|population|meaning|definition|history|inventor|author|formula) of\b/;
const WEB_CMD = /^(?:search|look up|look for|find)\s+(?:on\s+)?(?:the\s+)?(?:web|internet|online|google)\s+(?:for\s+)?(.+)$|^google\s+(.+)$|^(?:search|look up)\s+(.+?)\s+(?:on|in)\s+(?:the\s+)?(?:web|internet|google)$/;
const KINDS = { note: 'note', notes: 'note', task: 'task', tasks: 'task', 'to-do': 'task', todo: 'task', 'to do': 'task', reminder: 'task',
  reminders: 'task', memory: 'memory', memories: 'memory', chat: 'chat', chats: 'chat', conversation: 'chat', conversations: 'chat',
  document: 'document', documents: 'document', file: 'document', files: 'document', project: 'project', projects: 'project',
  goal: 'goal', goals: 'goal', habit: 'habit', habits: 'habit', event: 'event', events: 'event' };
const KIND_RE = '(?:to-do|todo|to do|reminders?|notes?|tasks?|memories|memory|chats?|conversations?|documents?|files?|projects?|goals?|habits?|events?)';
const DELETE = /^(?:delete|remove|erase|clear|wipe|trash|get rid of)\s+(.*)$/;
const DELETE_HI = /^(.*?)\s*(?:delete kar do|delete karo|hata do|hatao|mita do|mitao)$/;
const KIND_IN = new RegExp(`^(?:(?:my|the|this|that|all|all my|all the|a)\\s+)*(.*?)\\b(${KIND_RE})\\b\\s*(?:(?:about|called|named|on|for|titled|with)\\s+)?(.*)$`);
const NOTE = /^(?:(?:create|make|add|write|take|save)\s+(?:a\s+)?(?:new\s+|quick\s+)?note|note down|jot down)(?:\s*(?::|that|saying|to say|about)\s*|\s+)?(.*)$/;
const NOTE_HI = /^(.+?)\s+(?:note karo|note kar lo|likh lo|likho)$/;
const TODO = /^(?:add|create|make|set|put)\s+(?:a\s+|an\s+)?(?:new\s+)?(reminder|task|to-do|todo|to do)(?:\s+(?:to|for|that|about|:))?\s*(.*)$/;
const REMIND = /^remind me (?:to |about |that )?(.+)$/;
const TODO_HI = /^(.+?)\s+(?:ka|ki|ke)\s+(?:reminder|task)\s+(?:laga do|lagao|set karo|bana do|banao)$|^(.+?)\s+yaad dila(?:na| dena| do)$/;
const WHEN_SRC = String.raw`\s*\b(today|tonight|tomorrow(?: morning| evening| night)?|kal|aaj|this (?:morning|afternoon|evening)|next week|on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|(?:at|by) \d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b`;
const WHEN = new RegExp(WHEN_SRC), WHEN_ALL = new RegExp(WHEN_SRC, 'g');
const MEDIA = /^(?:play|pause|resume|stop|skip|next|previous|shuffle)\b.*\b(?:music|songs?|tracks?|playlist|album|spotify|youtube music)\b|^(?:pause|resume)$|^(?:next|previous|skip)(?: (?:song|track))?$|^(?:volume|turn the volume|turn volume)\b|\b(?:gaana|gaane|music) (?:bajao|chalao|band karo|roko)$/;
const APP = /^(?:open|launch|start|run)\s+(?:the\s+)?(.+?)(\s+app)?$|^(.+?)\s+(?:app\s+)?(?:kholo|khol do|chalao)$/;
const SYSTEM = /^(?:shut ?down|restart|reboot|turn (?:on|off)|switch (?:on|off)|enable|disable)\b.*\b(?:computer|pc|laptop|phone|wi-?fi|bluetooth|airplane mode|flight mode|hotspot|location|gps|brightness)\b|^(?:shut ?down|restart|reboot)$|^(?:lock|sleep)\s+(?:the\s+)?(?:computer|pc|screen|phone)$/;
const UNSUPPORTED = /^(?:call|phone|dial|ring|text|sms|whatsapp|email|e-mail|send (?:a |an )?(?:message|email|text|sms|whatsapp))\b|^(?:book|order|buy|pay|purchase|transfer)\b/;
const QUESTION = /^(?:how|what|why|when|which|who|whom|whose|is|are|was|were|does|do|did|should|can|could|would|will|where|kya|kaise|kyun|kyon|kab|kahan|kaun)\b/;

const squash = (s) => String(s ?? '').split(/\s+/).filter(Boolean).join(' ');
const cut = (s, n) => Array.from(s).slice(0, n).join('');
const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** The request without "Abhi," / "Hey Abhify!" / the user's own assistant name in front. */
export function stripWake(text, names = []) {
  const t = squash(text);
  const alts = [...new Set(['abhi', 'abhify', ...(names || [])].filter((n) => n && n.trim()).map((n) => n.trim().toLowerCase()))]
    .sort((a, b) => b.length - a.length);
  const rx = new RegExp(`^(?:(?:hey|hi|hello|ok|okay)[\\s,!.]+)?(?:${alts.map(escRe).join('|')})(?:[\\s,!.:;?-]+)(?=\\S)`, 'i');
  return t.replace(rx, '').trim();
}
const low = (t) => t.toLowerCase().replace(/’/g, "'").replace(/[\s.!?,;:]+$/, '').trim();
const polite = (t) => t.replace(/^(?:please |pls |kindly )?(?:can you |could you |would you |will you )?(?:please )?/, '').trim();
const quote = (s, n = 80) => cut(squash(s).replace(/^[ "']+|[ "']+$/g, ''), n);
const result = (category, confidence, text, extra = {}) => ({ category, confidence, text, clarify: null, preview: null, ...extra });
const preview = (understood, action, resource, confirm) => ({ understood, action, resource, confirm });

function searchKind(raw, l, q, scope) {
  if (scope !== 'all' || l.startsWith('where did i')) {
    return result('personal_search', 0.95, raw, { query: q, scope,
      preview: preview(`Search your ${scope === 'notes' ? 'notes' : scope === 'documents' ? 'documents' : 'things'} for "${q}"`, 'Searching on this device', scope, false) });
  }
  const ql = q.toLowerCase();
  if (PERSONAL.test(ql)) return result('personal_search', 0.9, raw, { query: q, scope: 'all', preview: preview(`Search your own things for "${q}"`, 'Searching on this device', 'all', false) });
  if (WEB.test(ql)) return result('web_search', 0.85, raw, { query: q, preview: preview(`Look up "${q}" on the web`, 'Web search (asks first if web search is off)', null, false) });
  if (KNOW.test(ql)) return result('knowledge', 0.75, raw, { query: q });
  return result('personal_search', 0.5, raw, { query: q, scope: 'all',
    clarify: { question: `Should I search your own notes and documents for "${q}", or answer it?`,
      options: [{ id: 'personal_search', label: 'Search my notes & files' }, { id: 'knowledge', label: 'Answer it' }, { id: 'web_search', label: 'Search the web' }] } });
}

function del(raw, rest) {
  const m = KIND_IN.exec(rest.trim());
  if (!m) {
    return result('personal_data', 0.4, raw, { op: 'delete', kind: null, target: '',
      clarify: { question: 'What should I find for you to delete? I can find a note, task, memory, chat, document or project and open it; you delete it yourself.', options: [] } });
  }
  const before = m[1].trim(), kindWord = m[2], after = m[3].trim();
  const kind = KINDS[kindWord];
  const target = quote([before, after].filter(Boolean).join(' '));
  const every = /^(?:all|every|everything)\b/.test(rest.trim()) || (kindWord.endsWith('s') && !target);
  const what = target ? `the ${kind} matching "${target}"` : (every ? `all your ${kindWord}` : `the ${kind}`);
  return result('personal_data', target ? 0.9 : 0.7, raw, { op: 'delete', kind, target, every,
    preview: preview(`Delete ${what}`, "I'll find it and open it so you can delete it yourself. I don't delete anything.", kind, true) });
}

/** See assist_core.understand. ctx: { names, apps: [{ id, label, words }], media }. */
export function understand(text, destinations, ctx = {}) {
  ctx = ctx || {};
  const raw0 = String(text ?? '');
  if (!raw0.trim()) return result('conversation', 1.0, '');
  const raw = stripWake(raw0, ctx.names);
  const l = polite(low(raw));
  if (!l) return result('conversation', 1.0, raw);
  if (raw.length > MAX_LEN || raw.trim().includes('\n')) return result('conversation', 0.9, raw);
  if (SMALL.test(l)) return result('conversation', 0.95, raw);
  let m = DELETE.exec(l);
  if (m) return del(raw, m[1]);
  m = DELETE_HI.exec(l);
  if (m && m[1]) return del(raw, m[1]);
  if (UNSUPPORTED.test(l)) return result('unsupported', 0.8, raw, { reason: "I can't call, message, book or pay for things from Abhify.AI." });
  if (SYSTEM.test(l)) return result('system', 0.85, raw, { supported: false, reason: "I can't change your device's system settings. You can do that in its own settings." });
  if (MEDIA.test(l)) {
    if (ctx.media) return result('media', 0.85, raw, { preview: preview(`Music: "${quote(raw)}"`, 'Using your music app', 'music', false) });
    return result('unsupported', 0.8, raw, { reason: 'Music control is only available in the phone app.' });
  }
  m = WEB_CMD.exec(l);
  if (m) {
    const q = quote(rawCase(raw, m.slice(1).find(Boolean)));
    return result('web_search', 0.95, raw, { query: q, preview: preview(`Look up "${q}" on the web`, 'Web search (asks first if web search is off)', null, false) });
  }
  const hit = classify(raw, destinations);
  if (hit) {
    if (hit.intent === 'open') {
      const d = (destinations || []).find((x) => x.id === hit.target);
      const label = d ? (d.label || d.id) : hit.target;
      return result('open_page', 0.95, raw, { target: hit.target, intent: hit, preview: preview(`Open ${label}`, `Opening ${label}`, hit.target, false) });
    }
    if (hit.intent === 'search') {
      const r = searchKind(raw, l, hit.query, hit.scope);
      r.intent = r.category === 'personal_search' ? hit : null;
      return r;
    }
    const names = { task: ['ai_task', 'Start an AI task', hit.request], project: ['project', 'Create a project', hit.name], study_plan: ['study_plan', 'Make a study plan', hit.topic] };
    const [cat, what, arg] = names[hit.intent];
    return result(cat, 0.9, raw, { intent: hit, preview: preview(`${what}: "${arg}"`, 'Shown for you to check and start', null, true) });
  }
  m = APP.exec(l);
  if (m) {
    const name = (m[1] || m[3] || '').trim().replace(/^(?:my|the)\s+/, '');
    for (const a of ctx.apps || []) {
      const names = [String(a.label ?? '').toLowerCase(), String(a.id ?? '').toLowerCase(), ...(a.words || []).map((w) => String(w).toLowerCase())];
      if (name && names.includes(name)) {
        return result('open_app', 0.9, raw, { app: a.id, preview: preview(`Open ${a.label || a.id}`, `Opening ${a.label || a.id}`, a.id, false) });
      }
    }
    if (m[2] || m[3]) return result('unsupported', 0.75, raw, { reason: `I can't open "${quote(name, 40)}" from Abhify.AI on this device.` });
  }
  m = NOTE.exec(l) || NOTE_HI.exec(l);
  if (m) {
    const body = quote(rawCase(raw, (m[1] || '').trim()), 160);
    if (!body) return result('create_note', 0.5, raw, { body: '', clarify: { question: 'What should the note say?', options: [] } });
    return result('create_note', 0.9, raw, { body, preview: preview(`A note: "${body}"`, 'Shown for you to confirm before it is saved', 'note', true) });
  }
  const t = TODO.exec(l);
  const hi = t ? null : TODO_HI.exec(l);
  const rem = (t || hi) ? null : REMIND.exec(l);
  if (t || hi || rem) {
    const body = (t ? t[2] : hi ? (hi[1] || hi[2]) : rem[1]) || '';
    const w = WHEN.exec(body);
    const when = w ? w[1] : null;
    const title = quote(rawCase(raw, w ? body.replace(WHEN_ALL, '').trim().replace(/^[ ,]+|[ ,]+$/g, '') : body.trim()), 120);
    if (!title) return result('create_task', 0.5, raw, { title: '', when, clarify: { question: 'What should the reminder be about?', options: [] } });
    const label = `"${title}"` + (when ? ` · ${when}` : '');
    return result('create_task', 0.9, raw, { title, when, preview: preview(`A reminder: ${label}`, 'Shown for you to confirm before it is saved', 'task', true) });
  }
  if (QUESTION.test(l) || raw.trimEnd().endsWith('?')) {
    if (PERSONAL.test(l)) return result('conversation', 0.8, raw, { personal: true });
    return result('knowledge', WEB.test(l) ? 0.7 : 0.8, raw, { fresh: WEB.test(l) });
  }
  return result('conversation', 0.6, raw);
}

export const needsClarify = (r) => Boolean(r?.clarify) || (!['conversation', 'knowledge'].includes(r?.category) && (r?.confidence ?? 1) < CLARIFY_BELOW);

// ---------------------------------------------------------------- P7 follow-ups
const ORD = { first: 0, '1st': 0, pehla: 0, pehle: 0, second: 1, '2nd': 1, doosra: 1, dusra: 1, doosre: 1, third: 2, '3rd': 2,
  teesra: 2, tisra: 2, fourth: 3, '4th': 3, fifth: 4, '5th': 4, last: -1, aakhri: -1, akhri: -1 };
const ORD_RE = /\b(?:the\s+)?(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last)\s+(?:one|option|model|item|choice)\b|\b(pehla|pehle|doosra|dusra|doosre|teesra|tisra|aakhri|akhri)\s+wal[aei]\b|\b(?:number|option|no\.?)\s*(\d{1,2})\b/;
const WHICH = /^(?:which one|which of (?:them|these|those)|which|kaunsa|kaun sa|kaun si|kaunsi)\b(.*)$/;
const WHICH_ONE = /^(?:which one|which of (?:them|these|those)|kaunsa wala|kaun sa wala|kaunsi wali)\b/;
const PRON = /\b(?:it|its|that|this|those|these|they|them|the same|ye|yeh|woh|wo|iska|uska|isko|usko)\b/;
const ITEM = /^\s*(?:[-*•]|\d{1,2}[.)])\s+(.+?)\s*$/;
const stripChars = (s, chars) => { let a = 0, b = s.length; while (a < b && chars.includes(s[a])) a++; while (b > a && chars.includes(s[b - 1])) b--; return s.slice(a, b); };

/** The items an answer listed (bullets or numbers; else two or more bold names). */
export function referents(answer, limit = 10) {
  let out = [];
  for (const line of String(answer ?? '').split(/\r\n|\r|\n/)) {
    const m = ITEM.exec(line);
    if (m) {
      let item = m[1].replace(/\*\*(.+?)\*\*/g, '$1');
      item = stripChars(item.split(/\s+[—–-]\s+|:\s/)[0], ' *_`');
      if (item && !out.includes(item)) out.push(cut(item, 60));
    }
  }
  if (!out.length) {
    const bold = [];
    for (const b0 of String(answer ?? '').matchAll(/\*\*(.+?)\*\*/g)) {
      const b = stripChars(b0[1], ' :');
      if (b && !bold.includes(b)) bold.push(cut(b, 60));
    }
    out = bold.length >= 2 ? bold : [];
  }
  return out.slice(0, limit);
}
const join = (items) => (items.length === 1 ? items[0] : `${items.slice(0, -1).join(', ')} or ${items[items.length - 1]}`);

/** { follow_up, items, pick, rewritten, ambiguous } — see assist_core.resolve_followup. */
export function resolveFollowup(q, prevQuestion, prevAnswer) {
  const t = squash(q);
  const l = low(t);
  const items = referents(prevAnswer || '');
  const r = { follow_up: false, items, pick: null, rewritten: null, ambiguous: false };
  if (!l) return r;
  const o = ORD_RE.exec(l);
  const w = WHICH.exec(l);
  const short = l.split(/\s+/).filter(Boolean).length <= 6;
  if (!(o || (w && (items.length || prevQuestion)) || WHICH_ONE.test(l) || (short && PRON.test(l)))) return r;
  if (!prevQuestion && !items.length) {
    if (o || WHICH_ONE.test(l)) { r.follow_up = true; r.ambiguous = true; }
    return r;
  }
  r.follow_up = true;
  if (o) {
    const word = (o[1] || o[2] || '').toLowerCase();
    const idx = o[3] ? Number(o[3]) - 1 : ORD[word];
    if (!items.length || !(-items.length <= idx && idx < items.length)) { r.ambiguous = true; return r; }
    const pick = items[idx < 0 ? items.length + idx : idx];
    r.pick = pick;
    r.rewritten = (t.slice(0, o.index) + pick + t.slice(o.index + o[0].length)).trim();
    return r;
  }
  if (w && items.length) {
    const rest = w[1].trim();
    r.rewritten = `Which ${rest ? rest + ': ' : 'one: '}${join(items)}?`.replaceAll('?:', ':').replaceAll(' :', ':');
    return r;
  }
  const topic = quote(prevQuestion || '', 120);
  r.rewritten = topic ? `${t} (about: "${topic}")` : null;
  r.ambiguous = !topic;
  return r;
}
