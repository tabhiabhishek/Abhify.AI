/* 10.0 dev.5 (approved D11): a backup file for the Web app. Everything this app keeps in this browser (its saved settings
   and data in browser storage, and the chats and memories of the in-browser AI), encrypted with your passphrase
   (PBKDF2-SHA-256, 310,000 rounds, then AES-256-GCM, with the browser's own Web Crypto). Downloaded AI models are not
   included: they are files you can download again. Nothing is sent anywhere; the file is saved where you choose.
   Restoring first downloads a backup of what is in this browser now, then puts the backup's settings back and adds its
   chats and memories (a chat or memory with the same id is replaced by the backup's copy).
   10.1 (owner, security and recovery):
   - new files use 600,000 rounds; files from 10.0 (310,000) still open; a round count outside 100,000–5,000,000 is refused
     before any work;
   - the file is opened again with the passphrase before it is downloaded ("verify before success");
   - the connection to a computer (its address and pairing token) is never in a backup, and a restore never sets it;
   - privacy choices (consents, online voice) and the privacy logs are never restored: they stay a fresh choice in each
     browser, so a restore can't turn online sending on or change the log (the same rule as on the phone);
   - only Abhify's own saved items are restored, and the restore shows what the file holds first ([inspect]). */
export const FORMAT = 'abhify-web-backup', ENCRYPTED = 'abhify-web-backup-encrypted', VERSION = 1, ROUNDS = 600000, MIN_PASS = 8;
export const LEGACY_ROUNDS = 310000, MIN_ROUNDS = 100000, MAX_ROUNDS = 5000000;
const STORES = ['messages', 'memories'], DB_NAME = 'abhify-device';
/** Never in a backup: how this browser reaches a computer, and who is signed in there. */
export const NEVER_EXPORTED = ['abhify_api', 'abhify_token', 'abhify_user'];
/** Never set by a restore: the above, privacy choices and logs, and this browser's own housekeeping. */
export const NEVER_RESTORED = [...NEVER_EXPORTED, 'abhify_consent', 'abhify_consent_v1', 'abhify_consent_audit_v1', 'abhify_privacy_activity_v1',
  'abhify_online_voice_ok', 'abhify_sr_consent', 'abhify_cloud_setup', 'abhify_sw_reloaded', 'abhify_migrated_v1', 'abhify_seen_version'];
/** Which saved items a restore may set (pure; tested). */
export const restorable = (k) => typeof k === 'string' && /^abhify[._]/.test(k) && !NEVER_RESTORED.includes(k);

const b64 = (u8) => { let s = ''; for (const x of u8) s += String.fromCharCode(x); return btoa(s); };
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

async function key(pass, salt, rounds = ROUNDS) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(pass), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: rounds }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}

/** The plain backup object (pure; tested): browser storage entries and the in-browser AI's chats and memories. */
export function collect(local, idb = {}, now = Date.now()) {
  const kept = Object.fromEntries(Object.entries(local).filter(([k]) => !NEVER_EXPORTED.includes(k)));
  return { format: FORMAT, version: VERSION, created: now, local: kept, idb: Object.fromEntries(STORES.map((s) => [s, Array.isArray(idb[s]) ? idb[s] : []])) };
}

export async function encrypt(obj, pass) {
  if (String(pass || '').length < MIN_PASS) throw new Error(`Choose a passphrase of at least ${MIN_PASS} characters.`);
  const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await key(pass, salt), new TextEncoder().encode(JSON.stringify(obj)));
  return JSON.stringify({ format: ENCRYPTED, version: VERSION, kdf: 'PBKDF2-SHA-256', rounds: ROUNDS, salt: b64(salt), iv: b64(iv), data: b64(new Uint8Array(data)) });
}

/** The backup inside [text], or an error that says what is wrong (wrong passphrase, not a backup, newer version). */
export async function decrypt(text, pass) {
  let env;
  try { env = JSON.parse(text); } catch { throw new Error("This isn't an Abhify backup file."); }
  if (env?.format !== ENCRYPTED || !env.salt || !env.iv || !env.data) throw new Error("This isn't an Abhify Web backup file.");
  if (env.version > VERSION) throw new Error('This backup was made by a newer version of Abhify. Update the app first.');
  const rounds = env.rounds ?? LEGACY_ROUNDS;
  if (!Number.isInteger(rounds) || rounds < MIN_ROUNDS || rounds > MAX_ROUNDS) throw new Error("This backup's key settings are outside the safe range, so it isn't opened.");
  let plain;
  try { plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: unb64(env.iv) }, await key(pass, unb64(env.salt), rounds), unb64(env.data)); }
  catch { throw new Error('The passphrase is wrong, or the file was changed.'); }
  const obj = JSON.parse(new TextDecoder().decode(plain));
  if (obj?.format !== FORMAT || typeof obj.local !== 'object') throw new Error("This isn't an Abhify Web backup file.");
  return obj;
}

/** Encrypts and then opens the result again with the same passphrase; only a file that opens to the same data is returned. */
export async function encryptChecked(obj, pass) {
  const text = await encrypt(obj, pass);
  const back = await decrypt(text, pass);
  if (JSON.stringify(back) !== JSON.stringify(obj)) throw new Error("The backup didn't pass its check, so it wasn't saved.");
  return text;
}

/** What a restore of [b] would do (pure; tested): saved items it sets, items it leaves alone, chats and memories. */
export function inspect(b) {
  const keys = Object.keys(b.local || {}), set = keys.filter((k) => restorable(k) && typeof b.local[k] === 'string');
  return { created: b.created, settings: set.length, skipped: keys.length - set.length, messages: (b.idb?.messages || []).length, memories: (b.idb?.memories || []).length };
}

/* ---------- browser side (not used by the tests) ---------- */
function openDb() {
  return new Promise((resolve) => {
    const req = indexedDB.open(DB_NAME);
    req.onsuccess = () => resolve(req.result); req.onerror = () => resolve(null);
    req.onupgradeneeded = () => { req.transaction.abort(); resolve(null); };      // no in-browser AI data yet: nothing to read
  });
}
async function readIdb() {
  const d = await openDb(); if (!d) return {};
  const out = {};
  for (const s of STORES) {
    if (!d.objectStoreNames.contains(s)) continue;
    out[s] = await new Promise((resolve) => { const r = d.transaction(s).objectStore(s).getAll(); r.onsuccess = () => resolve(r.result || []); r.onerror = () => resolve([]); });
  }
  d.close(); return out;
}
async function writeIdb(idb) {
  const d = await openDb(); if (!d) return 0;
  let n = 0;
  for (const s of STORES) {
    if (!d.objectStoreNames.contains(s) || !(idb[s] || []).length) continue;
    await new Promise((resolve) => { const t = d.transaction(s, 'readwrite'); const st = t.objectStore(s); for (const row of idb[s]) { st.put(row); n++; } t.oncomplete = resolve; t.onerror = resolve; });
  }
  d.close(); return n;
}
function localEntries() {
  const out = {};
  for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); out[k] = localStorage.getItem(k); }
  return out;
}
function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
  Object.assign(document.createElement('a'), { href: url, download: name }).click(); setTimeout(() => URL.revokeObjectURL(url), 3000);
}
const stamp = () => new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-');

export async function exportBackup(pass, label = 'web-backup') {
  const text = await encryptChecked(collect(localEntries(), await readIdb()), pass);
  download(`abhify-${label}-${stamp()}.json`, text);
  return text.length;
}

/** Opens a backup file and says what a restore would do; nothing changes yet. */
export async function previewBackup(file, pass) {
  const b = await decrypt(await file.text(), pass);
  return { backup: b, info: inspect(b) };
}

export async function importBackup(file, pass, opened = null) {
  const b = opened || await decrypt(await file.text(), pass);
  await exportBackup(pass, 'before-restore');                      // what is in this browser now, saved first
  let settings = 0;
  for (const [k, v] of Object.entries(b.local)) if (restorable(k) && typeof v === 'string') { localStorage.setItem(k, v); settings++; }
  const rows = await writeIdb(b.idb || {});
  return { settings, rows, created: b.created };
}

/** After a restore you chose, the page reloads once so the app reads the restored data (the only reload outside app updates). */
export function reloadSoon(ms = 1500) { setTimeout(() => location.reload(), ms); }
