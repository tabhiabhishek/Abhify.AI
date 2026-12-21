/* 9.2 Phase 3: frontend/os-core.js graph() against backend/tests/data/graph_cases.json (the Python reference's output).
   Usage: node graph_harness.js <data dir> <frontend dir>. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, FRONT] = process.argv.slice(2);
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'graph_cases.json'), 'utf8'));
let passed = 0; const failed = [];
const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((key) => [key, x[key]])) : x));
function check(name, got, want) { if (canon(got) === canon(want)) passed++; else failed.push({ name, got: canon(got).slice(0, 1500), want: canon(want).slice(0, 1500) }); }
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-92-'));
  let o;
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    for (const f of ['os-core.js', 'actions-core.js', 'hub-core.js', 'ics-core.js', 'focus-core.js', 'skills-core.js', 'study-core.js']) {
      if (fs.existsSync(path.join(FRONT, f))) fs.copyFileSync(path.join(FRONT, f), path.join(tmp, f));
    }
    o = await import(pathToFileURL(path.join(tmp, 'os-core.js')).href);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  for (const c of C.graph) {
    check(`graph: ${c.name}`, o.graph(c.items, c.corrections ?? null, { q: c.q ?? '', kinds: c.kinds ?? null, since: c.since ?? null, until: c.until ?? null,
      focus: c.focus ?? null, limit: c.limit ?? o.GRAPH_MAX }), c.want);
  }
  for (const c of C.pair_key) check(`pairKey ${c.a} ${c.b}`, o.pairKey(c.a, c.b), c.want);
  console.log(JSON.stringify({ passed, failed }));
})();
