"""10.3 (owner-approved plan): Personal Vocabulary, request understanding with confidence, action previews, follow-ups and
task-based model advice. Shared rules: Python reference, JS port (and Kotlin, tested on Android) pinned by the same JSON."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
ASSIST = json.loads((HERE / "data" / "assist_cases.json").read_text(encoding="utf-8"))
VOCAB = json.loads((HERE / "data" / "vocab_cases.json").read_text(encoding="utf-8"))
NODE = shutil.which("node") or (r"D:\AndroidDev\node-v22.23.5-win-x64\node.exe" if Path(r"D:\AndroidDev\node-v22.23.5-win-x64\node.exe").exists() else None)


def test_case_files_are_what_the_reference_produces(tmp_path):
    before = {f: (HERE / "data" / f).read_text(encoding="utf-8") for f in ("assist_cases.json", "vocab_cases.json")}
    out = subprocess.run([sys.executable, str(HERE / "make_assist_cases.py")], capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    assert out.returncode == 0, out.stderr
    for f, text in before.items():
        assert (HERE / "data" / f).read_text(encoding="utf-8") == text, f


def _node(script: str) -> dict:
    if not NODE:
        pytest.skip("Node isn't installed")
    out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_js_reproduces_every_assist_case():
    mod = json.dumps((ROOT / "frontend" / "assist-core.js").resolve().as_uri())
    script = f"""const m = await import({mod});
const fs = await import('node:fs');
const C = JSON.parse(fs.readFileSync({json.dumps(str(HERE / "data" / "assist_cases.json"))}, 'utf8'));
const D = JSON.parse(fs.readFileSync({json.dumps(str(ROOT / "frontend" / "destinations.json"))}, 'utf8')).destinations;
const bad = [];
for (const c of C.cases) {{
  const r = m.understand(c.text, D, C.ctx[c.ctx]);
  if (JSON.stringify(r) !== JSON.stringify(c.result)) bad.push([c.text, r, c.result]);
  if (m.needsClarify(r) !== c.clarify_needed) bad.push(['clarify', c.text]);
}}
for (const f of C.followups) {{
  const r = m.resolveFollowup(f.q, f.prev_question, f.prev_answer);
  if (JSON.stringify(r) !== JSON.stringify(f.result)) bad.push([f.q, r, f.result]);
}}
console.log(JSON.stringify({{ n: C.cases.length + C.followups.length, bad, below: m.CLARIFY_BELOW === C.clarify_below }}));"""
    r = _node(script)
    assert r["bad"] == [] and r["below"] and r["n"] == len(ASSIST["cases"]) + len(ASSIST["followups"])


def test_js_reproduces_every_vocabulary_case():
    mod = json.dumps((ROOT / "frontend" / "vocab-core.js").resolve().as_uri())
    script = f"""const m = await import({mod});
const fs = await import('node:fs');
const C = JSON.parse(fs.readFileSync({json.dumps(str(HERE / "data" / "vocab_cases.json"))}, 'utf8'));
const bad = [];
if (JSON.stringify(m.cleanList(C.entries)) !== JSON.stringify(C.clean)) bad.push(['clean', m.cleanList(C.entries)]);
if (JSON.stringify(m.hintTerms(C.entries)) !== JSON.stringify(C.hint_terms)) bad.push(['hints']);
for (const c of C.corrections) {{
  const r = m.correct(c.text, C.entries);
  if (JSON.stringify(r) !== JSON.stringify(c.result) || m.explain(r) !== c.explain) bad.push([c.text, r, m.explain(r)]);
}}
for (const v of C.validate) {{
  const [clean, error] = m.validate(v.entry);
  if (JSON.stringify(clean) !== JSON.stringify(v.clean) || error !== v.error) bad.push([v.entry, clean, error]);
}}
console.log(JSON.stringify({{ bad }}));"""
    assert _node(script)["bad"] == []


def test_vocabulary_rules():
    import vocab_core as vc
    r = vc.correct("I use pie torch", [{"term": "PyTorch", "sounds_like": ["pie torch"]}])
    assert r["text"] == "I use PyTorch" and r["heard"] == "I use pie torch" and r["changes"][0]["kind"] == "sounds_like"
    assert vc.correct("the pie is warm", [{"term": "PyTorch", "sounds_like": ["pie torch"]}])["changes"] == []     # whole phrase only
    assert vc.correct("pie\ntorch", [{"term": "PyTorch", "sounds_like": ["pie torch"]}])["changes"][0]["to"] == "PyTorch"
    assert vc.correct("pie, torch", [{"term": "PyTorch", "sounds_like": ["pie torch"]}])["changes"] == []          # punctuation breaks it
    assert vc.validate({"term": "Kal", "sounds_like": ["kal"]})[0]["sounds_like"] == []
    assert vc.validate({"term": "Raj", "sounds_like": ["main"]})[1]                                                # common Hindi word refused
    assert len(vc.clean_list([{"term": f"w{i}x"} for i in range(300)])) == vc.MAX_ENTRIES


def test_vocabulary_store_and_api(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import local_file_service as lfs
    import main
    import voice_vocab
    with TestClient(main.app) as c:
        a = c.post("/voice/vocab", json={"term": "PyTorch", "sounds_like": ["pie torch"], "lang": "en"}).json()
        assert a["id"] and a["term"] == "PyTorch"
        assert c.post("/voice/vocab", json={"term": "pytorch"}).status_code == 400                 # already there
        assert c.post("/voice/vocab", json={"term": "Hi", "sounds_like": ["the"]}).status_code == 400
        b = c.post("/voice/vocab", json={"term": "बेंगलुरु", "sounds_like": ["बंगलौर"], "lang": "hi"}).json()
        u = c.put(f"/voice/vocab/{a['id']}", json={"term": "PyTorch", "sounds_like": ["pie torch", "pi torch"], "lang": "en"}).json()
        assert u["sounds_like"] == ["pie torch", "pi torch"]
        lst = c.get("/voice/vocab").json()
        assert [e["term"] for e in lst["entries"]] == ["PyTorch", "बेंगलुरु"] and lst["max"] == 200
        assert c.delete(f"/voice/vocab/{b['id']}").json() == {"deleted": True}
        assert c.delete(f"/voice/vocab/{b['id']}").status_code == 404
        assert c.put("/voice/vocab/nope", json={"term": "X1"}).status_code == 404
    assert voice_vocab.hint_terms() == ("PyTorch",)
    assert (lfs.data_dir() / "voice_vocab.json").is_file()
    assert "data/voice_vocab.json" in lfs.BACKUP_INCLUDE                                                # in backups (local)


def test_vocabulary_is_this_computer_only():
    import companion
    import main
    for path in ("/voice/vocab", "/voice/vocab/{eid}", "/models/advice"):
        assert path not in companion.OPEN_API
        routes = [r for r in main.app.routes if getattr(r, "path", "") == path]
        assert routes and all(any(getattr(d.dependency, "__name__", "") == "local_only" for d in r.dependencies) for r in routes), path


def test_whisper_gets_the_vocabulary_as_a_hint_on_accurate_models_only():
    import transcribe as tr
    assert tr.hint_options("base", ("PyTorch",)) == {"initial_prompt": tr.NAME_PROMPT}                 # base unchanged (8.13)
    assert tr.hint_options("small", ("PyTorch", "LangGraph"))["hotwords"].endswith("LangGraph")
    assert len(tr.hint_options("small", tuple(f"Word{i}" for i in range(200)))["hotwords"]) <= tr.HOTWORDS_MAX
    assert tr.language_options("small", "hinglish") == ("hi", {"initial_prompt": tr.HINGLISH_PROMPT})
    assert tr.language_options("base", "hinglish") == ("hi", {}) and tr.language_options("small", "en") == ("en", {})
    src = (ROOT / "backend" / "transcribe.py").read_text(encoding="utf-8")
    assert '"vocab_hint": bool(vocab) and "hotwords" in opts' in src and "voice_vocab.hint_terms()" in src


def test_model_advice_installed_first_never_switches():
    import model_advice as ma
    cat = json.loads((ROOT / "backend" / "model_catalog.json").read_text(encoding="utf-8"))["models"]
    inst = [{"name": "qwen2.5:7b", "size_gb": 4.7}, {"name": "llama3.2:3b", "size_gb": 2.0}, {"name": "qwen2.5-coder:7b", "size_gb": 4.7},
            {"name": "nomic-embed-text:latest", "size_gb": 0.3}]
    r = ma.advise(inst, cat, 16, 0, {"llama3.2:3b": {"tps": 18, "answers": 5}, "qwen2.5:7b": {"tps": 7.5, "answers": 3}})
    picks = {t["id"]: t["pick"]["name"] for t in r["tasks"]}
    assert [t["id"] for t in r["tasks"]] == ["conversation", "reasoning", "coding", "documents", "summarization", "research", "hindi", "translation"]
    assert picks["coding"] == "qwen2.5-coder:7b" and picks["hindi"] == "llama3.2:3b" and picks["reasoning"] == "qwen2.5:7b"
    assert "nomic-embed-text:latest" not in picks.values()
    hindi = next(t for t in r["tasks"] if t["id"] == "hindi")["pick"]["reasons"]
    assert "installed" in hindi and "the publisher lists Hindi" in hindi and any("measured here" in x for x in hindi)
    # too big for this computer: never recommended
    small = ma.advise([{"name": "qwen2.5:14b", "size_gb": 9.0}], cat, 8, 0, {})
    assert all(t["pick"] is None for t in small["tasks"]) and small["tasks"][0]["note"]
    # nothing installed: named as text with its size, nothing fetched
    none = ma.advise([], cat, 8, 0, {})["tasks"][0]
    assert none["pick"] is None and none["not_installed"]["download_gb"] > 0
    src = (ROOT / "backend" / "model_advice.py").read_text(encoding="utf-8")
    assert "pull" not in src and "set_model" not in src and "switch_to" not in src


def test_model_advice_endpoint(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    import system_service as system

    async def fake_status():
        return {"reachable": True, "models": [{"name": "llama3.2:3b", "size_gb": 2.0}]}
    monkeypatch.setattr(system, "ollama_status", fake_status)
    monkeypatch.setattr(system, "_ram", lambda: {"total_gb": 8.0, "available_gb": 5.0})
    monkeypatch.setattr(system, "detect_gpus", lambda: [])
    with TestClient(main.app) as c:
        r = c.get("/models/advice").json()
    assert r["ollama"] is True and r["room_gb"] == 6.0 and r["tasks"][0]["pick"]["name"] == "llama3.2:3b"


# ---------------------------------------------------------------- 10.3 (P4) benchmark clips recorded in the app (Windows)
def test_benchmark_clip_store(migrated):
    import local_file_service as lfs
    import voice_bench_store as vb
    src = Path(__file__).resolve().parents[2] / "packaging" / "voice" / "sentences.json"
    assert json.loads(vb.SENTENCES_FILE.read_text(encoding="utf-8")) == json.loads(src.read_text(encoding="utf-8"))   # one list
    s = vb.sentences()[0]
    with pytest.raises(ValueError, match="speaker code"):
        vb.save(b"x" * 100, "audio/webm", s["id"], s["text"], "Priya")                 # never a name
    with pytest.raises(ValueError, match="reference"):
        vb.save(b"x" * 100, "audio/webm", s["id"], "   ", "S01")
    with pytest.raises(ValueError, match="Unknown sentence"):
        vb.save(b"x" * 100, "audio/webm", "nope", "x", "S01")
    with pytest.raises(ValueError, match="format"):
        vb.save(b"x" * 100, "text/html", s["id"], s["text"], "S01")
    a = vb.save(b"x" * 100, "audio/webm;codecs=opus", s["id"], s["text"], "S01")
    b = vb.save(b"y" * 100, "audio/webm", s["id"], s["text"] + " please", "S02", "fast", "background")
    d = lfs.data_dir() / "voice-bench" / "clips" / s["lang"]
    assert (d / f"{a['id']}.webm").read_bytes() == b"x" * 100 and (d / f"{a['id']}.txt").read_text(encoding="utf-8").strip() == s["text"]
    assert a["edited_reference"] is False and b["edited_reference"] is True            # the reference is what was said
    meta = json.loads((d / f"{b['id']}.json").read_text(encoding="utf-8"))
    assert meta["speaker"] == "S02" and meta["speed"] == "fast" and meta["noise"] == "background"
    sm = vb.summary()
    assert sm["total"] == 2 and sm["counts"][s["lang"]] == 2
    assert vb.delete(a["id"]) and not list(d.glob(f"{a['id']}.*")) and not vb.delete(a["id"])
    assert not vb.delete("../../abhify")                                               # only clip ids
    assert "data/voice-bench" in lfs.BACKUP_EXCLUDED                                     # not copied into backups
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packaging" / "voice"))
    import voice_bench
    clips, skipped = voice_bench.load_clips(lfs.data_dir() / "voice-bench" / "clips")
    assert [c["id"] for c in clips] == [b["id"]] and clips[0]["ref"] == s["text"] + " please" and not skipped   # the benchmark reads them


def test_benchmark_clip_api(migrated):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    r = c.get("/voice/bench/clips")
    assert r.status_code == 200 and len(r.json()["sentences"]) == 36 and r.json()["total"] == 0
    s = r.json()["sentences"][-1]
    r = c.post("/voice/bench/clips", files={"file": ("c.webm", b"z" * 50, "audio/webm")},
               data={"sentence_id": s["id"], "reference": s["text"], "speaker": "S03"})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    assert c.post("/voice/bench/clips", files={"file": ("c.webm", b"z", "audio/webm")},
                  data={"sentence_id": s["id"], "reference": "x", "speaker": "Rav"}).status_code == 400
    assert c.get("/voice/bench/clips").json()["total"] == 1
    assert c.delete(f"/voice/bench/clips/{cid}").status_code == 200 and c.delete(f"/voice/bench/clips/{cid}").status_code == 404
    for path in ("/voice/bench/clips", "/voice/bench/clips/{cid}"):
        for route in main.app.routes:
            if getattr(route, "path", None) == path:
                assert any(d.call is main.local_only for d in route.dependant.dependencies), path   # this computer only
