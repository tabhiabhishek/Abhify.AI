/* 10.4.0-dev.3 (owner-approved): the Personal Recovery Kit of the Web app. Design: docs/ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md.
   Four files the user keeps together (a folder on a USB drive, or the browser's download folder):
     AbhifyAI_Encrypted_Backup.abk     the existing encrypted Web backup (web-backup.js, PBKDF2-SHA-256 600,000 + AES-256-GCM)
     AbhifyAI_Backup_Manifest.json     plain: what the kit is and the files' SHA-256; no personal content, no counts
     AbhifyAI_Recovery_Guide.txt       instructions only; never a key, passphrase, token or personal content
     AbhifyAI_Integrity_Report.txt     written after the kit was read back and fully decrypted
   - No second encryption system (D1): the .abk is web-backup.js encryptChecked() output, with the kit's manifest inside.
   - The Recovery Key is vault.js newRecoveryKey() (crypto.getRandomValues, 160 random bits), always used in its canonical
     form (R2). A passphrase kit needs 12 characters (R8) and has no Key ID (R3).
   - Nothing here makes a network request. The key is never stored, logged or written into a file; only its Key ID is
     remembered in this browser, and never for a passphrase. */
import * as wb from './web-backup.js';
import { newRecoveryKey, normalizeRecoveryKey, displayRecoveryKey, sha256, hex, ALPHABET } from './vault.js';

export const KIT_FORMAT = 'abhify-recovery-kit', KIT_VERSION = 1, PLATFORM = 'web', CONTAINER = 'abhify-web-backup-encrypted-v1';
export const ABK = 'AbhifyAI_Encrypted_Backup.abk', MANIFEST = 'AbhifyAI_Backup_Manifest.json';
export const GUIDE = 'AbhifyAI_Recovery_Guide.txt', REPORT = 'AbhifyAI_Integrity_Report.txt';
export const FOLDER_PREFIX = 'AbhifyAI_Personal_Recovery_', MIN_KIT_PASSPHRASE = 12, KEY_ID_DOMAIN = 'abhify-recovery-key-id|';
export const REMEMBER = 'abhify_recovery_kit_v1';     // {keyId, last}: identifiers only, never the key
export const CATEGORIES_INCLUDED = ['Settings and saved items of this app in this browser', 'Study, projects, goals and other data saved in this browser',
  'Chats and memories of the in-browser AI'];
export const CATEGORIES_EXCLUDED = [
  { name: 'The connection to a computer', why: 'connect again (its address and pairing token are never in a kit)' },
  { name: 'Privacy choices and the privacy log', why: 'a fresh choice in each browser' },
  { name: 'AI models', why: 'large downloads; download them again' },
];
export const MANIFEST_FIELDS = ['kit_format', 'kit_version', 'backup_id', 'created', 'app', 'app_version', 'platform', 'data_schema',
  'container', 'cipher', 'kdf', 'kdf_rounds', 'secret', 'key_id', 'categories_included', 'categories_excluded'];

export class KitError extends Error { constructor(m, code) { super(m); this.code = code; } }

const enc = new TextEncoder();
export const utf8Len = (s) => enc.encode(s).length;
export async function sha256Hex(text) { return hex(await sha256(enc.encode(text))); }

/** R3: the first 8 hex characters of SHA-256("abhify-recovery-key-id|" + canonical key), upper case. */
export async function keyId(canonical) { return (await sha256Hex(KEY_ID_DOMAIN + canonical)).slice(0, 8).toUpperCase(); }

/** A new Recovery Key (vault.js's default secure source; never a test source), for the screen that shows it once. */
export async function newKey() {
  const c = await newRecoveryKey();
  return { key: displayRecoveryKey(c), keyId: await keyId(c) };
}

/** {kdf, keyId}: the text that goes into PBKDF2 (a Recovery Key always canonical) and the Key ID (null for a passphrase). */
export async function secretFrom(kind, value) {
  if (kind === 'recovery-key') {
    let c;
    try { c = await normalizeRecoveryKey(value || ''); } catch (e) { throw new KitError(e.message, 'key-typo'); }
    return { kdf: c, keyId: await keyId(c) };
  }
  if (kind === 'passphrase') {
    const p = String(value || '');
    if (p.length < MIN_KIT_PASSPHRASE) throw new KitError(`Choose a passphrase of at least ${MIN_KIT_PASSPHRASE} characters. A Recovery Key is the stronger choice.`, 'key-short');
    return { kdf: p, keyId: null };
  }
  throw new KitError('Choose a Recovery Key or your own passphrase.', 'format');
}

const looksLikeKey = (v) => { const s = String(v || '').toUpperCase().replace(/[\s\-_]/g, ''); return s.length === 36 && [...s].every((c) => (ALPHABET + 'OIL').includes(c)); };

const pick = (m) => Object.fromEntries(MANIFEST_FIELDS.filter((k) => m && k in m).map((k) => [k, m[k]]));
const same = (a, b) => JSON.stringify(pick(a)) === JSON.stringify(pick(b));
const stampName = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}_${String(d.getHours()).padStart(2, '0')}${String(d.getMinutes()).padStart(2, '0')}`;
const isoLocal = (d) => { const off = -d.getTimezoneOffset(), s = off >= 0 ? '+' : '-', a = Math.abs(off);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}T${d.toTimeString().slice(0, 8)}${s}${String(Math.floor(a / 60)).padStart(2, '0')}:${String(a % 60).padStart(2, '0')}`; };
const randomHex = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((x) => x.toString(16).padStart(2, '0')).join('');

/** Builds and checks a whole kit in memory (tested in Node): {folder, files: {name: text}, manifest}. The .abk is opened
 *  again with the same secret and compared before anything is returned (web-backup.js encryptChecked). */
export async function buildKit({ local, idb, kind, secret, appVersion, now = new Date() }) {
  const s = await secretFrom(kind, secret);
  const inner = { kit_format: KIT_FORMAT, kit_version: KIT_VERSION, backup_id: 'rk-' + randomHex(8), created: isoLocal(now), app: 'Abhify.AI',
    app_version: appVersion, platform: PLATFORM, data_schema: wb.VERSION, container: CONTAINER, cipher: 'AES-256-GCM', kdf: 'PBKDF2-HMAC-SHA256',
    kdf_rounds: wb.ROUNDS, secret: s.keyId ? 'recovery-key' : 'passphrase', ...(s.keyId ? { key_id: s.keyId } : {}),
    categories_included: CATEGORIES_INCLUDED, categories_excluded: CATEGORIES_EXCLUDED };
  const obj = { ...wb.collect(local, idb, now.getTime()), kit_manifest: inner };
  const abk = await wb.encryptChecked(obj, s.kdf);
  const guide = guideText(inner);
  const manifest = { ...inner, files: [{ name: ABK, bytes: utf8Len(abk), sha256: await sha256Hex(abk) }, { name: GUIDE, bytes: utf8Len(guide), sha256: await sha256Hex(guide) }] };
  const manifestText = JSON.stringify(manifest, null, 2);
  const checked = await openKit({ [ABK]: abk, [MANIFEST]: manifestText, [GUIDE]: guide }, s.kdf, { raw: true });
  const report = reportText(manifest, checked, 'Created and verified in this browser');
  return { folder: `${FOLDER_PREFIX}${PLATFORM}_${stampName(now)}`, manifest, keyId: s.keyId,
    files: { [ABK]: abk, [MANIFEST]: manifestText, [GUIDE]: guide, [REPORT]: report } };
}

/** Without the key: the files are there and match the manifest's SHA-256 (tested). */
export async function checkFiles(files) {
  let m = null;
  if (files[MANIFEST] !== undefined) {
    try { m = JSON.parse(files[MANIFEST]); } catch { throw new KitError("The kit's manifest is damaged.", 'changed'); }
    if (!m || m.kit_format !== KIT_FORMAT) throw new KitError("This isn't an Abhify.AI Personal Recovery Kit.", 'format');
  }
  if (files[ABK] === undefined) throw new KitError(`The encrypted backup (${ABK}) is missing. Choose it together with the other kit files.`, 'missing');
  const out = [];
  let ok = true;
  for (const f of (m?.files || [])) {
    if (![ABK, GUIDE].includes(f?.name)) { ok = false; out.push({ name: String(f?.name), status: 'unexpected' }); continue; }
    const t = files[f.name];
    if (t === undefined) { out.push({ name: f.name, status: 'missing' }); continue; }
    const good = utf8Len(t) === f.bytes && await sha256Hex(t) === f.sha256;
    ok = ok && good; out.push({ name: f.name, status: good ? 'ok' : 'changed' });
  }
  return { manifest: m, ok, files: out };
}

function compat(m) {
  if (!m) return;
  if (m.platform !== PLATFORM) {
    const where = { windows: 'Abhify.AI for Windows', android: 'Abhify.AI on Android' }[m.platform] || String(m.platform);
    throw new KitError(`This kit was made for ${where}. Restore it there.`, 'platform');
  }
  if (!Number.isInteger(m.kit_version) || m.kit_version > KIT_VERSION || (Number.isInteger(m.data_schema) && m.data_schema > wb.VERSION)) {
    throw new KitError('This kit was made by a newer version of Abhify.AI. Update the app first.', 'newer');
  }
}

/** Validates without the key, unlocks, compares the sealed manifest with the plain one (tested). [secret] is what the
 *  user typed (or, with raw, the exact PBKDF2 input). Returns {backup, inner, manifest, notes}. */
export async function openKit(files, secret, { kind = null, raw = false } = {}) {
  const chk = await checkFiles(files);
  const m = chk.manifest;
  if (!chk.ok) throw new KitError(`A file in the kit was changed or damaged (${chk.files.filter((f) => f.status !== 'ok').map((f) => f.name).join(', ')}). Nothing was restored.`, 'changed');
  compat(m);
  let kdf = secret, kid = null;
  if (!raw) {
    const k = m?.secret || kind || (looksLikeKey(secret) ? 'recovery-key' : 'passphrase');
    if (k === 'recovery-key') ({ kdf, keyId: kid } = await secretFrom('recovery-key', secret));
    else kdf = String(secret || '');
    if (kid && m?.key_id && kid !== m.key_id) throw new KitError(`This Recovery Key (Key ID ${kid}) belongs to a different kit. This kit needs the key with Key ID ${m.key_id}.`, 'key-other');
  }
  let backup;
  try { backup = await wb.decrypt(files[ABK], kdf); } catch (e) {
    if (/passphrase is wrong/.test(e.message)) throw new KitError('The Recovery Key or passphrase is wrong, or the backup was changed.', 'key-wrong');
    if (/newer version/.test(e.message)) throw new KitError(e.message, 'newer');
    throw new KitError(m ? 'The encrypted backup in this kit was changed or damaged. Nothing was restored.' : e.message, m ? 'changed' : 'format');
  }
  const inner = backup.kit_manifest || null;
  if (inner && inner.platform !== PLATFORM) throw new KitError('This kit was made for another platform.', 'platform');
  if (m && !inner) throw new KitError("The kit's manifest doesn't belong to this backup. Nothing was restored.", 'changed');
  if (m && inner && !same(m, inner)) throw new KitError("The kit's manifest was changed: it doesn't match the copy sealed inside the backup. Nothing was restored.", 'changed');
  const notes = [];
  if (!m) notes.push("The kit's manifest is missing; the backup itself was checked by its encryption.");
  if (files[GUIDE] === undefined) notes.push('The Recovery Guide is missing (it holds instructions only).');
  delete backup.kit_manifest;
  return { backup, inner, manifest: m, notes, kdf, manifestMatch: !!(m && inner) };
}

export function guideText(m) {
  const word = m.key_id ? 'Recovery Key' : 'passphrase';
  const keyLine = m.key_id ? `Key ID of the Recovery Key that opens it: ${m.key_id} (printed next to your key)` : 'It opens with the passphrase you chose (there is no Key ID for a passphrase).';
  const lines = [
    'ABHIFY.AI PERSONAL RECOVERY KIT - RECOVERY GUIDE', '==================================================', '',
    'This file holds instructions only. It contains no key, no passphrase, no password,', 'no API key, no token and none of your personal content. It is safe to read.', '',
    '1. WHAT THIS FOLDER IS', '----------------------',
    'These files are a complete, encrypted backup of Abhify.AI in one web browser.', 'To restore it you need three things:',
    '  1. these four files, kept together in one folder;', `  2. your ${word}, which you keep somewhere else (paper, a password manager);`, `  3. the Abhify.AI Web app, version ${m.app_version} or newer, in any browser.`, '',
    '2. BACKUP DETAILS', '-----------------',
    `App version:            ${m.app_version}`, 'Platform:               Web (browser)', `Kit format version:     ${m.kit_version}  (data version ${m.data_schema})`,
    `Created:                ${m.created}`, `Backup ID:              ${m.backup_id}`, keyLine, '', 'Included:', ...m.categories_included.map((c) => `  - ${c}`), '',
    'Not included (and why):', ...m.categories_excluded.map((c) => `  - ${c.name}: ${c.why}`), '',
    '3. HOW IT IS PROTECTED', '----------------------',
    `${ABK} is encrypted with AES-256-GCM. The key that locks it is made from your ${word}`,
    `(PBKDF2-HMAC-SHA256, ${m.kdf_rounds} rounds) and is never stored anywhere: not in these files, not in`,
    'the app, not online. Any change to the file is detected. Without your ' + word + ' nobody can open it -', 'including you.', '',
    '4. HOW TO RESTORE', '-----------------',
    `  1. Open the Abhify.AI Web app (version ${m.app_version} or newer).`, '  2. Open Settings > Privacy & Security > Personal Recovery Kit > Restore.',
    `  3. Choose the kit files (at least ${ABK}; choose all four if you can).`, `  4. Type your ${word}. The app checks it and shows what the kit holds. Nothing changes yet.`,
    '  5. Choose, per category, whether to keep what this browser has (the default) or use the', "     kit's version, and confirm. A backup of this browser is downloaded first.",
    'These files are never changed by a restore.', '',
    '5. AFTER THE RESTORE', '--------------------',
    '  - Connect to your computer again, if you used Abhify.AI through it.', '  - Make your privacy choices again (they are never restored).',
    '  - Download the in-browser AI model again if it is missing.', '  - On another device: pair your phone again with that device; a Web kit holds no pairing.', '',
    '6. COMPATIBILITY', '----------------',
    '  - The Web app only. A Windows or Android kit restores only there.', `  - Abhify.AI ${m.app_version} or newer. An older version can't open a newer kit.`, '',
    '7. WARNINGS', '-----------',
    `  - If you lose your ${word}, this backup can never be opened. There is no reset,`, '    no back door and no online recovery.',
    `  - Keep your ${word} and these files apart. Anyone who has both can read your data.`, `  - Never send your ${word} to anyone, including anyone who says they are "support".`, '',
    '8. TROUBLESHOOTING', '------------------',
    '  - "The key is wrong": check each group of the key. The app catches most typos itself.', '    "Belongs to a different kit" means the Key ID doesn\'t match: find the key printed with', '    the Key ID shown above.',
    '  - "Changed or damaged": a file is not the one the app wrote. Use another copy of the kit.', `  - To check a file by hand, compare its SHA-256 with ${MANIFEST}:`,
    `      Windows PowerShell:  Get-FileHash "${ABK}" -Algorithm SHA256`, `      Windows Command:     certutil -hashfile "${ABK}" SHA256`, `      macOS / Linux:       shasum -a 256 "${ABK}"`,
    `  - ${REPORT} records the checks made on this kit.`, ''];
  return lines.join('\r\n');
}

export function reportText(m, checked, what) {
  return ['ABHIFY.AI PERSONAL RECOVERY KIT - INTEGRITY REPORT', '===================================================',
    `${what} on ${isoLocal(new Date())} by Abhify.AI ${m.app_version} (Web).`, `Backup ID: ${m.backup_id}`, '', 'Files:',
    ...m.files.map((f) => `  ${f.name}: ${f.bytes} bytes, SHA-256 ${f.sha256}`), '',
    'Checks made after the kit was written and opened again:', '  The encrypted backup opened and its authentication tag matched: yes',
    '  The decrypted content matched what was encrypted: yes', `  The manifest matches the copy sealed inside the backup: ${checked.manifestMatch ? 'yes' : 'not available'}`, '',
    'This report holds no key, passphrase or personal content.', ''].join('\r\n');
}

/* ---------- browser side ---------- */
export function remembered() { try { return JSON.parse(localStorage.getItem(REMEMBER) || '{}') || {}; } catch { return {}; } }
export function remember(r) { localStorage.setItem(REMEMBER, JSON.stringify(r)); }

/** Writes the four files: into a new folder through the browser's folder picker where it has one (read back and checked
 *  before success), otherwise as four downloads. Returns {where, folder}. */
export async function saveKit(kit) {
  const names = [ABK, MANIFEST, GUIDE, REPORT];
  if (typeof window !== 'undefined' && window.showDirectoryPicker) {
    let dir;
    try { dir = await window.showDirectoryPicker({ mode: 'readwrite', id: 'abhify-recovery-kit' }); } catch (e) { if (e?.name === 'AbortError') throw new KitError('No folder was chosen. Nothing was saved.', 'cancelled'); dir = null; }
    if (dir) {
      let name = kit.folder, n = 2;
      for (;;) { try { await dir.getDirectoryHandle(name); name = `${kit.folder}_${n++}`; } catch { break; } }   // never reuse a folder
      const part = `${name}.part`;
      const p = await dir.getDirectoryHandle(part, { create: true });
      try {
        for (const f of names) { const w = await (await p.getFileHandle(f, { create: true })).createWritable(); await w.write(kit.files[f]); await w.close(); }
        const back = {};
        for (const f of names) back[f] = await (await (await p.getFileHandle(f)).getFile()).text();
        for (const f of names) if (back[f] !== kit.files[f]) throw new KitError("The kit didn't read back correctly from that folder.", 'changed');
        if (p.move) await p.move(name);
        else {                                                      // no rename in this browser: copy, check, then remove the .part
          const fin = await dir.getDirectoryHandle(name, { create: true });
          for (const f of names) { const w = await (await fin.getFileHandle(f, { create: true })).createWritable(); await w.write(kit.files[f]); await w.close(); }
          for (const f of names) if (await (await (await fin.getFileHandle(f)).getFile()).text() !== kit.files[f]) throw new KitError("The kit didn't read back correctly from that folder.", 'changed');
          await dir.removeEntry(part, { recursive: true });
        }
        return { where: 'folder', folder: name };
      } catch (e) { try { await dir.removeEntry(part, { recursive: true }); } catch { /* nothing left to remove */ } throw e; }
    }
  }
  for (const [i, f] of names.entries()) {
    setTimeout(() => { const url = URL.createObjectURL(new Blob([kit.files[f]], { type: 'application/octet-stream' }));
      Object.assign(document.createElement('a'), { href: url, download: f }).click(); setTimeout(() => URL.revokeObjectURL(url), 5000); }, i * 700);
  }
  return { where: 'downloads', folder: kit.folder };
}

/** The user's chosen files (a FileList or array), by kit name; a single other .abk/.json file counts as the backup. */
export async function readChosen(list) {
  const files = {};
  const arr = [...list];
  for (const f of arr) if ([ABK, MANIFEST, GUIDE, REPORT].includes(f.name)) files[f.name] = await f.text();
  if (files[ABK] === undefined && arr.length === 1) files[ABK] = await arr[0].text();
  return files;
}

export async function createKit(kind, secret, appVersion, { replaceKey = false } = {}) {
  const r = remembered();
  const s = await secretFrom(kind, secret);
  if (s.keyId && r.keyId && s.keyId !== r.keyId && !replaceKey) {
    throw new KitError(`This Recovery Key (Key ID ${s.keyId}) isn't the one of your last kit (Key ID ${r.keyId}). Choose "Create a new Recovery Key" to use a new one; older kits still need their own key.`, 'key-change');
  }
  const cur = await wb.currentData();
  const kit = await buildKit({ local: cur.local, idb: cur.idb, kind, secret, appVersion });
  const saved = await saveKit(kit);
  const bytes = Object.values(kit.files).reduce((n, t) => n + utf8Len(t), 0);
  remember({ ...(s.keyId ? { keyId: s.keyId } : (r.keyId ? { keyId: r.keyId } : {})),
    last: { created: kit.manifest.created, folder: saved.folder, where: saved.where, bytes, backup_id: kit.manifest.backup_id, secret: kit.manifest.secret, verified_at: new Date().toISOString() } });
  return { ...saved, bytes, keyId: s.keyId, backupId: kit.manifest.backup_id };
}

/** Restore: plan with "keep this browser's version" by default; the backup of this browser made first uses the same
 *  secret, as a kit-style file that the Restore screen opens with the same key. */
export async function restoreKit(opened, useBackup = {}) {
  const name = `AbhifyAI_Safety_Backup_before_restore_${stampName(new Date())}.abk`;
  const r = await wb.importBackup(null, opened.kdf, opened.backup, useBackup, { pass: opened.kdf, name });
  const kid = opened.inner?.key_id;                     // from the sealed manifest: this kit's Key ID survives its own restore
  if (kid) remember({ ...remembered(), keyId: String(kid) });
  return r;
}
