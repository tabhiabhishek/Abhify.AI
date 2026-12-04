/* 8.13: speak while the answer is written (makeReader stream/push/end + speechFeed) and the "What's new" rule, run from
   frontend/app.js in Node with a fake speech engine. Usage: node voice813_harness.js <app.js> -> JSON for test_ui_813.py */
'use strict';
const fs = require('fs');
const vm = require('vm');

const src = fs.readFileSync(process.argv[2], 'utf8');
function extract(name) {
  let start = src.indexOf(`\nfunction ${name}(`);
  if (start < 0) throw new Error(`missing function ${name}`);
  let i = src.indexOf('{', src.indexOf(')', start)), depth = 0;
  for (; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}' && --depth === 0) return src.slice(start, i + 1);
  }
  throw new Error(`unbalanced ${name}`);
}
const ctx = { Math, String, Array, Boolean, Object, console };
vm.createContext(ctx);
vm.runInContext(['speechChunks', 'makeReader', 'speechFeed', 'whatsNewDue'].map(extract).join('\n'), ctx);

// a fake engine: utterances finish only when the test says so
const spoken = [];
let current = null;
const synth = { speak(u) { current = u; spoken.push(u.text); }, cancel() { current = null; } };
function Utterance(text) { this.text = text; }
const finish = () => { const u = current; current = null; u?.onend?.(); };

const out = {};
const r = ctx.makeReader(synth, Utterance);
const f = ctx.speechFeed(r, 'voice');
out.waiting_at_start = { state: r.state, waiting: r.waiting, spoken: spoken.length };
let acc = 'Sure.';                                          // too short to start with (min 24 characters for the first part)
f.feed(acc);
out.after_short = spoken.length;
acc += ' Machine learning is a way for computers to learn from examples. It';
f.feed(acc);
out.first_spoken = spoken.slice();
acc += ' finds patterns in data.\n\n```python\nprint("x. y")\n';  // an unfinished code block is never read
f.feed(acc);
out.during_code = spoken.length;
finish();                                                   // the first part ends while the answer is still being written
out.waiting_mid = { state: r.state, waiting: r.waiting };
acc += '```\n\nThat is all.';
f.feed(acc);
f.finish(acc, acc);
while (current) finish();
out.all_spoken = spoken.slice();
out.end_state = r.state;

// an interrupted stream ignores late text
const r2 = ctx.makeReader(synth, Utterance); spoken.length = 0;
const f2 = ctx.speechFeed(r2, 'voice');
f2.feed('This is the first sentence of a long answer. ');
r2.stop();                                                  // barge-in / Stop
f2.feed('This is the first sentence of a long answer. And this would be the second one. ');
f2.finish('This is the first sentence of a long answer. And this would be the second one. The end.', 'x');
out.after_stop = { spoken: spoken.slice(), state: r2.state };

// an answer that arrives in one piece (no tokens) is read whole
const r3 = ctx.makeReader(synth, Utterance); spoken.length = 0;
const f3 = ctx.speechFeed(r3, 'voice');
f3.finish('It is 24 degrees and sunny in Pune.', '');
out.one_piece = spoken.slice();

out.whatsnew = {
  fresh_install: ctx.whatsNewDue(null, false, '8.13'),
  upgraded_browser: ctx.whatsNewDue(null, true, '8.13'),
  seen_older: ctx.whatsNewDue('8.12', false, '8.13'),
  seen_this: ctx.whatsNewDue('8.13', true, '8.13'),
};
console.log(JSON.stringify(out));
