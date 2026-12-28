/* 10.0 dev.5 (approved D11): a backup file for the Web app. Everything this app keeps in this browser (its saved settings
   and data in browser storage, and the chats and memories of the in-browser AI), encrypted with your passphrase
   (PBKDF2-SHA-256, 310,000 rounds, then AES-256-GCM, with the browser's own Web Crypto). Downloaded AI models are not
   included: they are files you can download again. Nothing is sent anywhere; the file is saved where you choose.
   Restoring first downloads a backup of what is in this browser now, then puts the backup's settings back and adds its
   chats and memories (a chat or memory with the same id is replaced by the backup's copy). */
export const FORMAT = 'abhify-web-backup', ENCRYPTED = 'abhify-web-backup-encrypted', VERSION = 1, ROUNDS = 310000, MIN_PASS = 8;
const STORES = ['messages', 'memories'], DB_NAME = 'abhify-device';

const b64 = (u8) => { let s = ''; for (const x of u8) s += String.fromCharCode(x); return btoa(s); };
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

async function key(pass, salt) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(pass), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: ROUNDS }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}

/** The plain backup object (pure; tested): browser storage entries and the in-browser AI's chats and memories. */
export function collect(local, idb = {}, now = Date.now()) {
  return { format: FORMAT, version: VERSION, created: now, local: { ...local }, idb: Object.fromEntries(STORES.map((s) => [s, Array.isArray(idb[s]) ? idb[s] : []])) };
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
  let plain;
  try { plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: unb64(env.iv) }, await key(pass, unb64(env.salt)), unb64(env.data)); }
  catch { throw new Error('The passphrase is wrong, or the file was changed.'); }
  const obj = JSON.parse(new TextDecoder().decode(plain));
  if (obj?.format !== FORMAT || typeof obj.local !== 'object') throw new Error("This isn't an Abhify Web backup file.");
  return obj;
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
  const text = await encrypt(collect(localEntries(), await readIdb()), pass);
  download(`abhify-${label}-${stamp()}.json`, text);
  return text.length;
}

export async function importBackup(file, pass) {
  const b = await decrypt(await file.text(), pass);
  await exportBackup(pass, 'before-restore');                      // what is in this browser now, saved first
  for (const [k, v] of Object.entries(b.local)) if (typeof v === 'string') localStorage.setItem(k, v);
  const rows = await writeIdb(b.idb || {});
  return { settings: Object.keys(b.local).length, rows, created: b.created };
}

/** After a restore you chose, the page reloads once so the app reads the restored data (the only reload outside app updates). */
export function reloadSoon(ms = 1500) { setTimeout(() => location.reload(), ms); }
