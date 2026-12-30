/* 10.2 (P5): the Performance Center (Windows and Web). Drawn when it opens and on Refresh only; the computer's live CPU,
   memory and GPU tiles (Windows) keep their own 3-second sample in app.js (samplePerf), as before.
   Everything shown is measured on this device: by this app (start-up, page switches, Home and Study loading, the
   response time of the requests this window made to the app on this computer), by the browser (page load, files, memory
   where the browser offers it), and on Windows by the computer (server start-up and memory, data folder, GPU).
   Nothing is sent anywhere; the history lives in this app's storage on this device and can be cleared here.
   Uses the app's globals: $, esc, api, store, state, PLATFORM, toast, PERF (app.js). */
import { HISTORY_KEY, KINDS, cleanHistory, summarize, switchesByTab, apiSummary, fmtMs, fmtAge, navTiming, resourceSummary } from './perf-core.js';

const NA = 'Not available';
const TAB_NAMES = { home: 'Home', chat: 'Chat', study: 'Study', news: 'News', more: 'More', interview: 'Question Bank', mcq: 'MCQs' };
const desktop = () => PLATFORM !== 'web' && state.engine !== 'device' && state.apiBase !== null && !state.remote;

function history() {
  window.perfFlush?.();
  return cleanHistory(window.PERF?.buf ?? store.json(HISTORY_KEY, []));
}

const tile = (label, value, sub = '', title = '') => `<div class="perf-tile"${title ? ` title="${esc(title)}"` : ''}><span class="k">${esc(label)}</span>
  <b>${esc(value)}</b><small class="muted">${esc(sub)}</small></div>`;

function appTiles(h) {
  const st = summarize(h, 'startup'), sw = summarize(h, 'switch'), ho = summarize(h, 'home'), sy = summarize(h, 'study');
  const sub = (s, unit = 'measured') => (s.count ? `median of ${s.count} ${unit} · last ${fmtMs(s.last)}` : 'no measurement yet');
  return tile('App start-up', st.count ? fmtMs(st.last) : NA, st.count ? `this time · median ${fmtMs(st.median)} over ${st.count} starts` : 'measured when the app opens',
    'From opening the window until Home has loaded its cards')
    + tile('Page switch', sw.count ? fmtMs(sw.median) : NA, sub(sw, 'switches'), 'From a tap on a page until it is drawn (the 0.12 s fade is extra)')
    + tile('Home loading', ho.count ? fmtMs(ho.median) : NA, sub(ho, 'loads'), 'Home fetching and drawing its cards')
    + tile('Study loading', sy.count ? fmtMs(sy.median) : NA, sub(sy, 'refreshes'), 'Study refreshing a page in the background when you come back');
}

function apiList() {
  const rows = apiSummary(Object.fromEntries(window.PERF?.api || []), 8);
  if (!rows.length) return `<div class="muted small">${desktop() ? 'No requests measured in this window yet.' : 'Not available: the Web app answers from this browser and makes no requests to an app on a computer.'}</div>`;
  return rows.map((r) => `<div class="list-item"><div class="text"><b>${esc(r.path)}</b>
    <div class="meta">median ${fmtMs(r.median)} · slowest 10 % ${fmtMs(r.p90)} · last ${fmtMs(r.last)} · ${r.count} request${r.count === 1 ? '' : 's'}</div></div></div>`).join('');
}

function browserTiles() {
  const nav = navTiming(performance.getEntriesByType?.('navigation')?.[0]);
  const res = resourceSummary(performance.getEntriesByType?.('resource') || []);
  const mem = performance.memory;                                  // Chromium only; other browsers don't expose it
  return tile('Page loaded', nav?.load_ms ? fmtMs(nav.load_ms) : NA, nav?.dom_ms ? `document ready after ${fmtMs(nav.dom_ms)}` : 'from the browser\'s own timing')
    + tile('Files loaded', String(res.count), res.transferred_kb ? `${res.transferred_kb} KB transferred (cached files count 0)` : 'from this device\'s cache or memory',
      res.slowest ? `Slowest: ${res.slowest.name}, ${res.slowest.ms} ms` : '')
    + tile('Page memory', mem?.usedJSHeapSize ? `${Math.round(mem.usedJSHeapSize / 1048576)} MB` : NA,
      mem?.usedJSHeapSize ? `of ${Math.round(mem.jsHeapSizeLimit / 1048576)} MB allowed (JavaScript)` : 'this browser doesn\'t report it');
}

async function computerTiles(fresh) {
  if (!desktop()) return '';
  let p;
  try { p = await api(`/system/perf-center${fresh ? '?fresh=1' : ''}`, { timeout: 15000 }); } catch (e) { return `<p class="small err">${esc(e.message)}</p>`; }
  const age = p.hardware_age_s < 5 ? 'checked just now' : `checked ${Math.round(p.hardware_age_s)} s ago`;
  return tile('Server start-up', Number.isFinite(p.server_ready_seconds) ? `${p.server_ready_seconds} s` : NA, 'from starting Abhify.AI until it was ready')
    + tile('App memory', `${p.server_memory_mb} MB`, 'the Abhify.AI server process, now')
    + tile('Data folder', p.data_used_mb == null ? NA : `${p.data_used_mb} MB`, `${p.data_free_gb == null ? '?' : p.data_free_gb} GB free · ${age}`)
    + tile('GPU found', p.gpus.length ? p.gpus.map((g) => g.name).join(', ') : 'none', `${p.gpus.length ? `${p.gpus[0].vram_gb} GB memory · ` : 'NVIDIA only (nvidia-smi) · '}${age}`);
}

function historyHtml(h) {
  if (!h.length) return '<div class="muted small">No measurements kept yet.</div>';
  const kinds = Object.keys(KINDS).filter((k) => h.some((e) => e.k === k));
  const fmt = (k, v) => (k === 'model' ? `${v} tokens/s` : fmtMs(v));
  const rows = kinds.map((k) => {
    const s = summarize(h, k);
    return `<div class="list-item"><div class="text"><b>${esc(KINDS[k])}</b>
      <div class="meta">${s.count} kept · median ${fmt(k, s.median)} · last ${fmt(k, s.last)} (${fmtAge(s.lastAt)}) · since ${fmtAge(s.firstAt)}</div></div></div>`;
  }).join('');
  const tabs = switchesByTab(h).map((r) => `${esc(TAB_NAMES[r.tab] || r.tab)} ${fmtMs(r.median)}`).join(' · ');
  const models = h.filter((e) => e.k === 'model').slice(-5).reverse().map((e) => `<li>${esc(e.x?.model || 'model')} · ${e.v} tokens/s · first words after ${e.x?.ttft_s ?? '–'} s · ${e.x?.total_s ?? '–'} s in all <span class="muted">(${esc(fmtAge(e.t))})</span></li>`).join('');
  return rows + (tabs ? `<p class="muted small">Page switch by page (median): ${tabs}</p>` : '')
    + (models ? `<b class="small">Recent answers</b><ul class="list small">${models}</ul>` : '');
}

let busy = false;
/** Draws the parts that aren't sampled live. [fresh] asks the computer to measure its hardware again now. */
export async function renderPerfCenter(fresh = false) {
  if (busy) return; busy = true;
  try {
    const h = history();
    const on = desktop();
    document.querySelectorAll('#perfSheet [data-perf-desktop]').forEach((x) => x.classList.toggle('hidden', !on));
    $('#perfIntro').textContent = on
      ? 'Measured on this computer and in this window. The computer\'s CPU, memory and GPU are sampled every 3 seconds while this page is open; the rest when it opens or on Refresh. Nothing is sent anywhere.'
      : 'Measured in this browser on this device. A browser can\'t see the computer\'s CPU, GPU or the AI model\'s memory, so those aren\'t shown here. Nothing is sent anywhere.';
    $('#perfApp').innerHTML = appTiles(h);
    $('#perfApi').innerHTML = apiList();
    $('#perfBrowser').innerHTML = browserTiles();
    $('#perfHistory').innerHTML = historyHtml(h);
    const model = state.chatModel || state.models?.def;
    $('#perfActive').textContent = on ? (model ? `Active chat model: ${model}` : 'No chat model chosen yet.') : '';
    if (on) $('#perfComputer').innerHTML = await computerTiles(fresh);
    $('#perfWhen').textContent = `Updated ${new Date().toLocaleTimeString()}`;
  } finally { busy = false; }
}

export function wirePerfCenter() {
  $('#perfRefresh')?.addEventListener('click', () => renderPerfCenter(true));
  $('#perfHistClear')?.addEventListener('click', () => {
    if (!confirm('Clear the measurements kept by the Performance Center on this device? (The speed by model below is separate.)')) return;
    window.perfClear?.(); renderPerfCenter(); toast('Measurement history cleared');
  });
}
