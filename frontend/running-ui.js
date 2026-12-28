/* 10.0 dev.2: Running now (approved plan 2.1; roadmap 7.7 "agents are inspectable and cancellable"). One list of
   everything working in the background, each with Cancel and Open:
   - Windows app: /running (AI tasks, agent workflows, Knowledge indexing, model downloads, setup, an update download);
   - Web app: this browser's active agent workflows.
   Refreshes every 3 s while open. Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, stateHtml,
   PLATFORM, LAUNCH). */
const web = () => PLATFORM === 'web';
const KIND = { task: 'AI task', workflow: 'Agent workflow', indexing: 'Knowledge', download: 'Download', setup: 'Setup', update: 'App update' };
const STATUS = { running: 'running', paused: 'paused', waiting_approval: 'waiting for your answer', downloading: 'downloading', indexing: 'indexing', reading: 'reading' };
let timer = null, bound = false, DEST = null, last = [];

async function destinations() {
  if (!DEST) { try { DEST = (await (await fetch('./destinations.json')).json()).destinations; } catch { DEST = []; } }
  return DEST;
}

/** The list (pure shape, tested): newest work first is not needed, waiting-for-you first is. */
export function order(items) {
  const rank = (i) => (i.status === 'waiting_approval' ? 0 : i.status === 'running' || i.status === 'downloading' ? 1 : 2);
  return [...items].sort((a, b) => rank(a) - rank(b) || String(a.title).localeCompare(String(b.title)));
}

export function rowHtml(i) {
  const pct = typeof i.progress === 'number' ? Math.max(0, Math.min(100, Math.round(i.progress))) : null;
  return `<div class="list-item" data-rk="${esc(i.kind)}" data-rid="${esc(i.id)}"><div class="text"><b>${esc(i.title)}</b>
    <div class="meta">${esc(KIND[i.kind] || i.kind)} · ${esc(STATUS[i.status] || String(i.status || '').replace(/_/g, ' '))}${pct !== null ? ` · ${pct}%` : ''}</div>
    ${pct !== null ? `<div class="meter" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" aria-label="${esc(i.title)}"><i style="width:${pct}%"></i></div>` : ''}</div>
    <span class="actions">${i.open ? '<button type="button" class="btn btn-ghost btn-sm" data-run="open">Open</button>' : ''}${i.cancel ? '<button type="button" class="btn btn-ghost btn-sm" data-run="cancel">Cancel</button>' : '<span class="muted small">finishes by itself</span>'}</span></div>`;
}

async function load() {
  if (web()) return (await import('./workspace-ui.js')).runningNow();
  return (await api('/running')).items || [];
}

async function render() {
  const box = $('#runningList'); if (!box) return;
  try {
    last = order(await load());
    box.innerHTML = last.length ? last.map(rowHtml).join('') : '<p class="muted small">Nothing is running in the background right now.</p>';
  } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load what is running", e.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e.message); }
}

async function act(e) {
  const b = e.target.closest('[data-run]'), row = e.target.closest('[data-rid]'); if (!b || !row) return;
  const item = last.find((x) => x.kind === row.dataset.rk && x.id === row.dataset.rid); if (!item) return;
  if (b.dataset.run === 'open') {
    const d = (await destinations()).find((x) => x.id === item.open), key = d && (web() ? d.web : d.windows);
    closeSheet('runningSheet'); if (key && LAUNCH[key]) LAUNCH[key](); return;
  }
  if (!confirm(`Cancel "${item.title}"? Work done so far is kept where the feature keeps it.`)) return;
  b.disabled = true;
  try {
    if (web()) await (await import('./workspace-ui.js')).cancelWorkflow(item.id);
    else await api(item.cancel.path, { method: item.cancel.method || 'POST', body: item.cancel.body });
    toast('Cancelling…');
  } catch (err) { toast(err.message); }
  render();
}

export function openRunning() {
  if (!bound) {
    bound = true;
    $('#runningClose').addEventListener('click', () => closeSheet('runningSheet'));
    $('#runningList').addEventListener('click', act);
  }
  closePages(); openSheet('runningSheet');
  $('#runningIntro').textContent = web()
    ? 'Agent workflows working in this browser. Each can be cancelled; nothing else runs in the background in the Web app.'
    : 'Everything working in the background on this computer: AI tasks, agents, indexing, downloads, setup and updates. Cancel stops it; work done so far is kept.';
  render();
  clearInterval(timer);
  timer = setInterval(() => { if ($('#runningSheet').classList.contains('hidden')) { clearInterval(timer); timer = null; } else render(); }, 3000);
}
