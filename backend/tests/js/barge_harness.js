/* 8.11: frontend/voice-core.js against backend/tests/data/barge_cases.json (the Python reference's output).
   Usage: node barge_harness.js <data dir> <frontend dir>. Prints {"passed", "failed"}. */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const [dataDir, front] = process.argv.slice(2);
const C = JSON.parse(fs.readFileSync(path.join(dataDir, 'barge_cases.json'), 'utf8'));
(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'abhify-811-'));
  let passed = 0; const failed = [];
  try {
    fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
    fs.copyFileSync(path.join(front, 'voice-core.js'), path.join(tmp, 'voice-core.js'));
    const m = await import(pathToFileURL(path.join(tmp, 'voice-core.js')).href);
    const p = C.params;
    if (m.BARGE.minLevel !== p.min_level || m.BARGE.factor !== p.factor || m.BARGE.minMs !== p.min_ms || m.BARGE.calibMs !== p.calib_ms
        || m.BARGE.gapMs !== p.gap_ms || m.BARGE.floorCap !== p.floor_cap) failed.push({ name: 'params', got: m.BARGE, want: p });
    for (const c of C.cases) {
      const b = m.makeBargeIn();
      const got = c.levels.map((lv, i) => b.feed(lv, i * p.step_ms));
      if (JSON.stringify(got) === JSON.stringify(c.expect)) passed++; else failed.push({ name: c.name, got, want: c.expect });
    }
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
  console.log(JSON.stringify({ passed, failed }));
})();
