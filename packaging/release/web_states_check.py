"""10.4.0-dev.2 validation: the standalone Web app's states, optimistic updates, keyboard, reduced motion, layout and offline
start, on a temp copy of a RELEASED web/standalone folder (or the source frontend with the platform set to web). Headless
Chrome; synthetic data only, in a throw-away browser profile.

  backend\\.venv\\Scripts\\python.exe packaging\\release\\web_states_check.py --web release\\Abhify.AI-10.4.0-dev.1\\web\\standalone --out <dir>
  ... --src .            (the source frontend, platform set to web)

The Web app has no backend: its data lives in the browser. A failed save is simulated the way it really fails there: the
browser's storage refuses the write (localStorage.setItem throws), so a lesson marked done must be put back and explained.
Writes <out>/web_states_check.json and <out>/shots/. Exit 1 when a check fails.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cdplib import Browser  # noqa: E402

WIDTHS = [360, 390, 430, 600, 768, 1024, 1280, 1440, 1920]
TABS = ["home", "chat", "study", "news", "more"]
ONLY: set[str] = set()
MEMS = ["Web memory A: prefers tea", "Web memory B: studies Python on weekdays", "Web memory C: favourite colour is teal",
        "वेब स्मृति: मुझे हिंदी में पढ़ना पसंद है"]
sys.path.insert(0, str(HERE.parent / "windows" / "sandbox"))
from sandbox_ui_check import AUDIT, CLS_INIT, MOTION  # noqa: E402  (the same measurements as the Sandbox check)


def serve(src_web: Path):
    tmp = Path(tempfile.mkdtemp(prefix="abhify-webstates-")) / "web"
    shutil.copytree(src_web, tmp)
    idx = (tmp / "index.html").read_text(encoding="utf-8")
    if 'content="desktop"' in idx:
        (tmp / "index.html").write_text(idx.replace('<meta name="abhify-platform" content="desktop">', '<meta name="abhify-platform" content="web">'), encoding="utf-8")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}/", httpd


class R:
    def __init__(self, out: Path):
        self.out, self.steps = out, {}
        (out / "shots").mkdir(parents=True, exist_ok=True)

    def step(self, n, ok, d=""):
        self.steps[n] = {"ok": bool(ok), "detail": d}
        print(("PASS " if ok else "FAIL ") + n, json.dumps(d, default=str, ensure_ascii=True)[:500], flush=True)

    def guard(self, n, fn):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            import traceback
            self.step(n, False, f"{type(e).__name__}: {e} {traceback.format_exc()[-600:]}")


def page(b, url, w=1366, h=900, wait=4.0):
    b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=w < 600)
    b.cdp("Page.navigate", url=url); time.sleep(wait)
    b.js("sessionStorage.setItem('abhify_intro','1'); try { localStorage.setItem('abhify_whatsnew_seen', WHATS_NEW.rev) } catch {}; "
         "document.querySelectorAll('dialog[open]').forEach((d) => d.close()); "
         # a blocking confirm/alert/prompt would freeze the page (and this check): answer No (never a download) and keep a note of it
         "window.__dialogs = []; window.confirm = (m) => (window.__dialogs.push('confirm: ' + m), false); "
         "window.alert = (m) => { window.__dialogs.push('alert: ' + m); }; window.prompt = (m) => (window.__dialogs.push('prompt: ' + m), null); 1")


def run(url: str, out: Path) -> R:
    r = R(out)
    b = Browser(tempfile.mkdtemp(prefix="abhify-webstates-prof-"), port=9397)
    try:
        page(b, url)
        r.step("web_platform", b.js("PLATFORM") == "web", b.js("PLATFORM"))

        def empty():
            b.js("switchTab('chat'); 1", wait=0.8)
            b.js("$('#chatHistoryBtn')?.click(); 1", wait=1.5)
            st = b.js("document.querySelector('#historyPop [data-state]')?.dataset.state || ''")
            r.step("history_is_explained_on_web", st == "unavailable", {"state": st, "text": (b.js("$('#historyPop')?.innerText") or "")[:160]})
            b.js("$('#chatHistoryBtn')?.click(); 1", wait=0.3)
            b.js("openMemory(); 1", wait=2.0)
            txt = b.js("$('#memoryList').innerText")
            r.step("memory_empty_state", "No memories yet" in txt, txt[:160])
        r.guard("empty_states", empty)

        def seed():
            for m in MEMS:
                b.js(f"(async () => {{ const od = await onDevice(); await od.local.addMemory({json.dumps(m)}, {{ category: 'fact', source_detail: 'added by you' }}); return 1; }})()")
            b.js("openMemory(); 1", wait=2.0)
            n = b.js("document.querySelectorAll('#memoryList .list-item[data-id]').length")
            r.step("memory_list_after_adding", n == len(MEMS), {"items": n})
            b.shot(str(out / "shots" / "web_memory.png"))
        r.guard("memory_list_after_adding", seed)

        def study():
            page(b, url)
            b.js("switchTab('study'); 1", wait=2.5)
            b.js("document.querySelector('#tab-study [data-s=courses], #tab-study [data-view=courses]')?.click(); 1", wait=1.5)
            tid = b.js("JSON.parse(localStorage.getItem('abhify.study.v1') || '{}'); document.querySelector('#tab-study [data-s=add-track]')?.dataset.track || ''")
            if not tid:
                tid = b.js("(async () => { const r = await fetch('study-tracks.json'); const j = await r.json(); const t = (j.tracks || j).find((x) => !x.hidden); return t.id; })()")
            cid = b.js(f"(async () => {{ const m = await import('./study-local.js'); const api = m.default || m; return null; }})()")
            # add the course the way the app's own button does (study-local answers /learn/courses on the Web)
            b.js(f"document.querySelector('#tab-study [data-s=add-track][data-track=\"{tid}\"]')?.click(); 1", wait=2.5)
            d = json.loads(b.js("localStorage.getItem('abhify.study.v1') || '{}'") or "{}")
            if not d.get("courses"):
                r.step("study_course_added", False, {"track": tid, "note": "add-track button not reachable"}); return
            cid = next(iter(d["courses"]))
            c = d["courses"][cid]
            r.step("study_course_added", True, {"course": cid})
            # a cached lesson (synthetic text) so no on-device model is needed to open it
            b.js(f"(() => {{ const d = JSON.parse(localStorage.getItem('abhify.study.v1')); d.courses['{cid}'].prefs = d.courses['{cid}'].prefs || {{}}; "
                 f"localStorage.setItem('abhify.study.v1', JSON.stringify(d)); return 1; }})()")
            b.js(f"document.querySelector('#tab-study [data-s=open-course][data-cid=\"{cid}\"]')?.click(); 1", wait=2.5)
            if b.js("!!document.querySelector('#sv-course [data-s=save-prefs]')"):
                b.js("(() => { const seen = new Set(); for (const i of document.querySelectorAll('#sv-course input[type=radio]')) { if (!seen.has(i.name)) { seen.add(i.name); i.click(); } } "
                     "document.querySelector('#sv-course [data-s=save-prefs]').click(); return 1; })()", wait=2.5)
            lid = b.js("document.querySelector('#sv-course [data-s=open-lesson]')?.dataset.lid || ''")
            if not lid:
                b.js("document.querySelector('#sv-course [data-s=ctab][data-tab=roadmap]')?.click(); 1", wait=1.0)
                lid = b.js("document.querySelector('#sv-course [data-s=open-lesson]')?.dataset.lid || ''")
            b.js(f"(() => {{ const d = JSON.parse(localStorage.getItem('abhify.study.v1')); d.lessons['{cid}/{lid}'] = {{ markdown: '## Synthetic lesson\\n\\nPut in by the Web check (no model here).', at: Date.now(), model: 'test' }}; "
                 f"localStorage.setItem('abhify.study.v1', JSON.stringify(d)); return 1; }})()")
            b.js(f"document.querySelector('#sv-course [data-s=open-lesson][data-lid=\"{lid}\"]')?.click(); 1", wait=2.5)
            btn = "document.querySelector('#sv-lesson [data-s=lesson-done]')"
            if not b.js(f"!!{btn}"):
                r.step("web_lesson_opens", False, {"lid": lid, "lesson_view": (b.js("$('#sv-lesson')?.innerText") or "")[:300],
                       "course_view": (b.js("$('#sv-course')?.innerText") or "")[:300], "dialogs": b.js("window.__dialogs || []")}); return
            r.step("web_lesson_opens", True, lid)
            done = lambda: bool(json.loads(b.js("localStorage.getItem('abhify.study.v1')"))["courses"][cid].get("done", []).count(lid))  # noqa: E731
            b.js(f"{btn}.click(); 1", wait=1.0)
            r.step("web_optimistic_lesson_done", b.js(f"{btn}.getAttribute('aria-pressed')") == "true" and done(), {"saved": done()})
            # the browser refuses the write -> put back, told, still done
            b.js("window.__ss = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'abhify.study.v1') throw new DOMException('quota', 'QuotaExceededError'); return window.__ss.call(this, k, v); }; 1")
            b.js(f"{btn}.click(); 1", wait=0.8)
            end = b.js(f"{btn}.getAttribute('aria-pressed')")
            t = b.js("(() => { const t = document.querySelector('#toast'); return t && !t.classList.contains('hidden') ? t.textContent : '' })()") or ""
            b.js("Storage.prototype.setItem = window.__ss; 1")
            b.shot(str(out / "shots" / "web_lesson_rollback.png"))
            r.step("web_optimistic_rollback_when_storage_refuses", end == "true" and "Nothing was changed" in t and done(), {"after_failure": end, "toast": t, "still_done": done()})
            b.js(f"{btn}.click(); 1", wait=1.0)
            r.step("web_lesson_undo", not done(), {"done": done()})
        if not ONLY or "study" in ONLY:
            r.guard("web_study", study)
            r.step("web_study_dialogs_seen", True, b.js("window.__dialogs || []"))
        if ONLY:
            return r

        def keyboard():
            page(b, url)
            res = {}
            for name in ["study", "news", "more"]:
                b.js(f"document.querySelector('.tab[data-tab={name}]').focus(); 1", wait=0.1)
                for t in ("keyDown", "keyUp"):
                    b.cdp("Input.dispatchKeyEvent", type=t, key="Enter", code="Enter", windowsVirtualKeyCode=13, nativeVirtualKeyCode=13, **({"text": "\r"} if t == "keyDown" else {}))
                time.sleep(1.2)
                res[name] = b.js("document.activeElement.tagName")
            r.step("web_keyboard_focus_to_heading", all(v in ("H1", "H2") for v in res.values()), res)
        r.guard("web_keyboard", keyboard)

        def motion():
            b.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
            page(b, url)
            rows = {}
            for t in TABS:
                b.js(f"switchTab('{t}'); 1", wait=0.9); rows[t] = b.js(MOTION)
            b.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "no-preference"}])
            r.step("web_reduced_motion", all(v["moving"] == 0 for v in rows.values()), rows)
        r.guard("web_reduced_motion", motion)

        def layout():
            rows, bad = {}, {}
            for w in WIDTHS:
                b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=900, deviceScaleFactor=1, mobile=w < 600)
                b.cdp("Page.navigate", url=url); time.sleep(4.0)                                  # first start at this width
                b.cdp("Page.navigate", url=url); time.sleep(0.15); b.js(CLS_INIT); time.sleep(4.0)
                cls = round(b.js("window.__cls"), 4)
                for t in TABS:
                    b.js(f"switchTab('{t}'); 1", wait=0.7)
                    a = b.js(AUDIT); rows[f"{w}/{t}"] = a
                    if a["overflow"] > 0 or a["small"] or a["unnamed"]:
                        bad[f"{w}/{t}"] = a
                rows[f"{w}/cls"] = cls
                if cls >= 0.1:
                    bad[f"{w}/cls"] = cls
                if w in (360, 768, 1920):
                    b.js("switchTab('home'); 1", wait=0.5); b.shot(str(out / "shots" / f"web_home_{w}.png"))
            r.step("web_responsive_and_stable_9_widths", not bad, {"bad": bad, "cls": {k: v for k, v in rows.items() if k.endswith('/cls')}})
        r.guard("web_layout", layout)

        def offline():
            page(b, url)
            sw = b.js("(async () => { try { await Promise.race([navigator.serviceWorker.ready, new Promise((_, j) => setTimeout(j, 8000))]); return !!navigator.serviceWorker.controller || true; } catch { return false; } })()")
            b.cdp("Page.reload"); time.sleep(3)                                       # controlled by the service worker now
            b.cdp("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1)
            b.cdp("Page.reload"); time.sleep(4)
            ok = b.js("!!document.querySelector('#tab-home') && document.body.innerText.length > 200")
            mem = b.js("(async () => { const od = await onDevice(); return ((await od.local.memories()) || []).length; })()")
            b.shot(str(out / "shots" / "web_offline.png"))
            b.cdp("Network.emulateNetworkConditions", offline=False, latency=0, downloadThroughput=-1, uploadThroughput=-1)
            r.step("web_starts_offline_with_data", sw and ok and mem == len(MEMS), {"service_worker": sw, "app_drawn": ok, "memories_offline": mem})
        r.guard("web_offline", offline)

        errs = [e for e in b.errors if "quota" not in e.lower() and "ERR_INTERNET_DISCONNECTED" not in e and "Failed to fetch" not in e]
        r.step("web_no_unexpected_console_errors", not errs, errs[:8])
    finally:
        try:
            b.proc.kill()
        except Exception:  # noqa: BLE001
            pass
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--web", help="a released web/standalone folder")
    ap.add_argument("--src", help="a source tree (its frontend, platform set to web)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="", help="comma-separated check groups (debugging)")
    a = ap.parse_args()
    global ONLY
    ONLY = {x for x in a.only.split(",") if x}
    folder = Path(a.web) if a.web else Path(a.src) / "frontend"
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    url, httpd = serve(folder)
    try:
        r = run(url, out)
    finally:
        httpd.shutdown()
    passed = sum(1 for s in r.steps.values() if s["ok"])
    (out / "web_states_check.json").write_text(json.dumps({"folder": str(folder), "passed": passed, "total": len(r.steps), "steps": r.steps},
                                                         indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    print(f"{passed}/{len(r.steps)} passed")
    return 0 if passed == len(r.steps) else 1


if __name__ == "__main__":
    sys.exit(main())
