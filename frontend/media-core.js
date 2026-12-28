/* 9.9 Multimodal 2.0: the shared media rules (port of backend/media_core.py; backend/tests/data/media_cases.json pins
   both). Pure functions, no I/O: clock, SRT and WebVTT times; reading and writing .srt / .vtt; transcript sections
   and search; citations with page or time and a check of cited times; CSV rows into a bar, line or pie chart series
   with a text summary; whether a model fits this device. Numbers are rounded half up, as in Python and Kotlin. */

export const SECTION_PAUSE = 4.0, SECTION_MIN = 60.0, SECTION_MAX = 600.0, TOPIC_WINDOW = 3, TOPIC_OVERLAP = 0.1;
export const TITLE_MAX = 60, SEARCH_LIMIT = 50, CITE_TOLERANCE = 2.0, TRANSCRIPT_MAX_SEGMENTS = 20000;
export const CSV_MAX_ROWS = 500, CHART_MAX_POINTS = 50, CHART_MAX_SERIES = 4;
export const DISK_HEADROOM_GB = 1.0, RAM_HEADROOM_GB = 2.0, RAM_COMFORT_GB = 4.0;

const STOP = new Set(`the and for are but not you your with this that from have has had was were will would can could should
there their they them then than what when where which who why how all any into out about over also just very more most
some such only own same too here hai hain kya aur bhi yeh woh nahi mein main toh`.split(/\s+/));
const WORD = /[a-z0-9ऀ-ॿ]+/g;
const TAG = /<[^>]*>|\{\\[^}]*\}/g;
const TIME = /^(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:[.,](\d{1,3}))?$/;
const CITED = /(?<![\d:])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?![\d:])/g;
const SENT = /[.?!।](?:\s|$)/;
const T_ = String.raw`(?:\d+:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?`;
const STAMP = new RegExp(String.raw`^(?:\[(${T_})\]\s*[-–—:]?\s*|(${T_})(?:\s*[-–—:]\s*|\s+|$))(.*)$`);
const DATE = /^(\d{4}([-/.]\d{1,2}([-/.]\d{1,2})?)?|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|q[1-4]( \d{4})?|\d{4} ?q[1-4])$/;
const MONTH = /^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?([ '-]?\d{2,4})?$/;
const GROUPED = /^-?(\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})+,\d{3})(\.\d+)?$/;
const PLAIN = /^-?(\d+(\.\d*)?|\.\d+)$/;

const p2 = (n) => String(n).padStart(2, '0');
const flat = (t) => String(t ?? '').split(/\s+/).filter(Boolean).join(' ');
const str = (v) => (v === null || v === undefined ? '' : String(v));

export function numText(x) {
  const v = Math.trunc(Math.abs(x) * 10 + 0.5);
  const sign = x < 0 && v ? '-' : '';
  return v % 10 === 0 ? `${sign}${Math.trunc(v / 10)}` : `${sign}${Math.trunc(v / 10)}.${v % 10}`;
}

export function words(text) { return str(text).toLowerCase().match(WORD) || []; }
const content = (text) => new Set(words(text).filter((w) => w.length >= 3 && !STOP.has(w)));

function clean(text) {
  let t = str(text).replace(TAG, '');
  for (const [a, b] of [['&nbsp;', ' '], ['&lt;', '<'], ['&gt;', '>'], ['&quot;', '"'], ['&#39;', "'"], ['&amp;', '&']]) t = t.split(a).join(b);
  return flat(t);
}

/* ---------------- times ---------------- */
export function clock(seconds) {
  const s = Math.max(0, Math.trunc(Number(seconds || 0)));
  return s >= 3600 ? `${Math.trunc(s / 3600)}:${p2(Math.trunc((s % 3600) / 60))}:${p2(s % 60)}` : `${p2(Math.trunc(s / 60))}:${p2(s % 60)}`;
}

export function subTime(seconds, vtt = false) {
  const ms = Math.max(0, Math.trunc(Number(seconds || 0) * 1000 + 0.5));
  return `${p2(Math.trunc(ms / 3600000))}:${p2(Math.trunc((ms % 3600000) / 60000))}:${p2(Math.trunc((ms % 60000) / 1000))}${vtt ? '.' : ','}${String(ms % 1000).padStart(3, '0')}`;
}

export function parseTime(text) {
  const m = TIME.exec(str(text).trim());
  if (!m) return null;
  const [, h, mi, s, frac] = m;
  if (Number(s) > 59 || (h !== undefined && Number(mi) > 59)) return null;
  const ms = Number((frac || '0').padEnd(3, '0'));
  return (Number(h || 0) * 3600 + Number(mi) * 60 + Number(s)) + ms / 1000;
}

/* ---------------- subtitles ---------------- */
export function parseSubtitles(text) {
  const t = str(text).split('\uFEFF').join('').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const out = [];
  for (const block of t.split(/\n[ \t]*\n/)) {
    const lines = block.split('\n').filter((ln) => ln.trim());
    const i = lines.findIndex((ln) => ln.includes('-->'));
    if (i < 0) continue;
    const k = lines[i].indexOf('-->');
    const start = parseTime(lines[i].slice(0, k)), end = parseTime(lines[i].slice(k + 3).trim().split(/\s+/)[0] || '');
    const body = clean(lines.slice(i + 1).join(' '));
    if (start === null || end === null || !body) continue;
    out.push({ start, end: Math.max(start, end), text: body });
  }
  return out.sort((a, b) => a.start - b.start);
}

/* A transcript from an imported .srt, .vtt or .txt: { format, timed, segments } (see media_core.parse_transcript). */
export function parseTranscript(text) {
  const t = str(text).split('﻿').join('').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  if (t.includes('-->')) {
    const subs = parseSubtitles(t);
    if (subs.length) return { format: t.trimStart().startsWith('WEBVTT') ? 'vtt' : 'srt', timed: true, segments: subs.slice(0, TRANSCRIPT_MAX_SEGMENTS) };
  }
  let timed = [];
  for (const line of t.split('\n')) {
    const ln = line.trim();
    if (!ln) continue;
    const m = STAMP.exec(ln);
    const start = m ? parseTime(m[1] || m[2]) : null;
    if (start !== null) timed.push({ start, end: start, text: clean(m[3]) });
    else if (timed.length) timed[timed.length - 1].text = `${timed[timed.length - 1].text} ${clean(ln)}`.trim();
  }
  timed = timed.filter((x) => x.text).sort((a, b) => a.start - b.start);
  if (timed.length >= 2) {
    for (let i = 0; i < timed.length - 1; i++) timed[i].end = Math.max(timed[i].start, timed[i + 1].start);
    return { format: 'timed_text', timed: true, segments: timed.slice(0, TRANSCRIPT_MAX_SEGMENTS) };
  }
  let paras = t.split(/\n[ \t]*\n/).map(clean).filter(Boolean);
  if (paras.length === 1) paras = t.split('\n').map(clean).filter(Boolean);
  return { format: 'text', timed: false, segments: paras.slice(0, TRANSCRIPT_MAX_SEGMENTS).map((c) => ({ start: 0, end: 0, text: c })) };
}

const usable = (segments) => (segments || []).filter((s) => flat(s.text));
const vttText = (t) => flat(t).split('&').join('&amp;').split('<').join('&lt;').split('>').join('&gt;');

export function toSrt(segments) {
  const blocks = usable(segments).map((s, i) => `${i + 1}\n${subTime(s.start)} --> ${subTime(s.end)}\n${flat(s.text)}`);
  return blocks.length ? blocks.join('\n\n') + '\n' : '';
}

export function toVtt(segments) {
  const blocks = usable(segments).map((s) => `${subTime(s.start, true)} --> ${subTime(s.end, true)}\n${vttText(s.text)}`);
  return 'WEBVTT\n\n' + blocks.join('\n\n') + (blocks.length ? '\n' : '');
}

/* ---------------- sections and search ---------------- */
function title(text) {
  let t = flat(text);
  const m = SENT.exec(t);
  if (m) t = t.slice(0, m.index + 1);
  if (t.length <= TITLE_MAX) return t;
  const cut = t.slice(0, TITLE_MAX - 1);
  const sp = cut.lastIndexOf(' ');
  return (sp > Math.trunc(TITLE_MAX / 2) ? cut.slice(0, sp) : cut).replace(/[ ,;:]+$/, '') + '…';
}

function overlap(a, b) {
  const wa = new Set(), wb = new Set();
  for (const s of a) for (const w of content(s.text)) wa.add(w);
  for (const s of b) for (const w of content(s.text)) wb.add(w);
  if (!wa.size || !wb.size) return 1.0;
  let both = 0;
  for (const w of wa) if (wb.has(w)) both++;
  return both / (wa.size + wb.size - both);
}

const section = (segs, a, b, why) => ({ start: segs[a].start, end: segs[b].end, first: a, last: b, title: title(segs[a].text), time: clock(segs[a].start), why });

export function sections(segments) {
  const segs = usable(segments);
  if (!segs.length) return [];
  const out = [];
  let first = 0;
  for (let i = 1; i < segs.length; i++) {
    const length = segs[i - 1].end - segs[first].start;
    if (length < SECTION_MIN) continue;
    const pause = segs[i].start - segs[i - 1].end >= SECTION_PAUSE;
    const topic = i - first >= TOPIC_WINDOW && segs.length - i >= TOPIC_WINDOW
      && overlap(segs.slice(i - TOPIC_WINDOW, i), segs.slice(i, i + TOPIC_WINDOW)) < TOPIC_OVERLAP;
    if (pause || topic || length >= SECTION_MAX) {
      out.push(section(segs, first, i - 1, pause ? 'pause' : topic ? 'topic' : 'length'));
      first = i;
    }
  }
  out.push(section(segs, first, segs.length - 1, 'end'));
  return out;
}

export function search(segments, query, limit = SEARCH_LIMIT) {
  const q = str(query).trim();
  const phrases = [...q.matchAll(/"([^"]+)"/g)].map((m) => words(m[1]).join(' ')).filter(Boolean);
  const rest = words(q.replace(/"[^"]*"/g, ' '));
  if (!phrases.length && !rest.length) return [];
  const out = [];
  for (const [i, s] of (segments || []).entries()) {
    const ws = words(s.text);
    const joined = ` ${ws.join(' ')} `;
    if (rest.every((w) => ws.includes(w)) && phrases.every((p) => joined.includes(` ${p} `))) {
      out.push({ index: i, start: s.start, time: clock(s.start), text: clean(s.text) });
      if (out.length >= limit) break;
    }
  }
  return out;
}

/* ---------------- citations ---------------- */
export function cite(source) {
  const name = str(source.name || 'Untitled').trim() || 'Untitled';
  const kind = source.kind || 'document';
  const start = source.start;
  const has = start !== null && start !== undefined;
  if (kind === 'image_text') return `${name}, image text`;
  if (kind === 'video_scene' && has) return `${name}, scene at ${clock(start)}`;
  if ((kind === 'transcript' || kind === 'video_scene') && has) return `${name}, ${clock(start)}`;
  if (source.page !== null && source.page !== undefined) return `${name}, page ${Math.trunc(Number(source.page))}`;
  return name;
}

export function citedTimes(text) {
  const out = [];
  for (const [, h, m, s] of str(text).matchAll(CITED)) {
    if (Number(s) > 59 || (h && Number(m) > 59)) continue;
    const v = Number(h || 0) * 3600 + Number(m) * 60 + Number(s);
    if (!out.includes(v)) out.push(v);
  }
  return out;
}

export function checkTimes(text, segments, tolerance = CITE_TOLERANCE) {
  const cited = citedTimes(text);
  const missing = cited.filter((t) => !(segments || []).some((s) => s.start - tolerance <= t && t <= s.end + tolerance));
  return { ok: !missing.length, cited, missing };
}

/* ---------------- charts from data ---------------- */
function countOutsideQuotes(line, d) {
  let n = 0, q = false;
  for (const c of line) { if (c === '"') q = !q; else if (c === d && !q) n++; }
  return n;
}

export function parseCsv(text, maxRows = CSV_MAX_ROWS) {
  const t = str(text).split('\uFEFF').join('').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const firstLine = t.split('\n', 1)[0];
  let delim = ',', best = -1;
  for (const d of [',', ';', '\t']) {
    const n = countOutsideQuotes(firstLine, d);
    if (n > best || (n === best && d === ',')) { best = n; delim = d; }
  }
  const rows = [];
  let row = [], cell = [], quoted = false;
  for (let i = 0; i < t.length; i++) {
    const c = t[i];
    if (quoted) {
      if (c === '"') {
        if (t[i + 1] === '"') { cell.push('"'); i++; } else quoted = false;
      } else cell.push(c);
    } else if (c === '"' && !cell.join('').trim()) { cell = []; quoted = true; }
    else if (c === delim) { row.push(cell.join('').trim()); cell = []; }
    else if (c === '\n') {
      row.push(cell.join('').trim());
      if (row.some((x) => x)) { rows.push(row); if (rows.length >= maxRows) return rows; }
      row = []; cell = [];
    } else cell.push(c);
  }
  row.push(cell.join('').trim());
  if (row.some((x) => x) && rows.length < maxRows) rows.push(row);
  return rows;
}

export function number(cell) {
  let s = str(cell).trim();
  const neg = s.startsWith('(') && s.endsWith(')');
  if (neg) s = s.slice(1, -1);
  for (const ch of ['₹', '$', '€', '£', '%', ' ', ' ']) s = s.split(ch).join('');
  if (s.toLowerCase().startsWith('rs.')) s = s.slice(3);
  if (GROUPED.test(s)) s = s.split(',').join('');
  if (!PLAIN.test(s)) return null;
  const v = Number(s);
  return neg ? -v : v;
}

/* Table rows from text read out of an image or pasted (see media_core.rows_from_lines). */
export function rowsFromLines(text, maxRows = CSV_MAX_ROWS) {
  const rows = [];
  for (const line of str(text).replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')) {
    const ln = line.trim().replace(/(\d) ,(\d)/g, '$1,$2');
    if (!ln) continue;
    let cells = ln.split(/\t| {2,}/).map((c) => c.trim()).filter(Boolean);
    if (cells.length < 2) {
      const toks = ln.split(/\s+/);
      let k = toks.length;
      while (k > 0 && number(toks[k - 1]) !== null) k--;
      if (k < toks.length) cells = (k ? [toks.slice(0, k).join(' ')] : []).concat(toks.slice(k));
      else if (!rows.length && toks.length > 1) cells = toks;
      else cells = [ln];
    }
    rows.push(cells);
    if (rows.length >= maxRows) break;
  }
  return rows;
}

/* Table rows from a workbook as Abhify reads it (see media_core.rows_from_cells). */
export function rowsFromCells(text, maxRows = CSV_MAX_ROWS) {
  const rows = []; let sheets = 0;
  for (const line of str(text).replace(/\r\n/g, '\n').split('\n')) {
    if (line.startsWith('[Sheet:')) { sheets++; if (sheets > 1) break; continue; }
    const cells = new Map();
    for (const part of line.split(' | ')) {
      const m = /^([A-Z]{1,3})\d+=([\s\S]*)$/.exec(part.trim());
      if (m) { let col = 0; for (const ch of m[1]) col = col * 26 + ch.charCodeAt(0) - 64; cells.set(col - 1, m[2].trim()); }
    }
    if (cells.size) {
      const n = Math.max(...cells.keys()) + 1;
      rows.push(Array.from({ length: n }, (_, i) => cells.get(i) ?? ''));
      if (rows.length >= maxRows) break;
    }
  }
  return rows;
}

/* Pasted text or a .txt file (see media_core.rows_from_text). */
export function rowsFromText(text, maxRows = CSV_MAX_ROWS) {
  const t = str(text);
  const lines = t.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n').filter((ln) => ln.trim());
  if (lines.length && !t.includes('\t') && !/\d/.test(lines[0])) {
    const rows = parseCsv(t, maxRows);
    if (rows.length >= 2 && rows[0].length >= 2 && rows.every((r) => r.length === rows[0].length)) return rows;
  }
  return rowsFromLines(t, maxRows);
}

export function datelike(label) {
  const s = str(label).trim().toLowerCase();
  return DATE.test(s) || MONTH.test(s);
}

export function chartSeries(rowsIn, kind = null, maxPoints = CHART_MAX_POINTS) {
  let rows = (rowsIn || []).filter((r) => r.some((c) => str(c || '').trim())).map((r) => r.map((c) => str(c).trim()));
  if (!rows.length) return { error: 'no_numbers' };
  const width = Math.max(...rows.map((r) => r.length));
  rows = rows.map((r) => [...r, ...Array(width - r.length).fill('')]);
  const header = rows.length > 1 && rows[0].slice(1).some((c) => number(c) === null && c) && rows[1].some((c) => number(c) !== null);
  const names = header ? rows[0] : Array.from({ length: width }, (_, i) => `Column ${i + 1}`);
  const data = header ? rows.slice(1) : rows;
  const numeric = (col) => {
    const cells = data.map((r) => r[col]).filter(Boolean);
    return cells.length > 0 && cells.filter((c) => number(c) !== null).length >= 0.8 * cells.length;
  };
  let labelCol = null;
  for (let c = 0; c < width; c++) if (!numeric(c)) { labelCol = c; break; }
  if (labelCol === null && width > 1 && data.filter((r) => datelike(r[0])).length >= 0.8 * data.length) labelCol = 0;
  const numCols = [];
  for (let c = 0; c < width; c++) if (c !== labelCol && numeric(c)) numCols.push(c);
  numCols.splice(CHART_MAX_SERIES);
  if (!numCols.length) return { error: 'no_numbers' };
  let kept = data.filter((r) => numCols.some((c) => number(r[c]) !== null));
  const skipped = data.length - kept.length;
  const truncated = kept.length > maxPoints;
  kept = kept.slice(0, maxPoints);
  const labels = kept.map((r, i) => (labelCol !== null ? r[labelCol] : String(i + 1)) || String(i + 1));
  const series = numCols.map((c) => ({ name: names[c] || `Column ${c + 1}`, values: kept.map((r) => number(r[c])) }));
  const dated = labels.length >= 3 && labels.filter(datelike).length >= 0.8 * labels.length;
  const pieOk = series.length === 1 && series[0].values.every((v) => (v || 0) >= 0) && series[0].values.some((v) => v);
  const k = kind === 'pie' && pieOk ? 'pie' : kind === 'bar' || kind === 'line' ? kind : dated ? 'line' : 'bar';
  const out = { kind: k, labels, series, label_name: labelCol !== null ? names[labelCol] : '', truncated, skipped };
  out.text = chartText(out);
  return out;
}

export function chartText(chart) {
  const { labels, series } = chart;
  const what = { bar: 'Bar chart', line: 'Line chart', pie: 'Pie chart' }[chart.kind];
  const names = series.map((s) => s.name).join(', ');
  const by = chart.label_name ? ` by ${chart.label_name}` : '';
  const vals = series[0].values.map((v, i) => [v, i]).filter(([v]) => v !== null);
  if (!vals.length) return `${what} of ${names}${by}: no values.`;
  let hi = vals[0], lo = vals[0];
  for (const p of vals) { if (p[0] > hi[0]) hi = p; if (p[0] < lo[0]) lo = p; }
  const n = labels.length;
  return `${what} of ${names}${by}, ${n} point${n !== 1 ? 's' : ''}: highest ${labels[hi[1]]} (${numText(hi[0])}), lowest ${labels[lo[1]]} (${numText(lo[0])}).`;
}

/* ---------------- model fit ---------------- */
export function modelFit(model, device) {
  const need = Number(model.memory_gb || 0), ram = Number(device.ram_gb || 0), vram = Number(device.vram_gb || 0);
  const disk = device.disk_free_gb;
  if (!model.installed && disk !== null && disk !== undefined) {
    const want = Number(model.download_gb || 0) + DISK_HEADROOM_GB;
    if (Number(disk) < want) {
      return { fits: false, comfortable: false, where: null, reason: `Needs ${numText(want)} GB of free disk space; this device has ${numText(Number(disk))} GB.` };
    }
  }
  if (need > 0 && vram >= need) return { fits: true, comfortable: true, where: 'gpu', reason: `Runs on the graphics card (${numText(vram)} GB).` };
  if (ram >= need + RAM_HEADROOM_GB) {
    const comfy = ram >= need + RAM_COMFORT_GB;
    return { fits: true, comfortable: comfy, where: 'cpu', reason: `Runs in memory (${numText(ram)} GB)${comfy ? '' : '; other apps may slow down while it runs'}.` };
  }
  return { fits: false, comfortable: false, where: null, reason: `Needs about ${numText(need + RAM_HEADROOM_GB)} GB of memory; this device has ${numText(ram)} GB.` };
}

export function bestFit(models, device) {
  const fits = (models || []).map((m) => [m, modelFit(m, device)]);
  for (const want of ['comfortable', 'fits']) for (const [m, f] of fits) if (f[want]) return m.name ?? null;
  return null;
}
