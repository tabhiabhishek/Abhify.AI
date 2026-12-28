/* 7.3 M1 unified consent: the same rules as backend/consent.py (Windows) and brain/ConsentPolicy.kt (Android);
   backend/tests/data/consent_cases.json is shared by all three.
   Used by the standalone Web app (grants in this browser's localStorage, key abhify_consent_v1). The Windows app keeps its
   grants on the computer (GET/PUT /privacy/consent); this module is only its rule reference there.
   Deny by default: undecided (null), missing, unknown, not offered or unreadable = denied. Web never sends anything online. */

export const VERSION = 1;
export const STORE_KEY = 'abhify_consent_v1';
export const AUDIT_KEY = 'abhify_consent_audit_v1';

export const CELLS = {
  'assistant.memories.local': ['windows', 'android', 'web'],
  'assistant.preferences.local': ['windows', 'android', 'web'],
  'assistant.documents.local': ['windows', 'android'],
  'assistant.records.local': ['windows', 'android'],
  'study.memories.local': ['windows', 'android', 'web'],
  'study.projects.local': ['windows', 'android'],
  'tasks.documents.local': ['windows', 'android'],
  'assistant.memories.online': ['android'],
  'assistant.preferences.online': ['android'],
  'assistant.documents.online': ['android'],
  'assistant.chat_history.online': ['android'],
  'providers.access.online': ['windows', 'android'],
  'voice.recognition.online': ['android'],
  'backup.cloud.online': ['android'],
  'search.semantic.local': ['windows', 'android', 'web'],
  'actions.propose.local': ['windows', 'android', 'web'],   // 7.8: Abhi may propose actions
  'actions.suggest.local': ['windows', 'android', 'web'],   // 8.0: the local AI may suggest one action
  'media.ocr.local': ['windows'],                           // 9.9: Windows OCR (text in images, scanned PDF pages)
  'media.transcripts.local': ['windows', 'android', 'web'],  // 9.9 (D7): keep transcripts you save (text and times only)
  'search.transcripts.local': ['windows', 'android', 'web'],  // 9.9 dev.4 (D11)
  'live.info.online': ['android'],   // 10.0 dev.4 (D10)
  'search.image_text.local': ['windows'],  // 9.9 dev.4 (D11)
  'search.video_scenes.local': ['windows'],  // 9.9 dev.4 (D11)
};

export const LABELS = {
  'search.transcripts.local': { module: 'Search', title: 'Search my transcripts', detail: "Lets the search box find lines in the transcripts kept in this browser, with their times. Needs \"Search my chats, memories and Study\" too. Off: transcripts aren't searched." },
  'media.transcripts.local': { module: 'Audio and video', title: 'Keep transcripts you save', detail: 'Transcripts you add from a subtitle or text file (text and times only) stay in Transcripts in this browser, with sections, search and export. Off: a transcript is shown once and not kept; saved ones stay until you delete them.' },
  'assistant.memories.local': { module: 'Assistant', title: 'Your saved memories', detail: 'Relevant memories are added to the Assistant\'s prompt in this browser.' },
  'assistant.preferences.local': { module: 'Assistant', title: 'Your name', detail: 'The Assistant may address you by the name in Settings.' },
  'study.memories.local': { module: 'Study', title: 'Memories you tick for a course', detail: 'Only the goals and notes you tick in a course\'s Personal context are used, for that course only.' },
  'search.semantic.local': { module: 'Search', title: 'Search my chats, memories and Study', detail: 'Lets the search box look through your chats, memories and Study in this browser (by matching words: the browser has no embedding model). Nothing leaves this browser.' },
  'actions.propose.local': { module: 'Abhi actions', title: 'Abhi may propose actions', detail: 'When your own words ask for it (for example "add goal ..." or "start focus 25 min"), Abhi shows a preview of one action for you to confirm. Each action type also has its own switch in Abhi actions; all start off. Every action can be undone. Off: nothing is ever proposed.' },
  'actions.suggest.local': { module: 'Abhi actions', title: 'Abhi\'s AI may suggest actions', detail: 'Only for messages that start like a request (for example "remind me to call the dentist tomorrow") and only when no fixed phrase matched: Abhi\'s AI model on this device suggests one action from your switched-on action types, shown as a preview for you to confirm. The model never runs anything, never saves memories, and nothing is sent online. Needs "Abhi may propose actions" too. Off: only fixed phrases are used.' },
};

export const NEVER_ONLINE = ['Everything: this Web app runs the AI in your browser and sends nothing to any server'];

/* 7.3.2: information rows (no switch) */
export const INFO_ROWS = [
  { module: 'Backups', title: 'Backups', detail: 'Use Export to save a file yourself. Nothing is backed up to an online service.' },
  { module: 'Voice', title: 'Speech recognition', detail: 'Uses your browser\'s own recognition after a one-time notice; the browser\'s maker may process the audio online.' },
];

export function sensitive(cell) { return cell.endsWith('.online') || cell === 'assistant.memories.local' || cell === 'assistant.documents.local'; }

export function offered(platform) { return Object.keys(CELLS).filter((c) => CELLS[c].includes(platform)); }

export function memoryGated(cell) { const [module, source] = cell.split('.'); return source === 'memories' || module === 'study'; }

export function migrate(platform, existing, legacy = {}) {
  const out = {};
  for (const cell of offered(platform)) {
    if (cell === 'assistant.memories.local') out[cell] = existing ? true : null;
    else if (cell === 'assistant.memories.online') out[cell] = Boolean(legacy.online_ai_memories);
    else if (cell === 'assistant.documents.online') out[cell] = Boolean(legacy.knowledge_online);
    else if (cell === 'assistant.chat_history.online') out[cell] = 'online_history' in legacy ? Boolean(legacy.online_history) : Boolean(existing);
    else if (cell === 'assistant.preferences.online') out[cell] = Boolean(existing);
    else if (cell === 'providers.access.online') out[cell] = platform === 'android' ? Boolean(legacy.online_ai_allowed) : (existing ? true : null);
    else if (cell === 'voice.recognition.online' || cell === 'search.semantic.local' || cell === 'actions.propose.local' || cell === 'actions.suggest.local' || cell === 'media.ocr.local' || cell === 'media.transcripts.local' || cell === 'search.transcripts.local' || cell === 'search.image_text.local' || cell === 'search.video_scenes.local') out[cell] = null;
    else if (cell === 'live.info.online') out[cell] = existing ? (legacy.rt_enabled ?? true) : null;   // 10.0 dev.4 (D10)
    else if (cell === 'backup.cloud.online') out[cell] = existing ? Boolean(legacy.drive_connected) : false;
    else out[cell] = true;
  }
  return out;
}

/** A store from an earlier 7.3 build gains the cells it lacks; existing choices are untouched. */
export function extend(platform, grants, existing, legacy = {}) {
  const base = migrate(platform, existing, legacy), out = { ...grants };
  for (const [c, v] of Object.entries(base)) if (!(c in out)) out[c] = v;
  return out;
}

export function allowsIn(grants, cell, memoryOn, platform) {
  if (grants === null || grants === undefined || !(CELLS[cell] || []).includes(platform)) return false;
  if (memoryGated(cell) && !memoryOn) return false;
  return grants[cell] === true;
}

export function setIn(grants, cell, value, now, platform) {
  if (!(CELLS[cell] || []).includes(platform)) throw new Error('That permission isn\'t available on this device.');
  return [{ ...grants, [cell]: Boolean(value) }, { t: Math.trunc(now), action: value ? 'grant' : 'revoke', cell }];
}

export function parse(text) {
  let d;
  try { d = JSON.parse(text); } catch { return null; }
  if (!d || typeof d !== 'object' || Array.isArray(d) || d.version !== VERSION) return null;
  const g = d.grants;
  if (!g || typeof g !== 'object' || Array.isArray(g)) return null;
  for (const v of Object.values(g)) if (!(v === null || typeof v === 'boolean')) return null;
  return { ...g };
}

// --------------------------------------------------------------------------- this browser (standalone Web app)
const PLATFORM = 'web';
function ls() { try { return globalThis.localStorage || null; } catch { return null; } }

function write(grants) {
  const s = ls(); if (!s) return;
  s.setItem(STORE_KEY, JSON.stringify({ version: VERSION, grants, updated_at: Date.now() }));
}
function audit(event) {
  const s = ls(); if (!s) return;
  try {
    const list = JSON.parse(s.getItem(AUDIT_KEY) || '[]');
    list.push(event);
    s.setItem(AUDIT_KEY, JSON.stringify(list.slice(-200)));
  } catch { /* the audit log never blocks a change */ }
}

/** First start of 7.3 in this browser: existing data keeps the 7.2.1 behaviour; a new install is asked about memories. */
export function ensureInitialized(existing) {
  const s = ls(); if (!s) return 'unavailable';
  if (s.getItem(STORE_KEY) !== null) {
    const g = load();
    if (!g) return 'unavailable';
    const more = extend(PLATFORM, g, true);
    const added = Object.keys(more).filter((c) => !(c in g));
    if (added.length) { write(more); audit({ t: Date.now(), action: 'extend', cell: added.sort().join(',') }); return 'extended'; }
    return 'kept';
  }
  write(migrate(PLATFORM, Boolean(existing)));
  audit({ t: Date.now(), action: 'migrate', cell: existing ? 'existing' : 'new' });
  return 'created';
}

/** Current grants, or null when unreadable. Missing = 7.2.1 behaviour (nothing changes). */
export function load() {
  const s = ls(); if (!s) return null;
  const raw = s.getItem(STORE_KEY);
  if (raw === null) { const g = migrate(PLATFORM, true); try { write(g); } catch { /* storage full or blocked */ } return g; }
  return parse(raw);
}

export function allows(cell, memoryOn = true) { return allowsIn(load(), cell, memoryOn, PLATFORM); }

export function setGrant(cell, value) {
  const g = load();
  if (!g) throw new Error('Your privacy settings in this browser couldn\'t be read. Use Reset to start again from safe defaults.');
  const [next, event] = setIn(g, cell, value, Date.now(), PLATFORM);
  write(next); audit(event);
  return view();
}

export function reset() { write(migrate(PLATFORM, false)); audit({ t: Date.now(), action: 'reset', cell: '*' }); return view(); }

/** Per cell: who set the current value and when (same rules as consent.py). */
export function provenance(events, platform = PLATFORM) {
  let out = {};
  for (const e of events) {
    if (e.action === 'grant' || e.action === 'revoke') out[e.cell] = { set_by: 'you', changed_at: e.t };
    else if (e.action === 'migrate') { const by = e.cell === 'new' ? 'new install default' : 'kept from the previous version'; out = Object.fromEntries(offered(platform).map((c) => [c, { set_by: by, changed_at: e.t }])); }
    else if (e.action === 'reset') out = Object.fromEntries(offered(platform).map((c) => [c, { set_by: 'reset to safe defaults', changed_at: e.t }]));
    else if (e.action === 'extend') for (const c of String(e.cell || '').split(',')) if (c) out[c] = { set_by: 'added in this version', changed_at: e.t };
  }
  return out;
}

export function view(memoryOn = true) {
  const g = load();
  const events = auditLog();
  const prov = provenance(events);
  const cells = offered(PLATFORM).map((id) => ({ id, ...LABELS[id], value: g ? (g[id] ?? null) : null,
    effective: allowsIn(g, id, memoryOn, PLATFORM), needs_memory_switch: memoryGated(id), sensitive: sensitive(id),
    ...(prov[id] || { set_by: 'kept from the previous version', changed_at: null }) }));
  const since = Date.now() - 30 * 86400000;
  const recent = events.filter((e) => (e.action === 'grant' || e.action === 'revoke') && (e.t || 0) >= since).slice(-10).reverse();
  return { platform: PLATFORM, status: g ? 'ok' : 'unavailable', memory_on: memoryOn, cells,
    undecided: g ? cells.filter((c) => c.value === null).map((c) => c.id) : [], never_online: NEVER_ONLINE, info: INFO_ROWS, recent_changes: recent };
}

export function auditLog() { try { return JSON.parse(ls()?.getItem(AUDIT_KEY) || '[]'); } catch { return []; } }
