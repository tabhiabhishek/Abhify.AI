/* 10.3 (P4) Record benchmark clips, Windows (Settings → Voice). A speaker reads one of the fixed English, Hindi or Hinglish
   sentences; the clip is saved on this computer with its EXACT reference: the sentence, or what was actually said when the
   speaker changed, skipped or added a word (edit it before saving). Nothing is recognized or "fixed" here, nothing is uploaded,
   synced or backed up. The microphone is used only between Record and Stop. Speakers are codes (S01…), never names.
   The clips are read by packaging/voice/voice_bench.py (docs/VOICE_BENCHMARK.md).
   Uses app.js globals: $, esc, api, toast, openMic, micErrorMessage, voice, PLATFORM, state. */
const LANG = { en: 'English', hi: 'Hindi', hinglish: 'Hinglish' };
const rec = { media: null, stream: null, chunks: [], blob: null, type: '', timer: 0 };
let data = null;

const available = () => PLATFORM !== 'web' && state.apiBase !== null && !state.remote;

function stopStream() { rec.stream?.getTracks().forEach((t) => t.stop()); rec.stream = null; clearTimeout(rec.timer); }

export async function render() {
  const box = $('#benchBox'); if (!box) return;
  if (!available()) { box.innerHTML = '<p class="muted small">Recording benchmark clips needs the Abhify.AI app on this computer.</p>'; return; }
  try { data = await api('/voice/bench/clips', { timeout: 8000 }); } catch (e) { box.innerHTML = `<p class="muted small">Couldn't load: ${esc(e.message)}</p>`; return; }
  const c = data.counts || {};
  const opts = data.sentences.map((s) => `<option value="${esc(s.id)}">${esc(LANG[s.lang] || s.lang)} · ${esc(s.text)}</option>`).join('');
  box.innerHTML = `<p class="muted small">For measuring speech recognition with real voices. Read the sentence aloud. The clip and its text stay on this computer (not uploaded, synced or backed up). Use a speaker code, never a name, and ask each person before recording.</p>
    <p class="small" role="status">Clips so far: English ${c.en || 0} · Hindi ${c.hi || 0} · Hinglish ${c.hinglish || 0}</p>
    <label class="field">Sentence <select id="benchSentence">${opts}</select></label>
    <p class="bench-text" id="benchText" lang="hi-Latn"></p>
    <div class="row-tight">
      <label class="field">Speaker code <input id="benchSpeaker" maxlength="3" value="S01" pattern="S[0-9]{2}" aria-describedby="benchSpeakerHelp"></label>
      <label class="field">Speed <select id="benchSpeed"><option value="normal">Normal</option><option value="fast">Fast</option><option value="slow">Slow</option></select></label>
      <label class="field">Surroundings <select id="benchNoise"><option value="quiet">Quiet</option><option value="background">Background noise</option></select></label>
    </div>
    <small class="muted" id="benchSpeakerHelp">S01 to S99.</small>
    <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" id="benchRec" aria-pressed="false">● Record</button>
      <span class="small" id="benchState" role="status" aria-live="polite"></span></div>
    <div id="benchReview" class="hidden">
      <audio id="benchAudio" controls></audio>
      <label class="field">What was said (edit it if anything differed from the sentence)
        <textarea id="benchRef" rows="2" maxlength="300"></textarea></label>
      <div class="row-tight"><button type="button" class="btn btn-primary btn-sm" id="benchSave">Save clip</button>
        <button type="button" class="btn btn-ghost btn-sm" id="benchDiscard">Discard</button></div>
    </div>
    ${(data.clips || []).length ? `<details><summary class="small">Recorded clips (${data.total})</summary><ul class="vocab-list">${data.clips.slice().reverse().map((x) => `<li class="vocab-row">
      <span class="small"><b>${esc(LANG[x.lang] || x.lang)}</b> ${esc(x.reference)} <span class="muted mono">${esc(x.id)}</span></span>
      <button type="button" class="mini-btn" data-bench-del="${esc(x.id)}" aria-label="Delete clip ${esc(x.id)}">Delete</button></li>`).join('')}</ul></details>` : ''}
    <p class="muted small">Folder: <span class="mono">${esc(data.folder)}</span></p>`;
  const sel = $('#benchSentence');
  const show = () => { const s = data.sentences.find((x) => x.id === sel.value); $('#benchText').textContent = s ? s.text : ''; $('#benchText').lang = s?.lang === 'hi' ? 'hi' : s?.lang === 'hinglish' ? 'hi-Latn' : 'en'; };
  sel.addEventListener('change', () => { discard(); show(); }); show();
  $('#benchRec').addEventListener('click', toggle);
  $('#benchDiscard').addEventListener('click', discard);
  $('#benchSave').addEventListener('click', save);
  box.querySelectorAll('[data-bench-del]').forEach((b) => b.addEventListener('click', async () => {
    if (!confirm('Delete this clip (audio and text) from this computer?')) return;
    try { await api(`/voice/bench/clips/${encodeURIComponent(b.dataset.benchDel)}`, { method: 'DELETE' }); render(); }
    catch (e) { toast(`Couldn't delete: ${e.message}`, 6000); }
  }));
}

async function toggle() {
  const btn = $('#benchRec');
  if (rec.media && rec.media.state === 'recording') { rec.media.stop(); return; }
  if (voice?.listening) { $('#benchState').textContent = 'Stop listening first.'; return; }
  discard();
  try { rec.stream = await openMic(); } catch (e) { $('#benchState').textContent = typeof micErrorMessage === 'function' ? micErrorMessage(e) : e.message; return; }
  rec.chunks = [];
  rec.media = new MediaRecorder(rec.stream);
  rec.media.ondataavailable = (e) => { if (e.data.size) rec.chunks.push(e.data); };
  rec.media.onstop = () => {
    stopStream();
    btn.textContent = '● Record'; btn.setAttribute('aria-pressed', 'false');
    rec.type = (rec.media.mimeType || 'audio/webm').split(';')[0];
    rec.blob = new Blob(rec.chunks, { type: rec.type });
    if (!rec.blob.size) { $('#benchState').textContent = 'Nothing was recorded. Try again.'; return; }
    $('#benchAudio').src = URL.createObjectURL(rec.blob);
    const s = data.sentences.find((x) => x.id === $('#benchSentence').value);
    $('#benchRef').value = s ? s.text : '';
    $('#benchReview').classList.remove('hidden');
    $('#benchState').textContent = 'Listen back. If you said anything differently, change the text to exactly what you said.';
  };
  rec.media.start(250);
  btn.textContent = '■ Stop'; btn.setAttribute('aria-pressed', 'true');
  $('#benchState').textContent = 'Recording… read the sentence, then press Stop.';
  rec.timer = setTimeout(() => { if (rec.media?.state === 'recording') rec.media.stop(); }, 30000);   // a sentence never needs more
}

function discard() {
  if (rec.media && rec.media.state === 'recording') { rec.media.onstop = null; rec.media.stop(); }
  stopStream();
  rec.media = null; rec.blob = null;
  const a = $('#benchAudio'); if (a?.src) { URL.revokeObjectURL(a.src); a.removeAttribute('src'); }
  $('#benchReview')?.classList.add('hidden');
  const btn = $('#benchRec'); if (btn) { btn.textContent = '● Record'; btn.setAttribute('aria-pressed', 'false'); }
}

async function save() {
  if (!rec.blob) return;
  const form = new FormData();
  form.append('file', rec.blob, `clip${rec.type.includes('ogg') ? '.ogg' : '.webm'}`);
  form.append('sentence_id', $('#benchSentence').value);
  form.append('reference', $('#benchRef').value);
  form.append('speaker', $('#benchSpeaker').value.trim().toUpperCase());
  form.append('speed', $('#benchSpeed').value);
  form.append('noise', $('#benchNoise').value);
  try {
    await api('/voice/bench/clips', { method: 'POST', form, timeout: 30000 });
    toast('✅ Clip saved on this computer.');
    discard(); render();
  } catch (e) { $('#benchState').textContent = `Not saved: ${e.message}`; }
}
