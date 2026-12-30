"""10.2.0-dev.2 (owner-approved P1-P5): Home refreshes, wake-word polling, Study returns, background hardware checks and
the Performance Center. Temp data folders only; nothing reaches the network (Ollama and the internet probe are faked)."""
import asyncio
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

import system_service as system

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend" / "study-ui.js").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- P4: hardware facts off the event loop
@pytest.fixture
def slow_hw(monkeypatch, data_root):
    """A hardware read that takes 0.4 s in its worker thread and counts how often it ran."""
    calls = {"n": 0, "threads": set()}

    def collect():
        calls["n"] += 1
        calls["threads"].add(threading.current_thread().name)
        time.sleep(0.4)
        return {"cpu_name": "Test CPU", "gpus": [], "cuda_whisper": False, "data_free_gb": 10.0, "data_used_mb": 1.5,
                "models_free_gb": 10.0, "packages": {}, "measured_at": time.time()}
    monkeypatch.setattr(system, "_hw_collect", collect)
    monkeypatch.setattr(system, "_HW", {"data": None, "task": None})
    return calls


def test_hardware_is_read_once_for_concurrent_callers_and_cached(slow_hw):
    async def go():
        first = await asyncio.gather(*[system.hardware() for _ in range(10)])
        again = await system.hardware()
        return first, again
    first, again = asyncio.run(go())
    assert slow_hw["n"] == 1                                   # ten callers, one read
    assert all(r["cached"] is False for r in first) and again["cached"] is True and again["age_s"] < system.HW_TTL_S
    assert "MainThread" not in slow_hw["threads"]              # read in a worker thread


def test_stale_hardware_answers_at_once_and_refreshes_in_the_background(slow_hw, monkeypatch):
    async def go():
        await system.hardware()
        system._HW["data"]["measured_at"] -= system.HW_TTL_S + 1         # now stale
        t = time.perf_counter()
        r = await system.hardware()
        quick = time.perf_counter() - t
        await system._HW["task"]                                          # the refresh it started
        return r, quick, await system.hardware()
    r, quick, after = asyncio.run(go())
    assert r["cached"] is True and r.get("refreshing") is True and r["age_s"] > system.HW_TTL_S
    assert quick < 0.2 and slow_hw["n"] == 2
    assert after["cached"] is True and after["age_s"] < 5


def test_fresh_measures_again(slow_hw):
    async def go():
        await system.hardware()
        return await system.hardware(fresh=True)
    r = asyncio.run(go())
    assert r["cached"] is False and slow_hw["n"] == 2


def test_the_event_loop_keeps_running_during_a_hardware_read(slow_hw):
    async def go():
        gaps, last, stop = [], time.perf_counter(), False

        async def ticker():
            nonlocal last
            while not stop:
                await asyncio.sleep(0.01)
                now = time.perf_counter(); gaps.append(now - last); last = now
        t = asyncio.create_task(ticker())
        await system.hardware(fresh=True)
        stop = True; await t
        return max(gaps)
    assert asyncio.run(go()) < 0.15                            # before 10.2 the read ran on the loop (0.4 s here)


def test_api_stays_responsive_while_diagnostics_read_the_hardware(slow_hw, migrated, monkeypatch):
    import httpx
    import main

    async def ollama():
        return {"reachable": False, "models": []}
    monkeypatch.setattr(system, "ollama_status", ollama)
    monkeypatch.setattr(system, "internet_available", lambda: False)

    async def go():
        tr = httpx.ASGITransport(app=main.app, client=("127.0.0.1", 50000))
        async with httpx.AsyncClient(transport=tr, base_url="http://127.0.0.1") as c:
            t0 = time.perf_counter()
            diag = asyncio.create_task(c.get("/system/diagnostics?fresh=1"))
            await asyncio.sleep(0.05)
            r = await c.get("/preferences")
            quick = time.perf_counter() - t0
            d = await diag
            return r.status_code, quick, d.json(), time.perf_counter() - t0
    status, quick, d, total = asyncio.run(go())
    assert status == 200 and quick < 0.35 < total               # /preferences didn't wait for the 0.4 s hardware read
    assert d["hardware_cached"] is False and d["hardware_age_s"] < 5 and "hardware_measured_at" in d
    assert d["gpus"] == [] and d["disk"]["data_used_mb"] == 1.5


def test_no_nvidia_smi_means_no_gpu_and_no_error(monkeypatch):
    monkeypatch.setattr(system.shutil, "which", lambda name: None)
    assert system.detect_gpus() == []


def test_hardware_read_only_reads(data_root, monkeypatch):
    """The real reader (not faked): sizes only; nothing in the data folder changes."""
    root = system.lfs.root(); root.mkdir(parents=True, exist_ok=True)
    (system.lfs.data_dir()).mkdir(parents=True, exist_ok=True)
    (system.lfs.data_dir() / "note.txt").write_text("hello", encoding="utf-8")
    before = sorted((p.relative_to(root).as_posix(), p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file())
    monkeypatch.setattr(system, "detect_gpus", lambda: [])
    monkeypatch.setattr(system, "_cuda_for_whisper", lambda: False)
    hw = system._hw_collect()
    after = sorted((p.relative_to(root).as_posix(), p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file())
    assert before == after and hw["data_used_mb"] is not None and hw["gpus"] == []


# --------------------------------------------------------------------------- P5: the server's numbers
def test_perf_center_endpoint_is_local_numbers_only(slow_hw, migrated):
    from fastapi.testclient import TestClient
    import main
    with TestClient(main.app) as c:
        r = c.get("/system/perf-center").json()
    assert set(r) >= {"server_ready_seconds", "server_memory_mb", "data_used_mb", "data_free_gb", "gpus", "hardware_age_s", "hardware_cached", "sampled_at"}
    assert r["server_memory_mb"] > 0 and (r["server_ready_seconds"] is None or r["server_ready_seconds"] > 0)
    assert "data_root" not in r and "path" not in json.dumps(r)            # sizes, not where files are


def test_perf_center_route_is_this_computer_only():
    import companion
    import main
    assert "/system/perf-center" not in companion.OPEN_API
    route = next(r for r in main.app.routes if getattr(r, "path", "") == "/system/perf-center")
    assert any(getattr(d.dependency, "__name__", "") == "local_only" for d in route.dependencies)


# --------------------------------------------------------------------------- P2: no watchdog while the wake word is off
def test_wake_watchdog_runs_only_while_the_wake_word_is_on(monkeypatch):
    import wakeword
    eng = wakeword.Engine()
    started = []
    monkeypatch.setattr(eng, "_ensure_watch", lambda: started.append(1))
    monkeypatch.setattr(wakeword, "settings", lambda: {**wakeword.DEFAULTS, "enabled": False})
    eng.heartbeat(True)
    assert started == [] and eng.last_visible > 0               # the page is seen; nothing is started, no microphone
    monkeypatch.setattr(wakeword, "settings", lambda: {**wakeword.DEFAULTS, "enabled": True})
    eng.heartbeat(True)
    assert started == [1]


def test_wake_watchdog_ends_at_once_when_turned_off(monkeypatch):
    import wakeword
    eng = wakeword.Engine()
    monkeypatch.setattr(wakeword, "settings", lambda: {**wakeword.DEFAULTS, "enabled": False})
    t = threading.Thread(target=eng._loop, daemon=True); t.start(); t.join(2)
    assert not t.is_alive()                                     # used to keep looping while a page was visible


def test_page_polls_wake_status_adaptively():
    assert "const WAKE_FAST_MS = 1000, WAKE_IDLE_MS = 15000;" in APP
    body = APP[APP.index("function wakeDelay()"):APP.index("/** After a wake-started interaction ends")]
    assert "settings?.enabled" in body and "wake.active" in body and "wake.testing" in body and "#settingsSheet" in body
    assert "setInterval(() => { if (!document.hidden) wakeTick(); }, 1000)" not in APP   # the old fixed 1 s loop
    assert "clearTimeout(wake.poll)" in body                    # one timer only


# --------------------------------------------------------------------------- P1: Home
def test_home_redraws_only_what_changed():
    on = APP[APP.index("function setOnline(on, health)"):APP.index("updateOrb();", APP.index("function setOnline(on, health)"))]
    assert "if (current === 'home') { if (on !== was) refreshHome(true); else if (changed) renderHomeStatus(); else if (health) refreshHome(false); }" in on
    assert "renderHome();" not in on.split("loadModels().then")[1].split("\n")[0] or "renderHomeStatus()" in on
    assert "const HOME_TTL = 60000;" in APP and "homeLoad.running" in APP and "homeLoad.again" in APP
    assert "function renderHome() { return refreshHome(true); }" in APP          # actions that change a card still reload at once
    assert "if (name === 'home') refreshHome(false);" in APP
    assert "dataChangedAt = Date.now()" in APP and "NOT_A_CHANGE" in APP


# --------------------------------------------------------------------------- P3: Study
def test_study_returns_without_placeholders_and_keeps_its_place():
    assert "window.studyShow = () => returnTo(S.view || 'today');" in STUDY
    ret = STUDY[STUDY.index("function returnTo(view)"):STUDY.index("/* ---------- navigation ---------- */")]
    assert "show(view, true)" in ret and "userEdited(el)" in ret and "el.innerHTML !== el._dom" in ret
    assert "STUDY_TTL = 60000, STUDY_MIN_GAP = 3000" in STUDY
    for fn in ("renderToday", "renderCourses", "renderCustom", "renderMcqs", "renderProgress"):
        assert re.search(rf"async function {fn}\(quiet = false\)", STUDY), fn
    assert "async function renderStories(editId = null, quiet = false)" in STUDY and "async function renderPlan(forceForm = false, quiet = false)" in STUDY and "async function renderMock(sid = null, quiet = false)" in STUDY
    assert len(re.findall(r"if \(!quiet\) el\.innerHTML = skeleton", STUDY)) >= 7     # no placeholder over valid content
    assert "TAB_SCROLL[name]" in APP


# --------------------------------------------------------------------------- P5: the Performance Center (Windows/Web)
def test_performance_center_frontend():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    for el in ("perfApp", "perfApi", "perfBrowser", "perfHistory", "perfHistClear", "perfRefresh", "perfComputer", "perfStats", "perfSpeedClear"):
        assert f'id="{el}"' in html, el
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'./perf-ui.js'" in sw and "'./perf-core.js'" in sw
    for f in ("perf-ui.js", "perf-core.js"):
        src = (ROOT / "frontend" / f).read_text(encoding="utf-8")
        assert "http" not in src.replace("http://x", "") and "fetch(" not in src and "sendBeacon" not in src, f   # nothing sent anywhere
    ui = (ROOT / "frontend" / "perf-ui.js").read_text(encoding="utf-8")
    assert "Not available" in ui and "performance.memory" in ui
    assert "const PERF = { buf: null" in APP and "addEventListener('pagehide', perfFlush)" in APP


def test_performance_core_in_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    out = subprocess.run([node, str(HERE / "js" / "perf_harness.js"), str(ROOT / "frontend")], capture_output=True, text=True,
                         encoding="utf-8", timeout=120)
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert not res["failed"], res["failed"]
    assert res["passed"] >= 27
