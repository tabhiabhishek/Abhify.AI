/* 8.9: frontend/app-guide.js against backend/tests/data/guide_cases.json (Python reference). Usage: node guide_harness.js <data dir> [frontend dir]. */
'use strict';
const fs = require('fs'); const path = require('path'); const os = require('os'); const { pathToFileURL } = require('url');
const [dataDir, frontArg] = process.argv.slice(2);
const FRONT = frontArg || path.resolve(__dirname, '..', '..', '..', 'frontend');
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'guide_cases.json'), 'utf8'));
let passed = 0; const failed = [];
const check = (n, g, w) => { if (JSON.stringify(g) === JSON.stringify(w)) passed++; else failed.push({ name: n, got: JSON.stringify(g).slice(0, 300), want: JSON.stringify(w).slice(0, 300) }); };
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-89g-'));
  let g;
  try { fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}'); fs.copyFileSync(path.join(FRONT, 'app-guide.js'), path.join(tmp, 'app-guide.js'));
    g = await import(pathToFileURL(path.join(tmp, 'app-guide.js')).href); } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  const S = g.parse(fs.readFileSync(path.join(FRONT, 'app-guide.md'), 'utf8'));
  for (const c of C.questions) check(`q: ${c.q}`, g.match(c.q, S).map((s) => s.title), c.want);
  for (const c of C.block) check(`block: ${c.q}`, g.block(c.q, S), c.want);
  console.log(JSON.stringify({ passed, failed }));
})();
