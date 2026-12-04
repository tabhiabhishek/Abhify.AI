/* 8.13: the interruption pre-roll ring and the WAV encoder from frontend/app.js, in Node. -> JSON for test_ui_813.py */
'use strict';
const fs = require('fs');
const vm = require('vm');

const src = fs.readFileSync(process.argv[2], 'utf8');
function extract(name) {
  const start = src.indexOf(`\nfunction ${name}(`);
  if (start < 0) throw new Error(`missing function ${name}`);
  let i = src.indexOf('{', src.indexOf(')', start)), depth = 0;
  for (; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}' && --depth === 0) return src.slice(start, i + 1);
  }
  throw new Error(`unbalanced ${name}`);
}
class FakeBlob { constructor(parts, opts) { this.buf = parts[0]; this.type = opts.type; } }
const ctx = { Math, Float32Array, Int16Array, ArrayBuffer, DataView, Blob: FakeBlob };
vm.createContext(ctx);
vm.runInContext(['makePcmRing', 'pcmToWav'].map(extract).join('\n'), ctx);

const rate = 48000, out = {};
const ring = ctx.makePcmRing(rate, 1.2);
for (let k = 0; k < 200; k++) ring.push(new Float32Array(4096));        // ~17 s of an answer being read: only the end is kept
out.kept_s = ring.length / rate;
const chunks = [new Float32Array(48000).fill(0.5)];
const wav = ctx.pcmToWav(chunks, rate);
const d = new DataView(wav.buf);
out.wav = { riff: String.fromCharCode(d.getUint8(0), d.getUint8(1), d.getUint8(2), d.getUint8(3)), rate: d.getUint32(24, true),
  samples: d.getUint32(40, true) / 2, first: d.getInt16(44, true), type: wav.type };
console.log(JSON.stringify(out));
