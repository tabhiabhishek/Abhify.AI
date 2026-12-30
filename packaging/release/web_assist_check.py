"""10.3: the Assistant & Voice screens of a Web build in headless Chrome (read-only: the folder is served from a temporary
copy, with a throw-away browser profile; no AI, no microphone, nothing downloaded). At a phone and a desktop width:
- typed requests go through the understanding step: "find transformers" asks one question with three choices,
  "delete my note about milk" opens the search with "milk" and says Abhi deletes nothing, "call mom" gets an honest answer;
- personal vocabulary: a word added in Settings → Voice → My words (this browser only) corrects a transcript, the change is
  shown, and "Use as heard" puts back what was heard;
- push-to-talk: Ctrl+Shift+Space starts voice input (here the browser-recognition consent appears, because nothing was
  allowed yet; no microphone is opened), and Settings → Voice offers the shortcut and Off;
- Settings → Voice: Hinglish (experimental); the benchmark recorder is hidden on the Web.
No horizontal overflow, no console errors, one host.

Usage: python web_assist_check.py --web <web/standalone or frontend> --out build/release-checks/<version>
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdplib import Browser  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--web", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--port", type=int, default=9391)
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp(prefix="abhify-web-assist-")) / "site"
shutil.copytree(o.web, tmp)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{httpd.server_address[1]}/"
prof = tempfile.mkdtemp(prefix="abhify-chrome-")
b = Browser(prof, port=o.port, size="1366,900")
res = {"widths": {}}
OVER = "document.documentElement.scrollWidth - innerWidth"
LAST = "(() => { const c = [...document.querySelectorAll('#chatLog .assist-card')].pop(); return c ? c.textContent.replace(/\\s+/g, ' ').trim() : ''; })()"


def send(text: str) -> None:
    b.js(f"(() => {{ switchTab('chat'); const t = document.querySelector('#chatText'); t.value = {json.dumps(text)}; t.dispatchEvent(new Event('input')); "
         "document.querySelector('#chatForm').requestSubmit(); return 1; })()", wait=1.5)


try:
    for w, h, mobile in [(390, 844, True), (1366, 900, False)]:
        b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)
        b.goto(U, wait=3)
        b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen', WHATS_NEW.rev); localStorage.removeItem('abhify_voice_vocab_v1');"
             " localStorage.removeItem('abhify_sr_consent'); 1")
        b.goto(U, wait=3)
        row = {"overflow": {}}
        send("find transformers")
        row["clarify"] = b.js(LAST)
        row["clarify_choices"] = b.js("[...([...document.querySelectorAll('#chatLog .assist-card')].pop()?.querySelectorAll('[data-assist-opt]') || [])].map((x) => x.textContent.trim())")
        row["overflow"]["chat"] = b.js(OVER)
        b.shot(str(out / f"web_assist_{w}_clarify.png"))
        send("delete my note about milk")
        row["delete_card"] = b.js(LAST)
        row["delete_palette"] = b.js("!document.querySelector('#palette').classList.contains('hidden') && document.querySelector('#palQ').value")
        b.js("closeSheet('palette'); 1", wait=0.5)
        send("call mom")
        row["unsupported"] = b.js(LAST)
        # personal vocabulary (Settings → Voice → My words)
        b.js("store.set('abhify_set_cat', 'voice'); openSettings(); document.querySelector('#vocabDetails').open = true; 1", wait=1.5)
        b.wait_for("document.querySelector('#vocabForm')", timeout=10)
        b.js("document.querySelector('#vocabTerm').value = 'Abhify'; document.querySelector('#vocabSounds').value = 'a bify'; document.querySelector('#vocabForm').requestSubmit(); 1", wait=1)
        row["vocab_list"] = b.js("[...document.querySelectorAll('#vocabBox .vocab-row b')].map((x) => x.textContent)")
        row["overflow"]["settings"] = b.js(OVER)
        b.shot(str(out / f"web_assist_{w}_vocab.png"))
        row["speech_lang"] = b.js("[...document.querySelectorAll('#setSpeechLang option')].map((x) => x.value)")
        row["ptt_options"] = b.js("[...document.querySelectorAll('#setPttKey option')].map((x) => x.value)")
        row["bench_hidden"] = b.js("document.querySelector('#benchDetails').classList.contains('hidden')")
        b.js("closeSheet('settingsSheet'); 1", wait=0.5)
        b.js("vocabReady(); 1", wait=1)
        b.js("voice.mode = 'dictate'; voice.first = false; voice.conversation = false; document.querySelector('#chatText').value = ''; deliverTranscript('open a bify please'); 1", wait=0.5)
        row["corrected"] = b.js("document.querySelector('#chatText').value")
        row["note"] = b.js("document.querySelector('#vocabNote').classList.contains('hidden') ? '' : document.querySelector('#vocabNote').textContent")
        b.js("document.querySelector('#vocabUseHeard').click(); 1", wait=0.3)
        row["as_heard"] = b.js("document.querySelector('#chatText').value")
        b.js("clearVoiceReview(true); 1", wait=0.3)
        # push-to-talk: the shortcut starts voice input (the consent question, no microphone yet)
        b.js("document.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space', key: ' ', ctrlKey: true, shiftKey: true, bubbles: true })); 1", wait=1)
        row["ptt_started"] = b.js("!document.querySelector('#voiceOverlay').classList.contains('hidden')")
        b.js("document.dispatchEvent(new KeyboardEvent('keyup', { code: 'Space', key: ' ', ctrlKey: true, shiftKey: true, bubbles: true })); closeVoiceOverlay(); 1", wait=0.5)
        res["widths"][str(w)] = row
    res["errors"] = b.errors[:20]
    res["hosts"] = sorted({r.split('/')[2] for r in b.requests if r.startswith("http")})
finally:
    b.close(); shutil.rmtree(prof, ignore_errors=True); httpd.shutdown(); httpd.server_close(); shutil.rmtree(tmp.parent, ignore_errors=True)
rows = res["widths"].values()
res["ok"] = bool(rows) and not res["errors"] and all(
    "Search my notes & files" in str(r["clarify_choices"]) and len(r["clarify_choices"]) == 3
    and "I don't delete anything" in r["delete_card"] and r["delete_palette"] == "milk"
    and "can't call" in r["unsupported"] and r["vocab_list"] == ["Abhify"]
    and r["corrected"] == "open Abhify please" and "your vocabulary" in r["note"] and r["as_heard"] == "open a bify please"
    and r["ptt_started"] and r["speech_lang"] == ["auto", "en", "hi", "hinglish"] and r["ptt_options"] == ["ctrl+shift+space", "ctrl+alt+space", ""]
    and r["bench_hidden"] and all(v == 0 for v in r["overflow"].values())
    for r in rows) and len(res["hosts"]) == 1
(out / "web_assist_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
sys.exit(0 if res["ok"] else 1)
