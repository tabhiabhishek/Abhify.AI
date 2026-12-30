/* =====================================================================
   recovery-kit-ui.js (10.4.0-dev.3, owner-approved): Settings > Privacy & Security > Personal Recovery Kit.
   Windows: talks to this computer's backend (/recovery-kit/*, this computer only), which writes the kit folder to the
   drive or folder you choose. Web: recovery-kit.js in this browser (a folder you choose, or four downloads).
   The Recovery Key is shown once, typed back (two groups), never stored, never logged, and cleared from this screen when
   it closes. Nothing here goes online. Uses app.js globals: $, api, esc, toast, PLATFORM, stateHtml, openSheet, closeSheet.
   ===================================================================== */
const WEB = PLATFORM === 'web';
const st = { flow: null, step: null, path: null, browse: null, kind: 'recovery-key', key: null, keyId: null, ask: [], status: null,
  replace: false, info: null, preview: null, opened: null, plan: null, files: null, busy: false, err: '', result: null, verify: null };
let engine = null;
const eng = async () => (engine ??= await import('./recovery-kit.js'));
const wbm = async () => import('./web-backup.js');
const appVersion = () => (typeof CACHE_HINT === 'string' ? CACHE_HINT.replace(/^v/, '') : '');

function reset() {
  Object.assign(st, { flow: null, step: null, path: null, browse: null, kind: 'recovery-key', key: null, keyId: null, ask: [], replace: false,
    info: null, preview: null, opened: null, plan: null, files: null, busy: false, err: '', result: null, verify: null });
}
const body = () => $('#rkBody');
const fmtBytes = (n) => (n == null ? '' : n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`);
const when = (s) => { try { return new Date(s).toLocaleString(); } catch { return String(s || ''); } };
const errBox = () => (st.err ? `<p class="small rk-err" role="alert">⚠ ${esc(st.err)}</p>` : '');
const groups = (k) => String(k || '').split('-');

/* ---------- the card in Settings ---------- */
export async function refreshCard() {
  const box = $('#rkLast'); if (!box) return;
  try {
    if (WEB) { const m = await eng(); const r = m.remembered(); st.status = { key_id: r.keyId, last: r.last }; }
    else st.status = await api('/recovery-kit/status', { timeout: 10000 });
  } catch { st.status = null; }
  const l = st.status?.last;
  box.innerHTML = l
    ? `Last kit: <b>${esc(when(l.created))}</b>${l.folder ? ` · ${esc(l.folder)}` : ''}${l.bytes ? ` · ${fmtBytes(l.bytes)}` : ''}${st.status.key_id && l.secret === 'recovery-key' ? ` · Key ID <span class="mono">${esc(st.status.key_id)}</span>` : ''}<br>${l.verified_at ? `✓ Verified ${esc(when(l.verified_at))}` : 'Not verified yet'}`
    : 'No Personal Recovery Kit made on this ' + (WEB ? 'browser' : 'PC') + ' yet.';
}

export function bind() {
  const card = $('#rkCard'); if (!card || card.dataset.bound) return; card.dataset.bound = '1';
  if (WEB) $('#rkWhere').textContent = 'a folder you choose (or your downloads)';
  card.addEventListener('click', (e) => {
    const b = e.target.closest('[data-rk-open]'); if (!b) return;
    open(b.dataset.rkOpen);
  });
  $('#rkClose')?.addEventListener('click', close);
  $('#rkSheet')?.addEventListener('click', (e) => { if (e.target.id === 'rkSheet') close(); });
  body().addEventListener('click', onClick);
  body().addEventListener('submit', (e) => { e.preventDefault(); onSubmit(e.target); });
  body().addEventListener('change', onChange);
  refreshCard();
}

function close() {
  if (st.preview?.token && !WEB) api('/recovery-kit/cancel', { method: 'POST', body: { token: st.preview.token } }).catch(() => {});   // R6
  reset(); body().innerHTML = ''; closeSheet('rkSheet'); refreshCard();
}

export async function open(flow) {
  reset(); st.flow = flow;
  const titles = { create: 'Create Personal Backup', restore: 'Restore Personal Backup', info: 'View Backup Information', verify: 'Verify Backup Integrity', guide: 'Export Recovery Guide' };
  $('#rkTitle').textContent = titles[flow] || 'Personal Recovery Kit';
  openSheet('rkSheet');
  if (flow === 'create') { st.step = WEB ? 'secret' : 'dest'; if (!WEB) await browse(null); }
  else { st.step = 'pick'; if (!WEB) await browse(null); }
  render();
}

async function browse(path) {
  try { st.browse = await api('/recovery-kit/browse', { method: 'POST', body: { path } }); st.err = ''; }
  catch (e) { st.err = e.message; }
}

/* ---------- rendering ---------- */
function render() {
  const b = body(); if (!b) return;
  const f = { dest: viewDest, secret: viewSecret, show: viewShow, confirm: viewConfirm, existing: viewExisting, pass: viewPass, working: viewWorking,
    done: viewDone, pick: viewPick, unlock: viewUnlock, preview: viewPreview, staged: viewStaged, info: viewInfo, verify: viewVerify, guide: viewGuide }[st.step];
  b.innerHTML = (f ? f() : '') + errBox();
  const first = b.querySelector('[data-autofocus]'); if (first) first.focus();
}

const steps = (n, of) => `<p class="small muted rk-step">Step ${n} of ${of}</p>`;

function viewFolders(purpose) {
  const br = st.browse || {};
  if (!br.path) {
    const drives = br.drives || [];
    return `<p class="small">Choose a drive. ${purpose === 'dest' ? 'A USB drive or an external disk is best: keep it apart from this PC.' : ''}</p>
      <div class="rk-list" role="list">${drives.map((d) => `<button type="button" class="btn btn-ghost rk-item" role="listitem" data-rk-go="${esc(d.path)}">${d.type === 'removable' ? '🔌' : d.type === 'network' ? '🌐' : '💽'} ${esc(d.path)} ${esc(d.label || '')} <span class="muted small">${esc(d.type)}${d.free != null ? ` · ${fmtBytes(d.free)} free` : ''}</span></button>`).join('') || '<p class="small muted">No drives found.</p>'}</div>
      ${typedPath()}`;
  }
  const kits = purpose !== 'dest';
  return `<p class="small">In <b class="break">${esc(br.path)}</b></p>
    <div class="row-tight">${br.parent ? `<button type="button" class="btn btn-ghost btn-sm" data-rk-go="${esc(br.parent)}">⬆ Up</button>` : ''}<button type="button" class="btn btn-ghost btn-sm" data-rk-go="">Drives</button></div>
    <div class="rk-list" role="list">${(br.folders || []).map((n) => {
      const isKit = n.startsWith('AbhifyAI_Personal_Recovery_') && !n.endsWith('.part');
      const full = br.path.replace(/[\\/]+$/, '') + '\\' + n;
      return `<button type="button" class="btn btn-ghost rk-item" role="listitem" ${kits && isKit ? `data-rk-kit="${esc(full)}"` : `data-rk-go="${esc(full)}"`}>${isKit ? '🛟' : '📁'} ${esc(n)}${kits && isKit ? ' <span class="small">· choose</span>' : ''}</button>`;
    }).join('') || '<p class="small muted">No folders here.</p>'}</div>
    ${purpose === 'dest'
      ? `<div class="row-tight"><button type="button" class="btn btn-primary" data-rk="use-dest" ${br.allowed ? '' : 'disabled'}>Make the kit in this folder</button></div>${br.allowed ? '' : '<p class="small muted">This folder belongs to Abhify.AI or Windows. Choose another one.</p>'}`
      : `<div class="row-tight"><button type="button" class="btn btn-ghost" data-rk-kit="${esc(br.path)}">Use this folder as the kit</button></div>`}
    ${typedPath()}`;
}
const typedPath = () => `<form class="row-tight rk-path" data-rk-form="path"><label class="field grow">Or type a folder path<input name="path" autocomplete="off" spellcheck="false" placeholder="E:\\"></label><button class="btn btn-ghost btn-sm" type="submit">Open</button></form>`;

function viewDest() { return steps(1, 4) + '<h3>Where should the kit go?</h3>' + viewFolders('dest'); }

function viewSecret() {
  const has = !!st.status?.key_id;
  const o = (v, label, hint) => `<label class="rk-choice"><input type="radio" name="rkKind" value="${v}" ${st.kind === v ? 'checked' : ''}> <span><b>${label}</b><br><span class="small muted">${hint}</span></span></label>`;
  return steps(WEB ? 1 : 2, WEB ? 3 : 4) + `<h3>What unlocks the kit?</h3>
    <fieldset class="rk-choices"><legend class="sr-only">What unlocks the kit</legend>
    ${o('new-key', 'Create a new Recovery Key (recommended)', '36 letters and digits made by this app: the strongest choice. You write it down or keep it in a password manager.')}
    ${has ? o('recovery-key', 'Use my existing Recovery Key', `The key of your last kit (Key ID ${esc(st.status.key_id)}). You type it in.`) : ''}
    ${o('passphrase', 'Use my own passphrase', 'At least 12 characters. Easier to remember, but weaker than a Recovery Key.')}
    </fieldset>
    ${has && st.kind === 'new-key' ? '<p class="small">⚠ Your older kits still need their own key. Keep that key too.</p>' : ''}
    <p class="small"><b>If you lose it, the kit can never be opened.</b> There is no reset and no online recovery.</p>
    <div class="row end"><button type="button" class="btn btn-primary" data-rk="secret-next" data-autofocus>Next</button></div>`;
}

function viewShow() {
  const g = groups(st.key);
  return steps(WEB ? 2 : 3, WEB ? 3 : 4) + `<h3>Your new Recovery Key</h3>
    <p class="small">Write it down, print it, or save it in a password manager. <b>Keep it apart from the kit.</b> Abhify.AI can't show it again.</p>
    <p class="rk-key mono" role="text" aria-label="Recovery Key, ${g.length} groups: ${esc(g.join(', '))}">${g.map((x) => `<span>${esc(x)}</span>`).join('')}</p>
    <p class="small muted">Key ID: <span class="mono">${esc(st.keyId)}</span> (printed with the key; it matches the kit).</p>
    <div class="row-tight"><button type="button" class="btn btn-ghost" data-rk="copy" aria-label="Copy the Recovery Key">📋 Copy</button><button type="button" class="btn btn-ghost" data-rk="print" aria-label="Print the Recovery Key">🖨 Print</button></div>
    <p class="small muted">After pasting it into your password manager, copy something else so it doesn't stay on the clipboard.</p>
    <label class="rk-choice"><input type="checkbox" id="rkWrote"> <span>I have written down or saved my Recovery Key</span></label>
    <div class="row end"><button type="button" class="btn btn-primary" data-rk="show-next">Next</button></div>`;
}

function viewConfirm() {
  const [a, b] = st.ask;
  return `<h3>Type two groups back</h3><p class="small">This checks that you have the key. Look at what you wrote down.</p>
    <form data-rk-form="confirm" class="rk-form">
      <label class="field">Group ${a + 1}<input name="g1" maxlength="4" autocomplete="off" spellcheck="false" class="mono" data-autofocus></label>
      <label class="field">Group ${b + 1}<input name="g2" maxlength="4" autocomplete="off" spellcheck="false" class="mono"></label>
      <div class="row end"><button type="button" class="btn btn-ghost" data-rk="back-show">Show the key again</button><button class="btn btn-primary" type="submit">Make the kit</button></div>
    </form>`;
}

function viewExisting() {
  return `<h3>Your existing Recovery Key</h3><p class="small">Type the key of your last kit (Key ID <span class="mono">${esc(st.status?.key_id || '')}</span>).</p>
    <form data-rk-form="existing" class="rk-form"><label class="field">Recovery Key<input name="key" autocomplete="off" spellcheck="false" class="mono" data-autofocus></label>
    <div class="row end"><button class="btn btn-primary" type="submit">Make the kit</button></div></form>`;
}

function viewPass() {
  return `<h3>Your own passphrase</h3><p class="small">At least 12 characters. A few unrelated words are easier to remember and harder to guess than a short password.</p>
    <form data-rk-form="pass" class="rk-form">
      <label class="field">Passphrase<input name="p1" type="password" autocomplete="new-password" data-autofocus></label>
      <label class="field">Type it again<input name="p2" type="password" autocomplete="new-password"></label>
      <p class="small muted" id="rkStrength" aria-live="polite"></p>
      <div class="row end"><button class="btn btn-primary" type="submit">Make the kit</button></div></form>`;
}

function viewWorking() { return stateHtml('loading', st.flow === 'restore' ? 'Opening the kit…' : 'Making and checking your kit…', 'The backup is encrypted, written, read back and opened again before it counts as done. This can take a minute.'); }

function viewDone() {
  const r = st.result || {};
  return `<div class="rk-done">${stateHtml('success', 'Your Personal Recovery Kit is ready', '')}
    <ul class="small"><li>${r.where === 'downloads' ? `Saved as four downloads. <b>Move all four files together</b> into one folder on your USB drive (the guide says so too).` : `Folder: <b class="break">${esc(r.folder || '')}</b>`}</li>
    ${r.bytes ? `<li>Size: ${fmtBytes(r.bytes)}</li>` : ''}${r.keyId || r.key_id ? `<li>Key ID: <span class="mono">${esc(r.keyId || r.key_id)}</span></li>` : ''}
    <li>✓ Read back and opened again with your key before this message.</li></ul>
    <p class="small">Keep the kit and your ${st.kind === 'passphrase' ? 'passphrase' : 'Recovery Key'} in different places.</p>
    <div class="row end"><button type="button" class="btn btn-primary" data-rk="close">Done</button></div></div>`;
}

function viewPick() {
  const what = { restore: 'restore', info: 'look at', verify: 'check', guide: 'make the guide for' }[st.flow];
  if (WEB) {
    return `<h3>Choose the kit</h3><p class="small">Choose the kit's files to ${what} (all four if you can; at least <span class="mono">AbhifyAI_Encrypted_Backup.abk</span>).</p>
      <label class="btn btn-ghost link-as-btn">Choose files…<input type="file" id="rkFiles" multiple accept=".abk,.json,.txt" hidden></label>`;
  }
  return `<h3>Choose the kit</h3><p class="small">Open the drive, then choose the kit folder (it starts with AbhifyAI_Personal_Recovery_).</p>` + viewFolders('kit');
}

function infoList(i) {
  if (!i) return '';
  return `<ul class="small rk-info">
    ${i.created ? `<li>Made: ${esc(when(i.created))}</li>` : ''}${i.app_version ? `<li>App version: ${esc(i.app_version)}</li>` : ''}
    ${i.backup_id ? `<li>Backup ID: <span class="mono">${esc(i.backup_id)}</span></li>` : ''}
    <li>Opens with: ${i.secret === 'passphrase' ? 'your own passphrase' : i.key_id ? `the Recovery Key with Key ID <span class="mono">${esc(i.key_id)}</span>` : 'its key or passphrase'}</li>
    ${i.bytes ? `<li>Size: ${fmtBytes(i.bytes)}</li>` : ''}
    ${(i.categories_included || []).length ? `<li>Included: ${esc(i.categories_included.join(', '))}</li>` : ''}
    ${(i.categories_excluded || []).length ? `<li>Not included: ${esc(i.categories_excluded.map((c) => c.name).join(', '))}</li>` : ''}
    ${i.manifest === false ? '<li>⚠ The manifest is missing from this folder.</li>' : ''}</ul>`;
}

function keyForm(label = 'Open the kit', name = 'unlock') {
  const pass = st.info?.secret === 'passphrase';
  return `<form data-rk-form="${name}" class="rk-form"><label class="field">${pass ? 'Passphrase' : 'Recovery Key'}<input name="key" ${pass ? 'type="password"' : 'class="mono" spellcheck="false"'} autocomplete="off" data-autofocus></label>
    <div class="row end"><button class="btn btn-primary" type="submit">${label}</button></div></form>`;
}

function viewUnlock() {
  return `<h3>Unlock the kit</h3>${infoList(st.info)}<p class="small">Type the key. It is checked for typos here first; nothing changes until you confirm.</p>${keyForm()}`;
}

function viewPreview() {
  const p = st.preview || {};
  if (WEB) {
    const pl = st.plan, lab = { settings: 'Saved items and settings', messages: 'Chat messages', memories: 'Memories' };
    return `<h3>What the kit holds</h3><p class="small">Made ${esc(when(st.opened?.inner?.created || st.opened?.backup?.created))}.</p>
      <table class="rk-table"><thead><tr><th scope="col">Category</th><th scope="col">New</th><th scope="col">Already here</th><th scope="col">Different</th><th scope="col">If different</th></tr></thead><tbody>
      ${Object.keys(lab).map((c) => `<tr><th scope="row">${lab[c]}</th><td>${pl[c].add.length}</td><td>${pl[c].same}</td><td>${pl[c].differ.length}</td><td>${pl[c].differ.length ? `<label class="small"><input type="checkbox" data-rk-use="${c}"> Use the kit's version</label>` : '–'}</td></tr>`).join('')}
      </tbody></table>
      <p class="small">New items are added; identical ones are skipped. <b>Different items keep this browser's version</b> unless you tick "Use the kit's version".</p>
      ${(st.opened?.notes || []).map((n) => `<p class="small muted">ℹ ${esc(n)}</p>`).join('')}
      <p class="small">Not restored: the connection to a computer, your privacy choices, AI models.</p>
      <p class="small">First a backup of this browser is downloaded (locked with the same key). Then everything is written at once, or nothing is.</p>
      <label class="rk-choice"><input type="checkbox" id="rkUnderstand"> <span>I understand. Restore the kit into this browser.</span></label>
      <div class="row end"><button type="button" class="btn btn-ghost" data-rk="close">Cancel</button><button type="button" class="btn btn-primary" data-rk="do-restore">Restore</button></div>`;
  }
  const c = p.counts || {};
  return `<h3>What the kit holds</h3><p class="small">Made ${esc(when(p.created))} by Abhify.AI ${esc(p.app_version || '')}.</p>
    <ul class="small"><li>${c.conversations ?? '–'} conversations, ${c.messages ?? '–'} messages</li><li>${c.memories ?? '–'} memories</li><li>${c.documents ?? 0} documents</li><li>${c.files ?? '–'} files in all (${fmtBytes(c.bytes)})</li>
    <li>✓ Every part opened and checked${p.manifest_match ? '; the manifest matches the sealed copy' : ''}; database check: ${esc(p.db_check || '')}</li></ul>
    ${(p.notes || []).map((n) => `<p class="small muted">ℹ ${esc(n)}</p>`).join('')}
    <p class="small"><b>Not restored:</b></p><ul class="small">${(p.will_not_return || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
    <p class="small rk-warn" role="note">⚠ ${esc(p.replaces || '')}</p>
    <label class="rk-choice"><input type="checkbox" id="rkUnderstand"> <span>I understand that all of this app's data on this PC is replaced by the kit's.</span></label>
    <div class="row end"><button type="button" class="btn btn-ghost" data-rk="close">Cancel</button><button type="button" class="btn btn-primary" data-rk="do-restore">Restore</button></div>`;
}

function viewStaged() {
  const r = st.result || {};
  if (WEB) {
    return stateHtml('success', 'Restored', `${r.settings} saved items and ${r.rows} chats and memories were restored${Object.values(r.kept || {}).some(Boolean) ? `; ${Object.values(r.kept).reduce((a, b) => a + b, 0)} different items kept this browser's version` : ''}${r.notStored ? `; ${r.notStored} chats or memories wait until the in-browser AI is set up` : ''}. The page reloads now.`);
  }
  return `${stateHtml('success', 'Ready to restore', '')}<p class="small">${esc(r.note || '')}</p><div class="row end"><button type="button" class="btn btn-primary" data-rk="close">OK</button></div>`;
}

function viewInfo() { return `<h3>Backup information</h3>${infoList(st.info)}<p class="small muted">Read from the kit's plain files. No key was needed and nothing was opened.</p><div class="row end"><button type="button" class="btn btn-primary" data-rk="close">Done</button></div>`; }

function viewVerify() {
  const v = st.verify;
  const files = (v?.files || []).map((f) => `<li>${f.status === 'ok' ? '✓' : '⚠'} ${esc(f.name)}: ${esc(f.status)}</li>`).join('');
  return `<h3>Integrity check</h3>${infoList(st.info)}${v ? `<ul class="small">${files}${v.decrypted ? '<li>✓ Opened with your key: every part checked</li>' : ''}${v.manifest_match ? '<li>✓ The manifest matches the sealed copy</li>' : ''}${v.db_check ? `<li>Database check: ${esc(v.db_check)}</li>` : ''}</ul>
    <p class="small ${v.ok ? '' : 'rk-warn'}" role="status">${v.ok ? '✓ ' : '⚠ '}${esc(v.message || '')}</p>${v.report_updated ? '<p class="small muted">Added to the kit\'s integrity report.</p>' : ''}` : ''}
    ${v && v.ok && !v.decrypted ? `<p class="small">To check that it really opens, type the key (nothing is restored):</p>${keyForm('Check with the key', 'verify-key')}` : ''}
    <div class="row end"><button type="button" class="btn btn-ghost" data-rk="close">Done</button></div>`;
}

function viewGuide() {
  return `<h3>Recovery Guide</h3><p class="small">Instructions only: it contains no key, no passphrase and none of your personal content.</p>
    <div class="row-tight"><button type="button" class="btn btn-primary" data-rk="guide-save">⬇ Save the guide</button><button type="button" class="btn btn-ghost" data-rk="guide-print">🖨 Print the guide</button></div>
    <pre class="rk-guide small">${esc(st.result?.text || '')}</pre><div class="row end"><button type="button" class="btn btn-ghost" data-rk="close">Done</button></div>`;
}

/* ---------- actions ---------- */
function fail(e) { st.busy = false; st.err = e?.message === 'offline' ? 'The Abhify.AI app on this computer is not reachable.' : (e?.message || String(e)); render(); }

async function onClick(e) {
  const go = e.target.closest('[data-rk-go]');
  if (go) { await browse(go.dataset.rkGo || null); render(); return; }
  const kit = e.target.closest('[data-rk-kit]');
  if (kit) { await chooseKit(kit.dataset.rkKit); return; }
  const b = e.target.closest('[data-rk]'); if (!b || st.busy) return;
  const a = b.dataset.rk; st.err = '';
  try {
    if (a === 'close') return close();
    if (a === 'use-dest') { st.path = st.browse.path; st.step = 'secret'; return render(); }
    if (a === 'secret-next') {
      st.kind = (body().querySelector('input[name=rkKind]:checked') || {}).value || 'new-key';
      if (st.kind === 'new-key') {
        const k = WEB ? await (await eng()).newKey() : await api('/recovery-kit/new-key', { method: 'POST' });
        st.key = k.key; st.keyId = k.keyId || k.key_id; st.replace = !!st.status?.key_id; st.step = 'show';
      } else st.step = st.kind === 'recovery-key' ? 'existing' : 'pass';
      return render();
    }
    if (a === 'copy') {
      await navigator.clipboard.writeText(st.key); toast('Copied. Paste it into your password manager, then copy something else.', 5000); return;
    }
    if (a === 'print') return printText(`Abhify.AI Recovery Key\n\n${st.key}\n\nKey ID: ${st.keyId}\nMade: ${new Date().toLocaleString()}\n\nThis key unlocks your Abhify.AI Personal Recovery Kit with the same Key ID.\nKeep it apart from the kit. Anyone with both can read your data.\nIf you lose it, the kit can never be opened.`);
    if (a === 'show-next') {
      if (!$('#rkWrote')?.checked) { st.err = 'Tick the box once you have written down or saved the key.'; return render(); }
      const pickTwo = () => { const x = crypto.getRandomValues(new Uint32Array(2)); const i = x[0] % 8; let j = x[1] % 7; if (j >= i) j++; return [Math.min(i, j), Math.max(i, j)]; };
      st.ask = pickTwo(); st.step = 'confirm'; return render();                                     // R4: groups 1-8, never the check group
    }
    if (a === 'back-show') { st.step = 'show'; return render(); }
    if (a === 'do-restore') return doRestore();
    if (a === 'guide-save') return download(st.result.name || 'AbhifyAI_Recovery_Guide.txt', st.result.text);
    if (a === 'guide-print') return printText(st.result.text);
  } catch (err) { fail(err); }
}

function onChange(e) {
  if (e.target.name === 'rkKind') { st.kind = e.target.value; render(); return; }
  if (e.target.id === 'rkFiles') { const list = [...(e.target.files || [])]; e.target.value = ''; if (list.length) chooseWebFiles(list); }   // copy first: clearing the input empties its FileList
  if (e.target.name === 'p1') strength(e.target.value);
}
function strength(p) {
  const el = $('#rkStrength'); if (!el) return;
  const words = String(p).trim().split(/\s+/).filter(Boolean).length;
  el.textContent = p.length < 12 ? `${12 - p.length} more characters needed.` : (/^(.)\1+$/.test(p) || /^(password|123456|qwerty)/i.test(p)) ? 'Too easy to guess: choose something else.'
    : (p.length >= 20 || words >= 4) ? 'Good length.' : 'OK. Longer is stronger: four or more unrelated words are best.';
}

async function onSubmit(form) {
  if (st.busy) return;
  const kind = form.dataset.rkForm, v = (n) => form.elements[n]?.value ?? '';
  st.err = '';
  try {
    if (kind === 'path') { await browse(v('path').trim()); return render(); }
    if (kind === 'confirm') {
      const g = groups(st.key);
      if (v('g1').trim().toUpperCase() !== g[st.ask[0]] || v('g2').trim().toUpperCase() !== g[st.ask[1]]) { st.err = "Those groups don't match the key. Look again, or show the key again."; return render(); }
      return makeKit('recovery-key', st.key, st.replace);
    }
    if (kind === 'existing') return makeKit('recovery-key', v('key'), false);
    if (kind === 'pass') {
      if (v('p1') !== v('p2')) { st.err = "The two passphrases don't match."; return render(); }
      return makeKit('passphrase', v('p1'), false);
    }
    if (kind === 'unlock') return unlock(v('key'));
    if (kind === 'verify-key') return verifyWithKey(v('key'));
  } catch (err) { fail(err); } finally { form.querySelectorAll('input').forEach((i) => { i.value = ''; }); }   // the key never stays in a field
}

async function makeKit(kind, secret, replace) {
  st.busy = true; const prev = st.step; st.step = 'working'; render();
  try {
    if (WEB) st.result = await (await eng()).createKit(kind, secret, appVersion(), { replaceKey: replace });
    else st.result = await api('/recovery-kit/create', { method: 'POST', timeout: 3600000, body: { dest: st.path, kind, secret, replace_key: replace } });
    st.key = null; st.busy = false; st.step = 'done'; render();                                       // the key is forgotten here
  } catch (e) {
    st.busy = false; st.step = e.code === 'cancelled' ? prev : (kind === 'passphrase' ? 'pass' : st.key ? 'confirm' : 'existing');
    if (e.code === 'key-change') { st.step = 'secret'; st.kind = 'new-key'; }
    fail(e);
  }
}

async function chooseKit(path) {
  st.path = path; st.err = '';
  try {
    if (st.flow === 'guide') { st.result = await api('/recovery-kit/guide', { method: 'POST', body: { path } }); st.step = 'guide'; return render(); }
    st.info = await api('/recovery-kit/info', { method: 'POST', body: { path } });
    if (st.flow === 'info') st.step = 'info';
    else if (st.flow === 'verify') { st.verify = await api('/recovery-kit/verify', { method: 'POST', timeout: 3600000, body: { path } }); st.step = 'verify'; }
    else st.step = 'unlock';
    render();
  } catch (e) { fail(e); }
}

async function chooseWebFiles(list) {
  try {
    const m = await eng();
    st.files = await m.readChosen(list);
    const chk = await m.checkFiles(st.files);
    const man = chk.manifest;
    st.info = man ? { ...man, manifest: true } : { manifest: false };
    if (st.flow === 'guide') {
      if (!man) throw new Error("The kit's manifest wasn't chosen, so its guide can't be made again. Choose AbhifyAI_Backup_Manifest.json too.");
      st.result = { name: m.GUIDE, text: m.guideText(man) }; st.step = 'guide';
    } else if (st.flow === 'info') st.step = 'info';
    else if (st.flow === 'verify') {
      st.verify = { files: chk.files, ok: chk.ok, message: chk.ok ? "The kit's files are complete and unchanged. Enter the key to check that it opens." : 'A file in the kit was changed, damaged or is missing.' };
      st.step = 'verify';
    } else st.step = 'unlock';
    render();
  } catch (e) { fail(e); }
}

async function unlock(secret) {
  st.busy = true; st.step = 'working'; render();
  try {
    if (WEB) {
      const m = await eng(); const w = await wbm();
      st.opened = await m.openKit(st.files, secret);
      st.plan = w.plan(st.opened.backup, await w.currentData());
    } else {
      st.preview = await api('/recovery-kit/preview', { method: 'POST', timeout: 3600000, body: { path: st.path, secret } });
    }
    st.busy = false; st.step = 'preview'; render();
  } catch (e) { st.step = 'unlock'; fail(e); }
}

async function verifyWithKey(secret) {
  st.busy = true;
  try {
    if (WEB) {
      const o = await (await eng()).openKit(st.files, secret);
      st.verify = { ...st.verify, ok: true, decrypted: true, manifest_match: o.manifestMatch, message: 'The kit is complete and opens with your key.' };
    } else st.verify = await api('/recovery-kit/verify', { method: 'POST', timeout: 3600000, body: { path: st.path, secret } });
    st.busy = false; render();
  } catch (e) { fail(e); }
}

async function doRestore() {
  if (!$('#rkUnderstand')?.checked) { st.err = 'Tick the box to confirm first. Nothing has changed.'; return render(); }
  st.busy = true;
  try {
    if (WEB) {
      const use = {}; body().querySelectorAll('[data-rk-use]').forEach((c) => { use[c.dataset.rkUse] = c.checked; });
      st.result = await (await eng()).restoreKit(st.opened, use);
      st.opened = null; st.step = 'staged'; render();
      (await wbm()).reloadSoon(3500);
    } else {
      st.result = await api('/recovery-kit/restore', { method: 'POST', body: { token: st.preview.token, confirm: true } });
      st.preview = null; st.step = 'staged'; render();
    }
    st.busy = false;
  } catch (e) { fail(e); }
}

function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
  Object.assign(document.createElement('a'), { href: url, download: name }).click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
}

/** Prints only [text] (a print-only area; the rest of the page is hidden while printing), then clears it. */
function printText(text) {
  const el = $('#rkPrint'); if (!el) return;
  el.textContent = text; document.body.classList.add('rk-printing');
  const done = () => { el.textContent = ''; document.body.classList.remove('rk-printing'); window.removeEventListener('afterprint', done); };
  window.addEventListener('afterprint', done);
  window.print();
  setTimeout(done, 60000);
}
