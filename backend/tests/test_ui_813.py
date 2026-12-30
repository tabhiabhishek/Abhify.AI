"""8.13 before the final build (owner): the model picker opens instantly, a more accurate speech model can be chosen, spoken
answers start while they are written, any spoken answer can be interrupted (also while Abhi is thinking), a new spoken
request replaces a running answer, a "What's new" card once after an update, and a compact layout on Android."""
import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- model picker
class _Resp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


def _fake_ollama(calls, names):
    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url):
            calls.append(url)
            if url.endswith("/api/tags"):
                return _Resp({"models": [{"name": n, "size": 1, "digest": n, "details": {"family": "qwen2"}} for n in names]})
            return _Resp({"models": []})

        async def post(self, url, json=None):
            return _Resp({"capabilities": ["completion"]})
    return FakeClient


def test_8_13_model_list_is_answered_from_memory_and_refreshed_behind(monkeypatch, data_root):
    import system_service as system
    calls, names = [], ["qwen2.5:7b"]
    monkeypatch.setattr(system.httpx, "AsyncClient", _fake_ollama(calls, names))

    async def run():
        first = await system.chat_models_fast()                      # nothing remembered: asks Ollama
        n = sum(u.endswith("/api/tags") for u in calls)
        second = await system.chat_models_fast()                     # from memory: no call
        assert sum(u.endswith("/api/tags") for u in calls) == n and second.get("cached") is True
        assert [m["name"] for m in first["models"]] == [m["name"] for m in second["models"]] == ["qwen2.5:7b"]
        # a model that isn't in the remembered list is checked against Ollama afresh (never refused from memory alone)
        names.append("llama3.2:latest")
        assert await system.resolve_chat_model("llama3.2") == "llama3.2:latest"
        system.invalidate_models()                                   # after a download or removal
        third = await system.chat_models_fast()
        assert "cached" not in third and len(third["models"]) == 2
    asyncio.run(run())


def test_8_13_models_route_and_frontend_prime_the_picker():
    main = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")
    assert "async def list_chat_models(fresh: bool = False):" in main and "system.chat_models_fast()" in main
    src = (ROOT / "backend" / "system_service.py").read_text(encoding="utf-8")
    assert src.count("invalidate_models()") >= 3                     # delete, pull done (+ the definition)
    assert "const MODELS_LS = 'abhify_models_cache_v1';" in APP and "function primeModels()" in APP
    assert "primeModels();                                                          // 8.13" in APP
    assert "loadModels(true).then(" in APP                          # Refresh in the Model Library asks Ollama afresh


# --------------------------------------------------------------------------- speech model
def test_8_13_speech_model_choice_never_downloads_by_itself(data_root, monkeypatch):
    import transcribe as tr
    monkeypatch.setattr(tr, "library_available", lambda: True)
    monkeypatch.setattr(tr, "model_installed", lambda name=None: (name or tr.model_name()) == "base")
    assert tr.model_name() == "base"
    st = tr.set_model("small")
    assert tr.model_name() == "small" and st["model"] == "small" and st["ready"] is False and st["download_mb"] == 484
    assert st["download"]["state"] == "idle"                          # choosing never starts a download
    assert [c["model"] for c in st["choices"]] == ["base", "small", "medium"] and st["choices"][0]["installed"] is True
    with pytest.raises(ValueError):
        tr.set_model("large-v3")
    tr.set_model("base")
    assert tr.status()["ready"] is True


def test_8_13_names_are_a_hint_and_never_a_request():
    import transcribe as tr
    assert tr.NAME_PROMPT == "Abhify, Abhi."
    assert tr.drop_prompt_echo("Abhify, Abhi.") == "" and tr.drop_prompt_echo("abhify abhi") == ""
    assert tr.drop_prompt_echo("Abhi, what's the weather?") == "Abhi, what's the weather?"
    src = (ROOT / "backend" / "transcribe.py").read_text(encoding="utf-8")
    assert tr.hint_options("base") == {"initial_prompt": "Abhify, Abhi."} and "hotwords" in tr.hint_options("small")
    assert tr.drop_prompt_echo("Abhify Abhi PyTorch TensorFlow scikit-learn") == ""
    assert tr.drop_prompt_echo("Abhify.") == "" and tr.drop_prompt_echo("Abhi, Abhi") == "" and tr.drop_prompt_echo("Abhi, open chat") == "Abhi, open chat"
    assert "**hint_options(name, personal))" in src and "name = _loaded_name or model_name()" in src   # 10.3: + saved name and vocabulary
    assert 'id="setWhisperModel"' in HTML and "function renderWhisperChoice(st)" in APP and "api('/voice/model', { method: 'PUT'" in APP


# --------------------------------------------------------------------------- speaking while writing, two-way voice
def test_8_13_speak_while_writing_and_interruptions():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, str(HERE / "js" / "voice813_harness.js"), str(ROOT / "frontend" / "app.js")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60, env=dict(os.environ))
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["waiting_at_start"] == {"state": "playing", "waiting": True, "spoken": 0}       # "thinking": watched for interruptions
    assert r["after_short"] == 0
    assert r["first_spoken"] == ["Sure. Machine learning is a way for computers to learn from examples."]   # before the answer is done
    assert r["during_code"] == 1                                                            # nothing inside an open code block
    assert r["waiting_mid"] == {"state": "playing", "waiting": True}
    assert r["all_spoken"][-1] == "That is all." and "(code example)" in " ".join(r["all_spoken"]) and "print" not in " ".join(r["all_spoken"])
    assert r["end_state"] == "ended"
    assert r["after_stop"]["spoken"] == ["This is the first sentence of a long answer."] and r["after_stop"]["state"] == "idle"
    assert r["one_piece"] == ["It is 24 degrees and sunny in Pune."]
    assert r["whatsnew"] == {"fresh_install": False, "upgraded_browser": True, "seen_older": True, "seen_this": False}


def test_8_13_two_way_voice_wiring():
    assert "if (text && state.busy.chat && interrupt && state.chatCtrl) {" in APP              # a new spoken request stops the running answer
    assert "sendChat(text, { speakAnswer: true, interrupt: true })" in APP
    assert "feed?.feed(acc);" in APP and "if (feed) feed.finish(data.answer, acc); else if (shouldSpeak(speakAnswer)) speak(data.answer);" in APP
    i = APP.index("async function startBargeIn()")
    barge = APP[i:APP.index("function stopBargeIn()")]
    assert "voice.conversation = true;" in barge and "initFloor: Math.min(q, ECHO.floorCap)" in barge and "now - lastLoud > 400" in barge   # relearns the echo, never while you talk
    assert "const VOICE_END_MS = 1200;" in APP and "makeVad({ silenceMs: VOICE_END_MS })" in APP
    assert "Interrupted: you asked something new." in APP


def test_8_13_whats_new_once_after_an_update():
    assert 'id="whatsNew"' in HTML and 'id="whatsNewOk"' in HTML
    assert "const WHATS_NEW = { version: '10.5', rev: CACHE_HINT, key: 'abhify_whatsnew_seen' };" in APP and "initWhatsNew();" in APP   # 9.2: once per build; 9.6.0
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    assert ".whats-new {" in css


def test_8_13_android_compact_layout_and_whats_new():
    ui = ROOT / "android" / "app" / "src" / "main" / "java" / "ai" / "abhify" / "android" / "ui"
    wn = (ui / "WhatsNew.kt").read_text(encoding="utf-8")
    assert 'const val VERSION = "10.5"' in wn   # 10.2.0-dev.1 changes nothing on the phone: its card stays 10.1 and "BuildConfig.VERSION_NAME" in wn and "const val COMPACT = 0.9f" in wn
    main = (ui / "MainActivity.kt").read_text(encoding="utf-8")
    assert "Layout.density(dens.density, vm.compact.value)" in main and "Layout.fontScale(" in main
    assert 'SegmentedTabs(listOf("Comfortable", "Compact")' in (ui / "ManageScreens.kt").read_text(encoding="utf-8")
    assert "WhatsNewCard(vm)" in (ui / "V45Screens.kt").read_text(encoding="utf-8")


def test_8_13_opening_is_seen_and_covers_the_startup():
    """Owner: "it goes to Home instantly"; the opening now lasts at least 2.4 s (1.5 s still with reduced motion) and until the
    app is ready (backend found, models listed, chat model warming), at most 4.5 s; a click still skips it."""
    head = HTML[HTML.index('id="launch"'):HTML.index('<!-- 7.0 Synapse core')]
    assert "min = short ? (r ? 600 : 1200) : (r ? 1200 : 2400), max = short ? 3000 : 4500" in head and "window.abhifyReady && t >= min" in head
    assert "addEventListener('click', end)" in head and "e.key === 'Escape'" in head                     # an instant route into the app
    assert "document.documentElement.classList.add('intro-short')" in HTML and "html.intro-short .launch-tag span" in (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    assert 'id="launchStatus"' in head and '<span>Think.</span> <span>Learn.</span> <span>Create.</span> <span>Achieve.</span>' in head
    assert "function warmAtStartup()" in APP and "function startupReady(why)" in APP and "startupReady('timeout'), 4000" in APP
    i = APP.index("function warmAtStartup()")
    assert "PLATFORM === 'web' || state.engine === 'device' || state.remote" in APP[i:i + 600]        # only the computer's own AI is warmed
    kt = (ROOT / "android" / "app" / "src" / "main" / "java" / "ai" / "abhify" / "android" / "ui" / "Splash.kt").read_text(encoding="utf-8")
    assert "const val MAX = 4500L" in kt and "fun canEnd(elapsed: Long, ready: Boolean" in kt
    vm = (ROOT / "android" / "app" / "src" / "main" / "java" / "ai" / "abhify" / "android" / "ui" / "AppViewModel.kt").read_text(encoding="utf-8")
    assert "fun warmAtStart()" in vm and "MemoryProfile.LOW" in vm[vm.index("fun warmAtStart()"):]


# --------------------------------------------------------------------------- owner's verification list (8.13)
def test_8_13_picker_background_refresh_updates_the_remembered_list(monkeypatch, data_root):
    """Background refresh: an old remembered list is answered at once and replaced behind; the next call sees the new model."""
    import system_service as system
    calls, names = [], ["qwen2.5:7b"]
    monkeypatch.setattr(system.httpx, "AsyncClient", _fake_ollama(calls, names))

    async def run():
        await system.chat_models_fast()
        system._MODELS_CACHE["at"] -= system.MODELS_FRESH_S + 1            # older than "fresh", younger than the maximum
        names.append("llama3.2:latest")
        stale = await system.chat_models_fast()
        assert stale["cached"] is True and len(stale["models"]) == 1        # answered at once, from memory
        await system._MODELS_CACHE["task"]                                  # the refresh behind it
        fresh = await system.chat_models_fast()
        assert len(fresh["models"]) == 2
        system._MODELS_CACHE["at"] -= system.MODELS_MAX_S + 1               # too old: fetched fresh, never served
        names.pop()
        assert len((await system.chat_models_fast())["models"]) == 1
    asyncio.run(run())


def test_8_13_picker_with_ollama_down_never_offers_remembered_models(monkeypatch, data_root):
    import system_service as system
    calls, names = [], ["qwen2.5:7b"]
    monkeypatch.setattr(system.httpx, "AsyncClient", _fake_ollama(calls, names))

    class Down:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url): raise ConnectionError("refused")

    async def run():
        await system.chat_models_fast()
        monkeypatch.setattr(system.httpx, "AsyncClient", Down)
        system._MODELS_CACHE["at"] -= system.MODELS_FRESH_S + 1
        await system.chat_models_fast()                                       # last remembered answer; the refresh finds Ollama down
        await system._MODELS_CACHE["task"]
        r = await system.chat_models_fast()
        assert r["ollama"] is False and r["models"] == [] and "isn't reachable" in r["error"]
        with pytest.raises(ConnectionError):
            await system.resolve_chat_model("qwen2.5:7b")                     # a switch is refused, not accepted from memory
    asyncio.run(run())


def test_8_13_failed_model_switch_keeps_the_previous_model(monkeypatch, data_root):
    from fastapi.testclient import TestClient
    import main
    import system_service as system
    monkeypatch.setattr(system.httpx, "AsyncClient", _fake_ollama([], ["qwen2.5:7b"]))
    with TestClient(main.app) as c:
        ok = c.put("/models/conversation/t1", json={"model": "qwen2.5:7b"})
        assert ok.status_code == 200 and ok.json()["model"] == "qwen2.5:7b"
        bad = c.put("/models/conversation/t1", json={"model": "notinstalled:1b"})
        assert bad.status_code == 400 and "not installed" in bad.json()["detail"]
        again = c.put("/models/conversation/t1", json={"model": "qwen2.5:7b"})
        assert again.json()["previous"] == "qwen2.5:7b"                     # the failed switch changed nothing
    i = APP.index("async function pickChatModel(name)")
    assert "state.chatModel = previous; renderModelChip(); toast(`Model not switched:" in APP[i:i + 1500]   # the page keeps the old one


def test_8_13_browser_recognition_is_never_enabled_silently():
    """Owner: browser recognition must be clearly identified as sending audio to Google or Microsoft; never enabled silently."""
    assert "The browser's built-in recognition (audio is sent to Google or Microsoft)" in HTML
    i = APP.index("$('#setVoiceEngine').addEventListener('change'")
    handler = APP[i:i + 700]
    assert "!confirm(SR_CONSENT_TEXT)" in handler and "e.target.value = 'local'; return;" in handler
    assert APP.count("store.set(VOICE_LS.srOk, '1')") == 2                    # the Settings question and the overlay's "Allow and listen"
    j = APP.index("function useBrowserVoice()")
    assert "store.set(VOICE_LS.srOk, '1');" in APP[j:j + 300]
    assert "if (plan.use === 'browser' && !srConsented()) { showVoiceSetup({ setup: 'consent' }); return; }" in APP
    assert "browser speech service (online: Google/Microsoft)" in APP          # the listening screen says where the audio goes
    assert "Google for Chrome, Microsoft for Edge" in APP
    assert "state.voiceEngine = store.get(VOICE_LS.engine) === 'browser' ? 'browser' : 'local';" in APP   # local by default


def test_8_13_memory_is_freed_when_no_window_is_open(data_root):
    import memory_saver as ms
    ms._windows.clear(); ms._state.update(empty_since=None, released=True, last_keep=0.0)
    ms.seen("a", "visible", now=100.0)
    assert not ms.should_release(now=110.0)
    ms.seen("b", "visible", now=101.0)
    ms.seen("a", "closed", now=120.0)
    assert not ms.should_release(now=150.0)                                # b is still open
    ms.seen("b", "closed", now=230.0)
    assert not ms.should_release(now=240.0)                                # a reload comes back within the grace
    assert ms.should_release(now=230.0 + ms.CLOSED_GRACE_S)
    ms._state["released"] = True
    assert not ms.should_release(now=400.0)                                # only once
    ms.seen("c", "visible", now=500.0)                                     # a window that vanished without goodbye
    assert not ms.should_release(now=600.0)
    assert ms.should_release(now=500.0 + ms.STALE_S + 1)
    assert ms.should_keep(True, now=1000.0) and not ms.should_keep(False, now=1000.0)
    ms._windows.clear()
    import transcribe
    transcribe._model, transcribe._loaded_name = object(), "base"
    assert transcribe.unload() is True and transcribe._model is None and transcribe.unload() is False
    main = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")
    assert '@app.post("/system/presence"' in main and "memory_saver.watch(stop_saver)" in main
    assert "function initMemorySaver()" in APP and "window.addEventListener('pagehide', () => presence('closed'));" in APP
    assert "export async function release()" in (ROOT / "frontend" / "ondevice.js").read_text(encoding="utf-8")
    vm = (ROOT / "android" / "app" / "src" / "main" / "java" / "ai" / "abhify" / "android" / "ui" / "AppViewModel.kt").read_text(encoding="utf-8")
    assert "fun appBackgrounded()" in vm and "g.engine.unload()" in vm and "generating.value || taskBusy.value != null || listening.value" in vm


def test_8_13_release_only_touches_this_apps_models(monkeypatch, data_root):
    import httpx
    import memory_saver as ms
    import system_service as system
    posts = []

    class Ps:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url): return _Resp({"models": [{"name": "qwen2.5:latest"}, {"name": "otherapp-model:7b"}]})
        async def post(self, url, json=None): posts.append(json); return _Resp({})
    monkeypatch.setattr(httpx, "AsyncClient", Ps)
    monkeypatch.setattr(system, "active_models", lambda: {"llm": "qwen2.5", "embed": "nomic-embed-text"})
    out = asyncio.run(ms.release())
    assert out["ollama"] == ["qwen2.5:latest"] and posts == [{"model": "qwen2.5:latest", "keep_alive": 0}]


def test_8_13_interruption_keeps_the_first_words():
    """The words said before the interruption was recognised start the new question (an in-memory ring, sent as WAV)."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, str(HERE / "js" / "preroll_harness.js"), str(ROOT / "frontend" / "app.js")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60, env=dict(os.environ))
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["kept_s"] >= 1.2 and r["kept_s"] < 1.3                         # about the last 1.2 s, never the whole answer time
    assert r["wav"]["riff"] == "RIFF" and r["wav"]["rate"] == 16000 and r["wav"]["samples"] == 16000   # 1 s at 48 kHz -> 1 s at 16 kHz
    assert abs(r["wav"]["first"] - round(0.5 * 32767)) <= 1
    assert "if (tap) startBargeCapture(ring.take(), ctx.sampleRate);" in APP
    assert "if (voice.bargeRec) { finishBargeCapture(discard); return; }" in APP


# --------------------------------------------------------------------------- reliability (8.13 checks)
def test_8_13_large_documents_are_embedded_in_batches_and_never_half_indexed():
    import knowledge

    class Store:
        def __init__(self, fail_at=None):
            self.calls, self.fail_at, self.deleted = [], fail_at, []
            outer = self

            class Col:
                def delete(self, ids): outer.deleted += ids
            self._collection = Col()

        def add_documents(self, part, ids):
            self.calls.append(len(part))
            if self.fail_at is not None and len(self.calls) >= self.fail_at:
                raise RuntimeError('dial tcp 127.0.0.1:4146: connectex: refused')
    s = Store()
    knowledge._add_in_batches(s, list(range(150)), [str(i) for i in range(150)], batch=64)
    assert s.calls == [64, 64, 22]                                         # never one giant request
    bad = Store(fail_at=3)                                                  # batch 3 fails twice (with its retry)
    import time as _t
    orig = _t.sleep; _t.sleep = lambda s: None
    try:
        with pytest.raises(RuntimeError):
            knowledge._add_in_batches(bad, list(range(300)), [str(i) for i in range(300)], batch=64)
    finally:
        _t.sleep = orig
    assert bad.deleted == [str(i) for i in range(128)]                      # what was added for this version is removed again


def test_8_13_ollama_errors_are_plain_sentences():
    import main
    import httpx
    assert main.friendly_upstream(httpx.ConnectError("All connection attempts failed")).startswith("Ollama isn't reachable.")
    assert main.friendly_upstream(RuntimeError('Post "http://127.0.0.1:4146/tokenize": dial tcp 127.0.0.1:4146: connectex: refused')).startswith("Ollama's model process stopped")
    assert main.friendly_upstream(httpx.ReadTimeout("timed out")).startswith("Ollama took too long")
    assert main.friendly_upstream(ValueError("The model 'x' is not installed.")) == "The model 'x' is not installed."


# --------------------------------------------------------------------------- owner's extras before 9.0 (8.13)
def test_8_13_large_upload_runs_in_the_background_with_progress(monkeypatch, data_root):
    import time as _time
    import knowledge

    def fake_add(data, filename, progress=None):
        for done in (64, 128, 150):
            progress(done, 150); _time.sleep(0.01)
        return {"filename": filename, "chunks": 150, "duplicate": False}
    monkeypatch.setattr(knowledge, "add_upload", fake_add)
    job = knowledge.start_upload_job(b"x" * 10, "big.txt")
    assert job["state"] == "indexing" and job["filename"] == "big.txt"
    for _ in range(200):
        if knowledge.UPLOAD_JOBS[job["id"]]["state"] != "indexing": break
        _time.sleep(0.01)
    j = knowledge.public_job(knowledge.UPLOAD_JOBS[job["id"]])
    assert j["state"] == "done" and j["chunks"] == 150 and j["percent"] == 100 and j["done"] == 150


def test_8_13_failed_background_upload_reports_a_plain_reason(monkeypatch, data_root):
    import time as _time
    import knowledge
    import main
    from fastapi.testclient import TestClient

    def boom(data, filename, progress=None):
        raise RuntimeError('Post "http://127.0.0.1:4146/tokenize": dial tcp 127.0.0.1:4146: connectex: refused')
    monkeypatch.setattr(knowledge, "add_upload", boom)
    with TestClient(main.app) as c:
        r = c.post("/knowledge/upload?background=true", files={"file": ("a.txt", b"hello world", "text/plain")})
        assert r.status_code == 200 and r.json()["state"] in ("indexing", "error")   # it may already have failed
        jid = r.json()["id"]
        for _ in range(200):
            j = c.get(f"/knowledge/upload/jobs/{jid}").json()
            if j["state"] != "indexing": break
            _time.sleep(0.01)
        assert j["state"] == "error" and j["error"].startswith("Ollama's model process stopped")
        assert any(x["id"] == jid for x in c.get("/knowledge/upload/jobs").json()["jobs"])
        assert c.get("/knowledge/upload/jobs/nope").status_code == 404
    assert "api('/knowledge/upload?background=true'" in APP and "function watchUpload(job)" in APP and 'id="kUploadJobs"' in HTML


def test_8_13_question_microphone_is_handed_to_the_interruption_watcher():
    i = APP.index("voice.mediaRec.onstop = async () => {")
    assert "if (voice.conversation && bargeOn() && !voice.discard) keepMic(stream); else stream.getTracks().forEach((t) => t.stop());" in APP[i:i + 600]
    assert "let kept = takeKeptMic();" in APP and "stream = kept ? kept.stream : await openMic();" in APP and "function micTap(stream)" in APP
    assert "const KEEP_MIC_MS = 20000;" in APP and "voice.keptTimer = setTimeout(releaseKeptMic, KEEP_MIC_MS)" in APP   # never left on
    assert "stopBargeIn(); voskStop(); releaseKeptMic();" in APP


def test_8_13_suggests_more_accurate_once_for_hindi():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    import tempfile
    js = r"""
const fs = require('fs'), vm = require('vm'); const src = fs.readFileSync(process.argv[2], 'utf8');
const i = src.indexOf('\nfunction suggestAccurate('); let k = src.indexOf('{', src.indexOf(')', i)), d = 0;
for (; k < src.length; k++) { if (src[k] === '{') d++; else if (src[k] === '}' && --d === 0) break; }
const ctx = { Boolean }; vm.createContext(ctx); vm.runInContext(src.slice(i, k + 1), ctx);
const base = { model: 'base' };
console.log(JSON.stringify([
  ctx.suggestAccurate(base, { text: 'नमस्ते', language: 'hi' }, null),
  ctx.suggestAccurate(base, { text: 'مجھے', language: 'ur' }, null),
  ctx.suggestAccurate(base, { text: 'hello', language: 'en' }, null),
  ctx.suggestAccurate(base, { text: 'नमस्ते', language: 'hi' }, '1'),
  ctx.suggestAccurate({ model: 'small' }, { text: 'नमस्ते', language: 'hi' }, null),
]));"""
    f = Path(tempfile.mkdtemp()) / "s.js"; f.write_text(js, encoding="utf-8")
    out = subprocess.run([node, str(f), str(ROOT / "frontend" / "app.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert json.loads(out.stdout.strip()) == [True, True, False, False, False]          # Hindi/Urdu on Standard, once
    assert "await chooseWhisper('small');" in APP and "if (voice.status && !voice.status.ready) downloadVoiceModel();" in APP
