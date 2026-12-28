/* 9.0 AI Privacy Firewall, the Web / Windows-page rule. The same rule as backend/privacy_firewall.py (reference) and Android
   privacy/PrivacyFirewall.kt; checked against backend/tests/data/firewall_cases.json. Deterministic and local: no model, no
   network. Personal data must never reach an online AI provider or search service through Abhify.AI.

   It also holds the Web app's network gateway: every request the page makes goes through guardedFetch, which allows only
   approved destinations (this site, the user's own Abhify computer if connected, and the model files) and blocks the rest.
   The Web app has no online AI providers: a browser can't keep an API key secret (see notes in the Privacy settings). */

export const PUBLIC = 'PUBLIC', UNCERTAIN = 'UNCERTAIN', PRIVATE = 'PRIVATE';
const RANK = { PUBLIC: 0, UNCERTAIN: 1, PRIVATE: 2 };

const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}/;
const SECRET = /(?:\bsk-[A-Za-z0-9_-]{8,}|\bsk-or-[A-Za-z0-9_-]{8,}|\bgsk_[A-Za-z0-9]{8,}|\bAIza[0-9A-Za-z_-]{10,}|\bghp_[A-Za-z0-9]{10,}|\bxox[abpr]-[A-Za-z0-9-]{8,}|\bAKIA[0-9A-Z]{16}\b|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|\bBearer\s+[A-Za-z0-9._-]{8,})/;
const SECRET_FIELD = /\b(?:password|passwd|passcode|pwd|pin|otp|secret|api[\s_-]?key|access[\s_-]?token|token)\s*(?:is|=|:)\s*\S+/i;
const PAN = /\b[A-Z]{5}[0-9]{4}[A-Z]\b/;
const ACCOUNT = /\b(?:account|a\/c|acct|iban|ifsc|upi)\s*(?:no\.?|number|id)?\s*[:#]?\s*[A-Z0-9@.-]{6,}/i;
const ADDRESS = new RegExp(
  '(?:\\b(?:flat|house|plot|apartment|apt|h\\.?\\s?no|room|building|bldg)\\s*(?:no\\.?|number|#)?\\s*[A-Za-z]?-?\\d+'
  + '|\\b\\d{1,5}[A-Za-z]?,?\\s+(?:[A-Za-z]+\\s+){0,3}(?:street|st\\.|road|rd\\.?|lane|ln\\.|nagar|colony|sector|avenue|ave\\.|marg|layout|society|chowk|cross)\\b'
  + '|\\b(?:pin\\s*code|pincode|zip\\s*code|postal\\s*code)\\s*[:#]?\\s*\\d{5,6}\\b)', 'i');
const PATH = /(?:\b[A-Za-z]:\\(?:Users|Documents and Settings)\\|\/home\/[A-Za-z0-9_.-]+|\/Users\/[A-Za-z0-9_.-]+)/;
const SENSITIVE = /\b(?:diagnos\w*|disease|illness|medicin\w*|medication|prescription|symptoms?|pregnan\w*|therapy|therapist|depress\w*|anxiety|hiv|cancer|diabet\w*|blood\s+pressure|surgery|salary|bank|loan|debt|credit\s+score|income|tax\s+return|investments?|insurance|lawsuit|divorce)\b/i;
const FIRST_PERSON = /\b(?:i|i'm|i am|i've|my|me|mine|we|our)\b/i;
const PERSONAL_REF = /\b(?:my|our)\s+(?:wife|husband|son|daughter|kids?|children|mother|father|mom|mum|dad|parents?|brother|sister|friend|boss|manager|family|home|house|flat|office|address|name|account|project|document|file|notes?|tasks?|meeting|plan|schedule|order|results?|marks|job|company|team|client|customer|email|number|phone|health|doctor|bill)\b/i;
const PRIOR_CONTEXT = /\b(?:what i told you|i told you|did i (?:tell|say|mention|share)|as i (?:said|told you|mentioned)|remember (?:when|that|what)|you (?:remember|know) (?:my|me|what)|that file|the (?:document|file|pdf|notes?) i|from my (?:notes|documents?|files?|memories|knowledge)|in my (?:notes|documents?|knowledge)|my previous|earlier (?:chat|conversation)|remind me)\b/i;
const PHONE_CAND = /(?<![\w.])\+?\d[\d\s().-]{8,18}\d(?![\w.])/g;
const CARD_CAND = /(?<!\d)(?:\d[ -]?){13,19}(?!\d)/g;

const digits = (s) => s.replace(/\D/g, '');
function luhn(num) {
  let total = 0, alt = false;
  for (let i = num.length - 1; i >= 0; i--) { let d = +num[i]; if (alt) { d *= 2; if (d > 9) d -= 9; } total += d; alt = !alt; }
  return total % 10 === 0;
}
function phoneOrId(text) {
  const out = [];
  for (const m of text.matchAll(PHONE_CAND)) {
    const raw = m[0], d = digits(raw);
    if (d.length === 12 && /^\d{4}\s?\d{4}\s?\d{4}$/.test(raw.trim())) out.push('ID_NUMBER');
    else if (d.length >= 10 && d.length <= 15 && (raw.trim().startsWith('+') || /[\s().-]/.test(raw) || (d.length === 10 && '6789'.includes(d[0])))) out.push('PHONE');
  }
  for (const m of text.matchAll(CARD_CAND)) { const d = digits(m[0]); if (d.length >= 13 && d.length <= 19 && luhn(d)) out.push('CARD_NUMBER'); }
  return out;
}
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** PUBLIC / UNCERTAIN / PRIVATE with reason codes (pure). [terms]: words that identify the user on this device. */
export function classifyText(text, terms = []) {
  const t = String(text ?? ''), priv = [], unc = [];
  if (EMAIL.test(t)) priv.push('EMAIL');
  if (SECRET.test(t) || SECRET_FIELD.test(t)) priv.push('SECRET');
  priv.push(...phoneOrId(t));
  if (PAN.test(t)) priv.push('ID_NUMBER');
  if (ACCOUNT.test(t)) priv.push('ACCOUNT_NUMBER');
  if (ADDRESS.test(t)) priv.push('ADDRESS');
  if (PATH.test(t)) priv.push('LOCAL_PATH');
  const low = t.toLowerCase();
  for (const term0 of terms) {
    const term = String(term0 ?? '').trim();
    if (term.length >= 3 && new RegExp('(?<![\\w])' + esc(term.toLowerCase()) + '(?![\\w])').test(low)) { priv.push('PERSONAL_IDENTIFIER'); break; }
  }
  if (SENSITIVE.test(t) && FIRST_PERSON.test(t)) priv.push('SENSITIVE_PERSONAL');
  if (PERSONAL_REF.test(t)) unc.push('PERSONAL_REFERENCE');
  if (PRIOR_CONTEXT.test(t)) unc.push('PRIVATE_CONTEXT_REFERENCE');
  if (priv.length) return { classification: PRIVATE, reasons: [...new Set(priv)].sort() };
  if (unc.length) return { classification: UNCERTAIN, reasons: [...new Set(unc)].sort() };
  return { classification: PUBLIC, reasons: [] };
}

export const OUTBOUND_SOURCES = new Set(['user_message', 'system_generic', 'public_live', 'approved_setting']);
export const PRIVATE_SOURCES = new Set(['history', 'memory', 'document', 'attachment', 'knowledge', 'project', 'profile', 'system_personal', 'tool', 'note', 'task', 'transcript', 'image', 'audio']);   // 10.0: media text is private
const worse = (a, b) => (RANK[b] > RANK[a] ? b : a);

/** The decision for a whole payload: items [{source, text, approved}] (pure, fail closed). */
export function decide(items, terms = []) {
  try {
    if (!items || !items.length) return { allowed: false, classification: UNCERTAIN, reasons: ['EMPTY_PAYLOAD'] };
    let w = PUBLIC; const reasons = [];
    for (const it of items) {
      const st = it.source;
      if (PRIVATE_SOURCES.has(st)) { w = PRIVATE; reasons.push(`PRIVATE_SOURCE:${st}`); continue; }
      if (!OUTBOUND_SOURCES.has(st)) { w = worse(w, UNCERTAIN); reasons.push(`UNKNOWN_SOURCE:${st}`); continue; }
      if (st === 'approved_setting' && !it.approved) { w = worse(w, UNCERTAIN); reasons.push('SETTING_NOT_APPROVED'); continue; }
      let v;
      if (st === 'public_live') { const r = classifyText(it.text, terms).reasons.filter((x) => ['SECRET', 'PERSONAL_IDENTIFIER', 'LOCAL_PATH'].includes(x)); v = { classification: r.length ? PRIVATE : PUBLIC, reasons: r }; }
      else if (st === 'approved_setting') v = { classification: PUBLIC, reasons: [] };
      else v = classifyText(it.text, terms);
      w = worse(w, v.classification); reasons.push(...v.reasons.map((r) => `${r}@${st}`));
    }
    const allowed = w === PUBLIC;
    return { allowed, classification: w, reasons: [...new Set(reasons)].sort().length ? [...new Set(reasons)].sort() : (allowed ? ['PUBLIC'] : []) };
  } catch { return { allowed: false, classification: UNCERTAIN, reasons: ['INSPECTION_FAILED'] }; }
}

/* ------------------------------------------------------------------ the Web gateway */
// Approved destinations for requests the page makes. Everything else is blocked (fail closed) and recorded locally.
export const WEB_ALLOWED_HOSTS = ['huggingface.co', 'cdn-lfs.huggingface.co', 'cdn-lfs-us-1.huggingface.co', 'cas-bridge.xethub.hf.co', 'xethub.hf.co', 'raw.githubusercontent.com'];
const LOG_KEY = 'abhify_privacy_activity_v1';

export function destinationAllowed(url, { origin, ownServer } = {}) {
  let u; try { u = new URL(url, origin); } catch { return false; }
  if (u.origin === origin) return true;                                      // this site
  if (ownServer && u.origin === new URL(ownServer, origin).origin) return true;   // the user's own Abhify computer
  if (u.protocol !== 'https:') return false;
  const h = u.hostname.toLowerCase();
  return WEB_ALLOWED_HOSTS.some((a) => h === a || h.endsWith('.' + a));       // model files (GET only, no user text)
}

export function record(entry, storage = globalThis.localStorage) {
  // time, platform, destination, decision, classification, reason codes, consent; never text, keys or identifiers
  try {
    const rows = JSON.parse(storage.getItem(LOG_KEY) || '[]');
    rows.push({ ts: Math.floor(Date.now() / 1000), platform: 'web', destination: entry.destination || '?', decision: entry.decision,
      classification: entry.classification || null, reasons: (entry.reasons || []).slice(0, 8), consent: Boolean(entry.consent) });
    storage.setItem(LOG_KEY, JSON.stringify(rows.slice(-200)));
  } catch { /* storage blocked: the decision stands */ }
}
export function activity(storage = globalThis.localStorage) { try { return JSON.parse(storage.getItem(LOG_KEY) || '[]').reverse(); } catch { return []; } }

/** Wraps fetch so no request can go to an unapproved destination, and no request to an external host may carry a body
 *  (the Web app sends no user text anywhere outside this device). Installed once at start-up. */
export function installGateway(win = globalThis, opts = {}) {
  if (win.__abhifyGateway) return;
  const orig = win.fetch.bind(win);
  win.fetch = (input, init = {}) => {
    const url = typeof input === 'string' ? input : input?.url;
    const origin = win.location?.origin;
    const own = typeof opts.ownServer === 'function' ? opts.ownServer() : opts.ownServer;
    let host = '?'; try { host = new URL(url, origin).hostname; } catch { /* invalid */ }
    const external = (() => { try { const u = new URL(url, origin); return u.origin !== origin && !(own && u.origin === new URL(own, origin).origin); } catch { return true; } })();
    const hasBody = init && init.body != null || (typeof input !== 'string' && input?.method && input.method !== 'GET');
    if (!destinationAllowed(url, { origin, ownServer: own }) || (external && hasBody)) {
      record({ destination: host, decision: 'BLOCKED', classification: external && hasBody ? PRIVATE : UNCERTAIN, reasons: [external && hasBody ? 'EXTERNAL_BODY' : 'DESTINATION_NOT_ALLOWED'] });
      return Promise.reject(Object.assign(new Error('Blocked by the AI Privacy Firewall: this destination is not on the approved list.'), { name: 'PrivacyBlocked' }));
    }
    return orig(input, init);
  };
  // the other request APIs: only to approved destinations as well
  if (win.XMLHttpRequest) {
    const open = win.XMLHttpRequest.prototype.open;
    win.XMLHttpRequest.prototype.open = function (method, url, ...rest) {
      if (!destinationAllowed(url, { origin: win.location?.origin, ownServer: typeof opts.ownServer === 'function' ? opts.ownServer() : opts.ownServer })) {
        let host = '?'; try { host = new URL(url, win.location?.origin).hostname; } catch { /* invalid */ }   // the host only: never a path or query
        record({ destination: host, decision: 'BLOCKED', classification: UNCERTAIN, reasons: ['DESTINATION_NOT_ALLOWED'] });
        throw Object.assign(new Error('Blocked by the AI Privacy Firewall.'), { name: 'PrivacyBlocked' });
      }
      return open.call(this, method, url, ...rest);
    };
  }
  if (win.navigator?.sendBeacon) {
    const beacon = win.navigator.sendBeacon.bind(win.navigator);
    win.navigator.sendBeacon = (url, data) => (destinationAllowed(url, { origin: win.location?.origin, ownServer: typeof opts.ownServer === 'function' ? opts.ownServer() : opts.ownServer }) ? beacon(url, data) : false);
  }
  win.__abhifyGateway = true;
}
