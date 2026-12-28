/* 9.9 dev.5: "Chart this" (Windows and Web). A table (a CSV, TSV, text or, on Windows, Excel file; pasted text; or text
   read from an image) becomes a bar, line or pie chart with the shared chart rule (media-core.js chartSeries), drawn
   here as SVG on this device. Nothing is stored or sent anywhere; no model is used.
   Drawing rules: one y-axis from zero, thin marks with a 2px surface gap, 2px lines with 8px markers, a recessive grid,
   colours from the --chart-* tokens in a fixed order (validated for colour-blind separation on both themes), text in
   text colours, a legend for 2+ series, a hover title on every mark, and the summary sentence plus a table view.
   Uses app.js globals ($, esc, api, toast, openSheet, closeSheet, closePages, PLATFORM, newChat, switchTab). */
import * as mc from './media-core.js';

const W = 640, H = 300, PAD = { l: 52, r: 12, t: 14, b: 46 }, PIE_MAX = 7;
const web = () => PLATFORM === 'web';
const fmt = (v) => (v === null || v === undefined ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }));
const x1 = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const short = (s, n = 12) => { const t = String(s ?? ''); return t.length > n ? `${t.slice(0, n - 1)}…` : t; };

/** A "nice" step (1, 2 or 5 x 10^n) for about [n] intervals over [span]. */
export function niceStep(span, n = 4) {
  if (!(span > 0)) return 1;
  const raw = span / n, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}

/** Pie slices: the largest PIE_MAX labels in table order, the rest folded into "Other" (8th, grey). */
export function pieSlices(chart) {
  const vals = chart.labels.map((l, i) => ({ label: l, value: chart.series[0].values[i] || 0, i })).filter((s) => s.value > 0);
  if (vals.length <= PIE_MAX + 1) return vals.map((s, k) => ({ ...s, slot: k + 1 }));
  const keep = new Set([...vals].sort((a, b) => b.value - a.value).slice(0, PIE_MAX).map((s) => s.i));
  const main = vals.filter((s) => keep.has(s.i)).map((s, k) => ({ ...s, slot: k + 1 }));
  const rest = vals.filter((s) => !keep.has(s.i));
  return [...main, { label: `Other (${rest.length})`, value: rest.reduce((a, s) => a + s.value, 0), i: -1, slot: 8 }];
}

/** The chart as an SVG string (pure; tested). */
export function chartSvg(chart) {
  const aria = x1(chart.text);
  if (chart.kind === 'pie') {
    const sl = pieSlices(chart), total = sl.reduce((a, s) => a + s.value, 0) || 1, cx = W / 2, cy = H / 2, r = 120;
    let a0 = -Math.PI / 2;
    const parts = sl.map((s) => {
      const a1 = a0 + (s.value / total) * Math.PI * 2, large = a1 - a0 > Math.PI ? 1 : 0;
      const p = (a) => `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
      const d = sl.length === 1 ? `M${cx - r},${cy}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0` : `M${cx},${cy}L${p(a0)}A${r},${r} 0 ${large},1 ${p(a1)}Z`;
      const pct = (s.value / total) * 100;
      a0 = a1;                                                       // values and percentages are in the legend (readable on every slice colour)
      return `<path class="slice hit s${s.slot}" d="${d}" tabindex="0"><title>${x1(s.label)}: ${fmt(s.value)} (${pct.toFixed(1)}%)</title></path>`;
    });
    return `<svg class="chart-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${aria}">${parts.join('')}</svg>`;
  }
  const n = chart.labels.length, S = chart.series;
  const all = S.flatMap((s) => s.values).filter((v) => v !== null);
  let lo = Math.min(0, ...all), hi = Math.max(0, ...all);
  if (lo === hi) hi = lo + 1;
  const step = niceStep(hi - lo); lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
  const pw = W - PAD.l - PAD.r, ph = H - PAD.t - PAD.b;
  const y = (v) => PAD.t + ph - ((v - lo) / (hi - lo)) * ph, gw = pw / Math.max(1, n);
  const out = [];
  for (let v = lo; v <= hi + step / 2; v += step) {
    out.push(`<line class="grid" x1="${PAD.l}" x2="${W - PAD.r}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/><text class="axis" x="${PAD.l - 6}" y="${y(v).toFixed(1)}" text-anchor="end" dominant-baseline="middle">${x1(fmt(Number(v.toPrecision(12))))}</text>`);
  }
  const every = Math.ceil(n / 12), tilt = n > 6;
  chart.labels.forEach((l, i) => {
    if (i % every) return;
    const cx = PAD.l + gw * (i + 0.5), ty = H - PAD.b + 14;
    out.push(`<text class="axis" x="${cx.toFixed(1)}" y="${ty}" text-anchor="${tilt ? 'end' : 'middle'}"${tilt ? ` transform="rotate(-30 ${cx.toFixed(1)} ${ty})"` : ''}>${x1(short(l))}</text>`);
  });
  if (chart.kind === 'line') {
    S.forEach((s, k) => {
      let seg = [];
      const flush = () => { if (seg.length > 1) out.push(`<polyline class="s${k + 1}" style="fill:none" points="${seg.join(' ')}"/>`); seg = []; };
      s.values.forEach((v, i) => { if (v === null) flush(); else seg.push(`${(PAD.l + gw * (i + 0.5)).toFixed(1)},${y(v).toFixed(1)}`); });
      flush();
      s.values.forEach((v, i) => { if (v !== null) out.push(`<circle class="pt hit s${k + 1}" cx="${(PAD.l + gw * (i + 0.5)).toFixed(1)}" cy="${y(v).toFixed(1)}" r="4" tabindex="0"><title>${x1(chart.labels[i])} · ${x1(s.name)}: ${fmt(v)}</title></circle>`); });
    });
  } else {
    const inner = gw * 0.72, bw = Math.max(2, inner / S.length - 2), y0 = y(0);
    S.forEach((s, k) => s.values.forEach((v, i) => {
      if (v === null) return;
      const bx = PAD.l + gw * i + (gw - inner) / 2 + k * (bw + 2), top = Math.min(y(v), y0), h = Math.max(1, Math.abs(y(v) - y0));
      out.push(`<rect class="cbar hit s${k + 1}" x="${bx.toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="2" tabindex="0"><title>${x1(chart.labels[i])} · ${x1(s.name)}: ${fmt(v)}</title></rect>`);
    }));
    out.push(`<line class="grid" style="stroke:var(--muted)" x1="${PAD.l}" x2="${W - PAD.r}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/>`);
  }
  return `<svg class="chart-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${aria}">${out.join('')}</svg>`;
}

/** Legend (2+ series, or a pie's slices) and the table view. */
export function legendHtml(chart) {
  if (chart.kind === 'pie') {
    const sl = pieSlices(chart), total = sl.reduce((a, s) => a + s.value, 0) || 1;
    return `<ul class="chart-legend">${sl.map((s) => `<li><i style="background:var(--chart-${s.slot === 8 ? 'other' : s.slot})"></i>${x1(s.label)} · ${fmt(s.value)} (${((s.value / total) * 100).toFixed(1)}%)</li>`).join('')}</ul>`;
  }
  if (chart.series.length < 2) return '';
  return `<ul class="chart-legend">${chart.series.map((s, k) => `<li><i style="background:var(--chart-${k + 1})"></i>${x1(s.name)}</li>`).join('')}</ul>`;
}
export function tableHtml(chart) {
  return `<table class="chart-table"><thead><tr><th>${x1(chart.label_name || 'Label')}</th>${chart.series.map((s) => `<th class="num">${x1(s.name)}</th>`).join('')}</tr></thead>
    <tbody>${chart.labels.map((l, i) => `<tr><td>${x1(l)}</td>${chart.series.map((s) => `<td class="num">${x1(fmt(s.values[i]))}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}

/* ---------- the page ---------- */
const st = { rows: null, name: '', kind: null, chart: null };
let bound = false;

/** Opens "Chart this", optionally with text (pasted or read from an image) already in it. */
export function openChart(opts = {}) {
  if (!bound) bind();
  closePages(); openSheet('chartSheet');
  $('#chartFile').accept = web() ? '.csv,.tsv,.txt,text/csv,text/plain' : '.csv,.tsv,.txt,.xlsx,text/csv,text/plain';
  $('#chartFileHint').textContent = web() ? 'CSV, TSV or text (Excel files need the Windows app; save the sheet as CSV here).' : 'CSV, TSV, text or Excel (.xlsx; the first sheet).';
  if (opts.text) { $('#chartPaste').value = opts.text; useRows(mc.rowsFromText(opts.text), opts.name || 'Text read from an image'); }
}

function useRows(rows, name) { st.rows = rows; st.name = name; draw(); }

function draw() {
  const box = $('#chartOut');
  if (!st.rows?.length) { box.innerHTML = '<p class="muted small">No table yet.</p>'; return; }
  const c = mc.chartSeries(st.rows, st.kind);
  if (!c || c.error) { st.chart = null; box.innerHTML = stateHtml('error', 'No numbers to chart', 'The table needs at least one column of numbers, for example "Month, Sales" with a number on each row.'); return; }
  st.chart = c;
  const note = [c.truncated ? `Only the first ${mc.CHART_MAX_POINTS} rows are drawn.` : '', c.skipped ? `${c.skipped} row${c.skipped === 1 ? '' : 's'} without numbers left out.` : '',
    st.kind === 'pie' && c.kind !== 'pie' ? 'A pie needs one column of numbers with no negative values, so a bar chart is shown.' : ''].filter(Boolean).join(' ');
  box.innerHTML = `<figure class="chart-fig"><figcaption class="small"><b>${esc(st.name)}</b></figcaption>${chartSvg(c)}${legendHtml(c)}</figure>
    <p class="small">${esc(c.text)}</p>${note ? `<p class="muted small">${esc(note)}</p>` : ''}
    <div class="row-tight"><button type="button" class="btn btn-ghost btn-sm" data-ch="table">Show the table</button><button type="button" class="btn btn-ghost btn-sm" data-ch="copy">Copy the summary</button>
      <button type="button" class="btn btn-ghost btn-sm" data-ch="svg">Download .svg</button><button type="button" class="btn btn-ghost btn-sm" data-ch="ask">Ask about it in chat</button></div>
    <div id="chartTable" class="hidden">${tableHtml(c)}</div>`;
}

async function readFile(file) {
  if (!file) return;
  try {
    if (/\.xlsx$/i.test(file.name)) {
      if (web()) { toast('Excel files need the Windows app. Save the sheet as CSV and choose that.'); return; }
      const form = new FormData(); form.append('file', file, file.name);
      const r = await api('/media/chart', { method: 'POST', form, timeout: 60000 });
      useRows(r.rows, r.sheet ? `${r.name} · ${r.sheet}` : r.name); return;
    }
    if (file.size > 10 * 1024 * 1024) { toast('The file is larger than 10 MB.'); return; }
    const text = await file.text();
    useRows(/\.(csv|tsv)$/i.test(file.name) ? mc.parseCsv(text) : mc.rowsFromText(text), file.name);
  } catch (e) { toast(e.message === 'offline' ? 'This needs the Abhify.AI app running on this computer.' : e.message); }
}

function act(e) {
  const b = e.target.closest('[data-ch]'); if (!b) return;
  const a = b.dataset.ch, c = st.chart;
  if (a === 'kind') { $$('#chartKinds .chip').forEach((x) => x.classList.toggle('active', x === b)); st.kind = b.dataset.kind || null; draw(); return; }
  if (!c) return;
  if (a === 'table') { $('#chartTable').classList.toggle('hidden'); b.textContent = $('#chartTable').classList.contains('hidden') ? 'Show the table' : 'Hide the table'; }
  if (a === 'copy') { navigator.clipboard?.writeText(c.text); toast('Copied'); }
  if (a === 'svg') {
    const css = getComputedStyle(document.documentElement), svg = chartSvg(c).replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ')
      .replace(/class="([^"]*\bs(\d)\b[^"]*)"/g, (m, cls, k) => `${m} fill="${css.getPropertyValue(`--chart-${k === '8' ? 'other' : k}`).trim()}" stroke="${css.getPropertyValue(`--chart-${k === '8' ? 'other' : k}`).trim()}"`);
    const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }));
    Object.assign(document.createElement('a'), { href: url, download: `${st.name.replace(/[\\/:*?"<>|]+/g, ' ').slice(0, 60) || 'chart'}.svg` }).click(); setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
  if (a === 'ask') {
    closeSheet('chartSheet'); newChat(); switchTab('chat');
    const rows = [c.label_name || 'Label', ...c.series.map((s) => s.name)].join(', ') + '\n' + c.labels.map((l, i) => [l, ...c.series.map((s) => s.values[i] ?? '')].join(', ')).join('\n');
    const box = $('#chatText'); box.value = `What stands out in this table? Point out trends, the highest and lowest values and anything unusual.\n\n${rows.slice(0, 8000)}`;
    box.dispatchEvent(new Event('input')); box.focus();
  }
}

function bind() {
  bound = true;
  $('#chartClose').addEventListener('click', () => closeSheet('chartSheet'));
  $('#chartSheet').addEventListener('click', act);
  $('#chartFile').addEventListener('change', (e) => { readFile(e.target.files[0]); e.target.value = ''; });
  $('#chartUse').addEventListener('click', () => { const t = $('#chartPaste').value; if (!t.trim()) { toast('Paste a table first.'); return; } useRows(mc.rowsFromText(t), 'Pasted table'); });
}
