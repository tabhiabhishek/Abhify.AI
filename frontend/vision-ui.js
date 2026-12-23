/* 7.9 Multimodal (Windows app only): ask about an image with a LOCAL vision model (Ollama on this computer).
   - Optional: no image model is installed by default. The panel lists the supported models with their real download size
     and licence; one is downloaded only when you press Download (the existing model download with its disk check).
   - The image goes only to Ollama on this computer. It isn't stored or indexed, and it's never sent to an online provider.
     The question and answer can be added to the chat view (they aren't saved in the chat history).
   - Web app: not offered (the browser has no image model); the panel says so.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, stateHtml, PLATFORM, addMsg, switchTab). */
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
  return st;
}

function setImage(file) {
  if (!file) return;
  if (!/^image\/(png|jpeg|webp)$/.test(file.type)) { toast('Use a JPEG, PNG or WebP image.'); return; }
  if (file.size > MAX) { toast('The image is larger than 8 MB.'); return; }
  const r = new FileReader();
  r.onload = () => {
    image = { name: file.name, dataUrl: String(r.result), size: file.size };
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
      <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" id="visionToChat">Add to the chat view</button></div></div>`;
    $('#visionToChat').onclick = () => {
      closeSheet('visionSheet'); switchTab('chat');
      addMsg('user', `🖼 ${esc(image.name)}: ${esc(q)}`);
      addMsg('bot', `<p style="white-space:pre-wrap">${esc(r.answer)}</p><p class="muted small">Answered by ${esc(r.model)} on this computer. Not saved in the chat history.</p>`);
    };
  } catch (e) { out.innerHTML = stateHtml('error', 'No answer', errText(e)); }
  $('#visionAsk').disabled = false;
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
}
let wired = false;
export function openVision() {
  closePages(); openSheet('visionSheet');
  if (!wired) {
    wired = true;
    $('#visionBody').addEventListener('click', click);
    $('#visionFile').addEventListener('change', (e) => { setImage(e.target.files?.[0]); e.target.value = ''; });
    $('#visionClose').addEventListener('click', () => { clearTimeout(pollTimer); closeSheet('visionSheet'); });
  }
  $('#visionPick').disabled = web(); $('#visionQ').disabled = web();
  renderModels();
}

/* Test hooks: the image checks only. */
export const _limits = { MAX };
