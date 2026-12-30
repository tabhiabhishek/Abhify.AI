"""10.3 Windows and Web: the chat's understanding step (assist-ui.js), personal vocabulary (vocab-ui.js) and push-to-talk,
in Node with stand-ins for the app. Typed and spoken text take the same path (sendChat), so these cover both."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FE = ROOT / "frontend"


def _node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    return node


def _route(cases: list[dict], platform: str = "desktop") -> list[dict]:
    mod = json.dumps((FE / "assist-ui.js").resolve().as_uri())
    pages = json.dumps(json.loads((FE / "destinations.json").read_text(encoding="utf-8"))["destinations"])
    script = f"""
const calls = [];
const bubble = () => ({{ querySelector: () => ({{ addEventListener() {{}}, focus() {{}}, value: '', closest: () => ({{ insertAdjacentHTML() {{}} }}) }}),
  querySelectorAll: () => [] }});
Object.assign(globalThis, {{
  PLATFORM: {json.dumps(platform)}, PAGES: {pages}, voice: {{ first: false }}, palFilter: {{ type: '' }},
  state: {{ chatModel: null, assistantName: 'Abhi', apiBase: '', remote: false, engine: 'ollama' }},
  cloudModel: (id) => ({{ cloud: String(id || '').startsWith('@') }}),
  esc: (s) => String(s), $: () => null, speak: () => {{}}, toast: () => {{}},
  addMsg: (role, html) => {{ calls.push(['msg', html]); return bubble(); }},
  openPalette: (q) => calls.push(['palette', q, globalThis.palFilter.type]),
  sendChat: (t, o) => calls.push(['send', t, o]),
}});
const m = await import({mod});
const out = [];
for (const c of {json.dumps(cases)}) {{
  calls.length = 0; globalThis.state.chatModel = c.model || null; globalThis.palFilter.type = '';
  const r = await m.route(c.text, {{ prev: c.prev || null }});
  out.push({{ text: c.text, r, calls: calls.slice() }});
}}
console.log(JSON.stringify(out));"""
    out = subprocess.run([_node(), "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


PREV = {"q": "Which local models are good for coding?", "a": "Good options:\n- **Qwen2.5-Coder 7B** — strong\n- **DeepSeek-Coder 6.7B** — fast\n- **CodeLlama 7B**"}


def test_understanding_in_chat():
    r = {x["text"]: x for x in _route([
        {"text": "find transformers"}, {"text": "search the web for llama 3 benchmarks"}, {"text": "delete my note about milk"},
        {"text": "call mom"}, {"text": "what is RAG?"}, {"text": "open my calendar"}, {"text": "find my passport notes"},
        {"text": "Hey Abhi, delete the chat about taxes"}, {"text": "turn off wifi"}])}
    f = r["find transformers"]                                         # unsure: one short question with choices, nothing searched
    assert f["r"] == "handled" and len(f["calls"]) == 1 and "Search my notes &amp; files" not in f["calls"][0][1]
    assert "Search my notes & files" in f["calls"][0][1] and "Answer it" in f["calls"][0][1] and "Search the web" in f["calls"][0][1]
    assert r["search the web for llama 3 benchmarks"]["r"] == "chat"   # not a search of your own things
    d = r["delete my note about milk"]
    assert d["r"] == "handled" and ["palette", "milk", ""] in d["calls"] and "I don't delete anything" in d["calls"][0][1]
    assert not any(c[0] == "send" for c in d["calls"])                 # nothing deleted, nothing sent
    t = r["Hey Abhi, delete the chat about taxes"]                       # wake word removed; the search is limited to chats
    assert t["r"] == "handled" and ["palette", "taxes", "conversation"] in t["calls"]
    assert r["call mom"]["r"] == "handled" and "can't call" in r["call mom"]["calls"][0][1]   # honest, no pretend success
    assert r["turn off wifi"]["r"] == "handled" and "can't change" in r["turn off wifi"]["calls"][0][1]
    assert r["what is RAG?"] == {"text": "what is RAG?", "r": None, "calls": []}            # answered as before
    assert r["open my calendar"]["r"] is None and r["find my passport notes"]["r"] is None  # the command center does these


def test_follow_ups():
    r = _route([
        {"text": "which one is faster?", "prev": PREV, "model": "@groq:llama-3.3-70b-versatile"},
        {"text": "which one is faster?", "prev": PREV},
        {"text": "tell me more about the second one", "prev": PREV, "model": "@groq:x"},
        {"text": "the second one"},
        {"text": "the fifth one", "prev": PREV},
        {"text": "is it raining?"}])
    online, local, second, nothing, out_of_range, plain = r
    assert online["r"] == "handled" and "Which is faster: Qwen2.5-Coder 7B, DeepSeek-Coder 6.7B or CodeLlama 7B?" in online["calls"][0][1]
    assert "Send" in online["calls"][0][1] and "Cancel" in online["calls"][0][1] and not any(c[0] == "send" for c in online["calls"])
    assert local["r"] is None                                          # a local model gets this chat's turns itself
    assert second["r"] == "handled" and "tell me more about DeepSeek-Coder 6.7B" in second["calls"][0][1]
    assert nothing["r"] == "handled" and "Which one do you mean?" in nothing["calls"][0][1]
    assert out_of_range["r"] == "handled" and "Which one do you mean?" in out_of_range["calls"][0][1]
    assert plain["r"] is None


def test_vocabulary_in_the_browser():
    mod = json.dumps((FE / "vocab-ui.js").resolve().as_uri())
    saved = [{"id": "a1", "term": "Abhify", "sounds_like": ["a bify"], "lang": "en"},
             {"term": "Kubernetes", "sounds_like": ["cooper netties"], "lang": "en"},
             {"term": "the", "sounds_like": ["and"]}, "junk"]
    script = f"""
const ls = {{ abhify_voice_vocab_v1: {json.dumps(json.dumps(saved))} }};
Object.assign(globalThis, {{ PLATFORM: 'web', state: {{ apiBase: null }}, esc: (s) => String(s), $: () => null, toast: () => {{}},
  api: async () => {{ throw new Error('no network on the Web'); }},
  store: {{ json: (k, f) => {{ try {{ return JSON.parse(ls[k]) ?? f; }} catch {{ return f; }} }}, set: (k, v) => {{ ls[k] = v; }} }} }});
const m = await import({mod});
const before = m.apply('open a bify');
const list = await m.load();
console.log(JSON.stringify({{ before, list, after: m.apply('open a bify on cooper netties'), same: m.apply('hello there') }}));"""
    out = subprocess.run([_node(), "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["before"]["text"] == "open a bify" and r["before"]["note"] == ""          # not loaded yet: unchanged
    assert [e["term"] for e in r["list"]] == ["Abhify", "Kubernetes"]                   # invalid entries dropped by the shared rules
    assert r["list"][0]["id"] == "a1" and re.fullmatch(r"[0-9a-f]{8}", r["list"][1]["id"])
    assert r["after"]["text"] == "open Abhify on Kubernetes" and r["after"]["heard"] == "open a bify on cooper netties"
    assert "Corrected after recognition with your vocabulary" in r["after"]["note"]     # every change is shown
    assert r["same"] == {"text": "hello there", "heard": "hello there", "note": ""}


def _ptt_match():
    src = (FE / "app.js").read_text(encoding="utf-8")
    m = re.search(r"function pttMatch\(e, key\) \{.*?\n\}", src, re.S)
    assert m
    return m.group(0)


def test_push_to_talk_shortcut():
    cases = [({"code": "Space", "ctrlKey": True, "shiftKey": True}, "ctrl+shift+space", True),
             ({"code": "Space", "ctrlKey": True, "shiftKey": True, "altKey": True}, "ctrl+shift+space", False),
             ({"code": "Space", "ctrlKey": True, "altKey": True}, "ctrl+alt+space", True),
             ({"code": "Space", "ctrlKey": True}, "ctrl+shift+space", False),
             ({"code": "KeyK", "ctrlKey": True}, "ctrl+shift+space", False),                 # Ctrl+K stays the search palette
             ({"code": "Space", "ctrlKey": True, "shiftKey": True}, "", False),               # Off
             ({"code": "Space", "ctrlKey": True, "shiftKey": True, "metaKey": True}, "ctrl+shift+space", False)]
    script = _ptt_match() + f"""
const out = {json.dumps(cases)}.map(([e, k]) => pttMatch({{ ctrlKey: false, shiftKey: false, altKey: false, metaKey: false, ...e }}, k));
console.log(JSON.stringify(out));"""
    out = subprocess.run([_node(), "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [c[2] for c in cases]


def test_wiring_and_privacy():
    app = (FE / "app.js").read_text(encoding="utf-8")
    html = (FE / "index.html").read_text(encoding="utf-8")
    sw = (FE / "sw.js").read_text(encoding="utf-8")
    # typed and spoken requests: the understanding step runs before the command center, and once only (routed = already decided)
    i, j = app.index("await assistRoute(text, speakAnswer)"), app.index("await commandCenter(text, speakAnswer)")
    assert i < j and "routed || routeTo === 'chat'" in app
    # every transcript is corrected with your words, the heard text is kept and a change is shown
    assert "const fix = vocabApply(" in app and "voice.lastHeard = fix.heard" in app and 'id="vocabUseHeard"' in html
    # push-to-talk: listening starts only on a key press (no repeat) or a press of the button, and stops on release
    assert "if (!e.repeat) pttStart('command')" in app and "mic.addEventListener('pointerup', release)" in app
    assert 'id="setPttKey"' in html and '<option value="">Off</option>' in html
    assert "<option value=\"hinglish\">Hinglish (experimental)</option>" in html
    assert "if (c === 'hinglish') return { choice: 'hinglish', browser: 'en-IN', whisper: 'hinglish' }" in app
    # model advice: shown only, Use is a tap
    assert "data-advice-use" in app and "/models/advice" in app
    for f in ("assist-core.js", "assist-ui.js", "vocab-core.js", "vocab-ui.js"):
        assert f"'./{f}'" in sw
    # nothing in these modules talks to the network except the app's own local API
    for f in ("assist-ui.js", "vocab-ui.js"):
        s = (FE / f).read_text(encoding="utf-8")
        assert "fetch(" not in s and "http" not in s.replace("https://", "")
