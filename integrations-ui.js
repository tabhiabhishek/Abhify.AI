/* 10.0 dev.4 (approved plan 2.5, D8): Integrations. Every outside connection, whether it is on, when it was last used,
   what leaves the device, the Privacy Center switches that gate it, and how to turn it off (with the feature's own existing
   setting), plus an activity log without content. No new connections and no plugins.
   - Windows app: /integrations and /integrations/activity;
   - Web app: the connections the Web app has (connectors.json); it makes no other outside requests.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, stateHtml, PLATFORM, LAUNCH, PAGES, pageKey). */
const web = () => PLATFORM === 'web';
const STATE = { on: 'On', off: 'Off', when_used: 'Only when you use it', not_set_up: 'Not set up' };
const RISK = { read: 'Reads public information', online: 'Sends your words online', sync: 'Syncs your data' };
let bound = false, DATA = null;

/** One connection's card (pure; tested). */
export function cardHtml(c) {
  const when = c.last_used ? new Date(c.last_used * 1000).toLocaleString() : 'not used yet';
  return `<div class="card" data-cid="${esc(c.id)}"><div class="card-head"><h3 class="set-h">${esc(c.label)}</h3><span class="chip">${esc(STATE[c.state] || c.state)}</span></div>
    <p class="small">${esc(RISK[c.risk] || c.risk)} · last used: ${esc(when)}</p>
    <p class="small"><b>What leaves the device:</b> ${esc(c.data_out)}</p>
    <p class="muted small">Goes to: ${esc([...(c.hosts || []), ...(c.dynamic ? [c.dynamic] : [])].join(', ') || '—')}${(c.cells || []).length ? ` · Privacy Center switch: ${esc(c.cells.join(', '))}` : ''}</p>
    <p class="muted small">To stop it: ${esc(c.disconnect)}</p>
    <div class="row-tight">${c.open ? '<button type="button" class="btn btn-ghost btn-sm" data-intg="open">Open its settings</button>' : ''}${c.off && c.state === 'on' ? `<button type="button" class="btn btn-ghost btn-sm" data-intg="off">${esc(c.off.label)}</button>` : ''}</div></div>`;
}

export function activityHtml(rows) {
  if (!rows.length) return '<p class="muted small">Nothing recorded yet.</p>';
  return `<table class="chart-table"><thead><tr><th>When</th><th>What</th><th>Where</th><th>Result</th></tr></thead><tbody>${rows.slice(0, 100).map((r) =>
    `<tr><td>${esc(new Date(r.ts * 1000).toLocaleString())}</td><td>${esc(r.kind)}: ${esc(r.what)}</td><td>${esc(r.where)}</td><td>${esc(r.result)}</td></tr>`).join('')}</tbody></table>`;
}

async function webData() {
  const reg = await (await fetch('./connectors.json')).json();
  return { items: reg.connectors.filter((c) => c.platforms.includes('web')).map((c) => ({ ...c, state: 'when_used', last_used: null, open: c.id === 'news_feeds' ? 'news' : null, off: null })) };
}

async function render() {
  const box = $('#intgList'), log = $('#intgLog');
  box.innerHTML = stateHtml('loading', 'Loading connections…', '', true);
  try {
    DATA = web() ? await webData() : await api('/integrations');
    box.innerHTML = DATA.items.map(cardHtml).join('');
    if (web()) log.innerHTML = '<p class="muted small">The Web app keeps no outside-request log: besides this site and the model files, it only reads public news feeds when you open News.</p>';
    else log.innerHTML = activityHtml((await api('/integrations/activity')).items || []);
  } catch (e) { box.innerHTML = stateHtml('error', "Couldn't load the connections", e.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e.message); }
}

async function act(e) {
  const b = e.target.closest('[data-intg]'), card = e.target.closest('[data-cid]'); if (!b || !card || !DATA) return;
  const c = DATA.items.find((x) => x.id === card.dataset.cid); if (!c) return;
  if (b.dataset.intg === 'open') {
    const d = (PAGES || []).find((x) => x.id === c.open), key = d && pageKey(d);
    closeSheet('intgSheet'); if (key && LAUNCH[key]) LAUNCH[key](); return;
  }
  if (!confirm(`${c.off.label}?`)) return;
  try { await api(c.off.path, { method: c.off.method, body: c.off.body || undefined }); toast('Done. You can turn it on again in its settings.'); render(); } catch (err) { toast(err.message); }
}

export function openIntegrations() {
  if (!bound) {
    bound = true;
    $('#intgClose').addEventListener('click', () => closeSheet('intgSheet'));
    $('#intgList').addEventListener('click', act);
  }
  closePages(); openSheet('intgSheet');
  render();
}
