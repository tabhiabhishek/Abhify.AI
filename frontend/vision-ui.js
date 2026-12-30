/* 7.9 Multimodal (Windows app only): ask about an image with a LOCAL vision model (Ollama on this computer).
   - Optional: no image model is installed by default. The panel lists the supported models with their real download size
     and licence; one is downloaded only when you press Download (the existing model download with its disk check).
   - The image goes only to Ollama on this computer. It isn't stored or indexed, and it's never sent to an online provider.
     The question and answer can be added to the chat view (they aren't saved in the chat history).
   - Web app: not offered (the browser has no image model); the panel says so.
   - 9.9: "Read the text" uses Windows' own text recognition (no model download), after the Privacy Center permission
     "Read text in images" (asked here the first time). A screenshot can be pasted (Ctrl+V) or dropped. An answer or the
     read text can be saved to Knowledge (a text document) or added to a research notebook (a note); nothing else is kept.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, stateHtml, PLATFORM, addMsg, switchTab,
   uploadKnowledge). */
const web = () => PLATFORM === 'web';
const errText = (e) => (e?.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e?.message || String(e));
const MAX = 8 * 1024 * 1024;
let image = null;                       // { name, dataUrl, size }
let pollTimer = 0;

function gb(n) { return `${(n / 1024 ** 3).toFixed(1)} GB`; }
/* 9.9: whether the model fits this computer (the shared model-fit rule, computed by the app); pure (tested) */
export function fitLine(m, recommended) {
  if (!m.fit) return '';
  if (m.name === recommended) return `<br><span class="tag">Recommended for this computer</span> ${esc(m.fit.reason)}`;
  return m.fit.fits ? `<br>Fits this computer: ${esc(m.fit.reason)}` : `<br><b>Too big for this computer.</b> ${esc(m.fit.reason)}`;
}
async function renderModels() {
  const box = $('#visionModels');
  if (web()) { box.innerHTML = stateHtml('empty', 'Not available in the Web app', 'Asking about images needs an image model on a computer: use the Windows app. On Android, attach a photo in chat to read its text.', true); return null; }
  let st;
  try { st = await api('/vision/status', { timeout: 8000 }); } catch (e) { box.innerHTML = stateHtml('error', "Couldn't check the image models", errText(e)); return null; }
  let pulls = {};
  try { pulls = (await api('/setup/models/pull', { timeout: 5000 })).pulls || {}; } catch { /* no progress to show */ }
  const rows = st.models.map((m) => {
    const p = pulls[m.name];
    const prog = p && p.status === 'downloading' ? ` · downloading ${p.total ? Math.floor((p.completed * 100) / p.total) : 0}%` : p && p.status === 'error' ? ` · ${esc(p.message || 'download failed')}` : '';
    const fit = fitLine(m, st.recommended);
    return `<div class="row-tight" data-vmodel="${esc(m.name)}" data-vfit="${m.fit && !m.fit.fits ? 'no' : 'yes'}"><span class="small"><b>${esc(m.name)}</b> · ${esc(m.use)} · ${gb(m.download_bytes)} download · needs about ${m.memory_required_gb} GB memory · ${esc(m.license)}${prog}${fit}</span>
      ${m.installed ? '<span class="tag">Installed</span>' : `<button type="button" class="btn btn-ghost btn-sm" data-vdl="${esc(m.name)}" ${p && p.status === 'downloading' ? 'disabled' : ''}>Download</button>`}</div>`;
  }).join('');
  box.innerHTML = `${st.reachable ? '' : '<p class="small" role="alert">Ollama isn\'t running on this computer. Start it (AI models & setup).</p>'}
    <p class="muted small">${st.installed.length ? `Ready: ${st.installed.map(esc).join(', ')}.` : 'No image model is installed yet. Choose one and press Download (nothing downloads by itself).'}</p><div class="list">${rows}</div>`;
  const busy = Object.values(pulls).some((p) => p.status === 'downloading' && st.models.some((m) => m.name === p.model));
  clearTimeout(pollTimer);
  if (busy && !$('#visionSheet').classList.contains('hidden')) pollTimer = setTimeout(renderModels, 2500);
  $('#visionAsk').disabled = !st.installed.length || !image;
  $('#visionRead').disabled = !image;
  return st;
}

/* 9.9: a pasted screenshot has no useful name; give it one with the date and time. Pure (tested). */
export function imageName(name, now = new Date()) {
  const n = String(name || '').trim();
  if (n && !/^image\.(png|jpe?g|webp)$/i.test(n)) return n;
  const p = (x) => String(x).padStart(2, '0');
  return `Screenshot ${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())} ${p(now.getHours())}.${p(now.getMinutes())}.png`;
}

function setImage(file) {
  if (!file) return;
  if (!/^image\/(png|jpeg|webp)$/.test(file.type)) { toast('Use a JPEG, PNG or WebP image.'); return; }
  if (file.size > MAX) { toast('The image is larger than 8 MB.'); return; }
  const r = new FileReader();
  r.onload = () => {
    image = { name: imageName(file.name), dataUrl: String(r.result), size: file.size };
    $('#visionPreview').innerHTML = `<img src="${esc(image.dataUrl)}" alt="The image you chose: ${esc(file.name)}" class="vision-img">`;
    renderModels();
  };
  r.onerror = () => toast("The image couldn't be read.");
  r.readAsDataURL(file);
}

async function ask() {
  if (!image) { toast('Choose an image first.'); return; }
  const q = $('#visionQ').value.trim() || 'Describe this image.';
  const out = $('#visionAnswer');
  $('#visionAsk').disabled = true;
  out.innerHTML = stateHtml('loading', 'The image model is looking at the picture… (the first answer can take a minute while it loads)');
  try {
    const r = await api('/vision/ask', { method: 'POST', body: { image: image.dataUrl, question: q }, timeout: 310000 });
    out.innerHTML = `<div class="card"><p class="small muted">${esc(r.model)} · on this computer · the image wasn't stored</p><div class="small" style="white-space:pre-wrap">${esc(r.answer)}</div>
      <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" id="visionToChat">Add to the chat view</button></div>${saveRow()}</div>`;
    result = { kind: 'answer', text: `Question: ${q}\n\n${r.answer}`, name: image.name };
    $('#visionToChat').onclick = () => {
      closeSheet('visionSheet'); switchTab('chat');
      addMsg('user', `🖼 ${esc(image.name)}: ${esc(q)}`);
      addMsg('bot', `<p style="white-space:pre-wrap">${esc(r.answer)}</p><p class="muted small">Answered by ${esc(r.model)} on this computer. Not saved in the chat history.</p>`);
    };
  } catch (e) { out.innerHTML = stateHtml('error', 'No answer', errText(e)); }
  $('#visionAsk').disabled = false;
}

/* ---------------- 9.9: read the text with Windows' own text recognition (no image model needed) ---------------- */
let result = null;                     // the last answer or read text: { kind: 'answer' | 'text', text, name }
let ocrLangsShown = false;
async function ocrStatus() {
  const st = await api('/ocr/status', { timeout: 8000 });
  if (!ocrLangsShown && st.languages?.length) {
    ocrLangsShown = true;
    $('#visionLang').innerHTML = `<option value="auto">Automatic</option>${st.languages.map((l) => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}${st.hindi ? '' : '<option value="hi">Hindi (not installed in Windows)</option>'}`;
  }
  return st;
}

function permissionCard() {
  return `<div class="card" role="alert"><p class="small"><b>Read text in images on this computer?</b> Windows' own text recognition reads the text in images you choose, and in scanned PDF pages you upload to Knowledge or attach in Chat. Nothing is downloaded, stored or sent online. You can turn it off any time in Settings → Privacy Center.</p>
    <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" id="visionOcrAllow">Allow</button><button type="button" class="btn btn-ghost btn-sm" id="visionOcrNo">Not now</button></div></div>`;
}

async function readText() {
  if (!image) { toast('Choose an image first.'); return; }
  const out = $('#visionAnswer');
  let st;
  try { st = await ocrStatus(); } catch (e) { out.innerHTML = stateHtml('error', "Couldn't check text recognition", errText(e)); return; }
  if (!st.available) { out.innerHTML = stateHtml('error', 'Text recognition isn\'t available', 'Windows has no text recognition language installed. Add one in Windows Settings → Time & language.'); return; }
  if (!st.allowed) {
    out.innerHTML = permissionCard();
    $('#visionOcrAllow').onclick = async () => {
      try { await api('/privacy/consent', { method: 'PUT', body: { cell: 'media.ocr.local', value: true } }); readText(); } catch (e) { toast(errText(e)); }
    };
    $('#visionOcrNo').onclick = () => { out.innerHTML = ''; };
    return;
  }
  const lang = $('#visionLang').value;
  if (lang === 'hi' && !st.hindi) { out.innerHTML = stateHtml('error', 'Hindi isn\'t installed in Windows', st.hindi_help); return; }
  $('#visionRead').disabled = true;
  out.innerHTML = stateHtml('loading', 'Reading the text…');
  try {
    const r = await api('/ocr/image', { method: 'POST', body: { image: image.dataUrl, language: lang }, timeout: 120000 });
    result = { kind: 'text', text: r.text, name: image.name };
    out.innerHTML = r.text
      ? `<div class="card"><p class="small muted">Read by Windows on this computer (${esc(r.language)}, ${r.lines.length} line${r.lines.length === 1 ? '' : 's'}, ${r.seconds} s) · the image wasn't stored. Check it: text recognition can misread.</p>
        <label class="field">Text (you can correct it)<textarea class="input" id="visionText" rows="8">${esc(r.text)}</textarea></label>
        <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" id="visionCopy">Copy</button><button type="button" class="btn btn-ghost btn-sm" id="visionTextChat">Ask about it in chat</button><button type="button" class="btn btn-ghost btn-sm" id="visionChart">Chart this</button></div>${saveRow()}</div>`
      : stateHtml('empty', 'No text found', 'Windows found no text in this image. Try a sharper image, or choose the text language.');
  } catch (e) { out.innerHTML = stateHtml('error', 'Couldn\'t read the text', errText(e)); }
  $('#visionRead').disabled = false;
}

function currentText() {
  return result?.kind === 'text' && $('#visionText') ? $('#visionText').value.trim() : (result?.text || '').trim();
}

/* Save: to Knowledge (a text document named after the image) or to a research notebook (a note source). */
function saveRow() {
  return `<div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" id="visionSaveKb">Save to Knowledge</button>
    <button type="button" class="btn btn-ghost btn-sm" id="visionSaveNb">Add to a notebook</button></div><div id="visionSaveTo"></div>`;
}

/* The Knowledge document for a saved result. Pure (tested). */
export function savedDoc(res, text) {
  const base = String(res.name || 'image').replace(/\.(png|jpe?g|webp)$/i, '');
  const what = res.kind === 'text' ? 'image text' : 'image answer';
  return { filename: `${base} (${what}).md`, body: `# ${base} (${what})\n\n${text}\n` };
}

async function saveToKnowledge() {
  const text = currentText();
  if (!text) { toast('There is nothing to save.'); return; }
  const doc = savedDoc(result, text);
  await uploadKnowledge(new File([doc.body], doc.filename, { type: 'text/markdown' }));
}

async function saveToNotebook() {
  const text = currentText();
  if (!text) { toast('There is nothing to save.'); return; }
  const box = $('#visionSaveTo');
  let nbs;
  try { nbs = (await api('/research/notebooks')).notebooks || []; } catch (e) { toast(errText(e)); return; }
  if (!nbs.length) { box.innerHTML = '<p class="small muted">You have no research notebooks yet. Create one in Research notebooks, then add this to it.</p>'; return; }
  box.innerHTML = `<div class="row-tight"><select class="input" style="width:auto" id="visionNbPick" aria-label="Notebook">${nbs.map((n) => `<option value="${esc(n.id)}">${esc(n.title)}</option>`).join('')}</select>
    <button type="button" class="btn btn-primary btn-sm" id="visionNbAdd">Add</button></div>`;
  $('#visionNbAdd').onclick = async () => {
    const id = $('#visionNbPick').value;
    try {
      await api(`/research/notebooks/${encodeURIComponent(id)}/pins`, { method: 'POST', body: {
        kind: 'note', ref: `image:${result.name}:${Date.now()}`, title: savedDoc(result, text).filename.replace(/\.md$/, ''), excerpt: text.slice(0, 1200) } });
      box.innerHTML = `<p class="small">Added to the notebook${text.length > 1200 ? ' (the first 1,200 characters; Save to Knowledge keeps all of it)' : ''}.</p>`;
    } catch (e) { toast(errText(e)); }
  };
}

function onPaste(e) {
  if ($('#visionSheet').classList.contains('hidden') || web()) return;
  const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith('image/'));
  if (f) { e.preventDefault(); setImage(f); }
}

function click(ev) {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.dataset.vdl) {
    const name = b.dataset.vdl, row = b.closest('[data-vmodel]');
    const tooBig = row?.dataset.vfit === 'no' ? '\nThis model is too big for this computer: it may not load, or may make the computer very slow.' : '';   // 9.9
    if (!confirm(`Download ${name}? ${row ? row.textContent.split('·').slice(2, 3).join('').trim() : ''}${tooBig}\nIt is saved by Ollama on this computer and can be removed in AI Models.`)) return;
    b.disabled = true;
    api('/setup/models/pull', { method: 'POST', body: { model: name, confirm: true } }).then(() => renderModels()).catch((e) => { toast(errText(e)); renderModels(); });
    return;
  }
  if (b.id === 'visionPick') { $('#visionFile').click(); return; }
  if (b.id === 'visionAsk') ask();
  if (b.id === 'visionRead') readText();                                                       // 9.9
  if (b.id === 'visionSaveKb') saveToKnowledge();
  if (b.id === 'visionSaveNb') saveToNotebook();
  if (b.id === 'visionCopy') navigator.clipboard?.writeText(currentText()).then(() => toast('Copied.'), () => toast("Couldn't copy."));
  if (b.id === 'visionChart') { closeSheet('visionSheet'); window.openChart?.({ text: currentText(), name: `${result?.name || 'Image'} (table read from the image)` }); return; }   // 9.9 dev.5
  if (b.id === 'visionTextChat') {
    const t = currentText(); if (!t) return;
    closeSheet('visionSheet'); switchTab('chat');
    const box = $('#chatText'); box.value = `About this text from ${result.name}:\n\n${t.slice(0, 6000)}\n\n`; box.focus();
    window.abhifyMediaText = { kind: 'image', text: t.slice(0, 6000) };          // 10.4.0-dev.2 (H3): private, kept on this computer
  }
}
let wired = false;
export function openVision() {
  closePages(); openSheet('visionSheet');
  if (!wired) {
    wired = true;
    $('#visionBody').addEventListener('click', click);
    $('#visionFile').addEventListener('change', (e) => { setImage(e.target.files?.[0]); e.target.value = ''; });
    $('#visionClose').addEventListener('click', () => { clearTimeout(pollTimer); closeSheet('visionSheet'); });
    document.addEventListener('paste', onPaste);                                               // 9.9: paste a screenshot
    const body = $('#visionBody');
    body.addEventListener('dragover', (e) => { if (!web() && [...(e.dataTransfer?.types || [])].includes('Files')) e.preventDefault(); });
    body.addEventListener('drop', (e) => { if (web()) return; const f = e.dataTransfer?.files?.[0]; if (f) { e.preventDefault(); setImage(f); } });
  }
  $('#visionPick').disabled = web(); $('#visionQ').disabled = web(); $('#visionRead').disabled = web() || !image;
  renderModels();
}

/* Test hooks: the image checks only. */
export const _limits = { MAX };
