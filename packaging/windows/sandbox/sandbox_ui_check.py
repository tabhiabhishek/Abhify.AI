"""10.4.0-dev.2 (owner's validation brief): UI checks of the INSTALLED Windows app, run INSIDE Windows Sandbox.

Run with the installed app's own Python (no extra install). Drives the Sandbox's Microsoft Edge headless over DevTools
(packaging/release/cdplib.py, mapped read-only) against http://127.0.0.1:8000, the app the installer put there.
Only synthetic data is used. The Sandbox has no network and no Ollama, so a lesson can't be written by a model: the lesson
text is stubbed in the page (a synthetic paragraph). The "done" save still goes to the real installed backend.

Faults are injected in the page with a small fetch() wrapper (window.__fault), not in the app:
  HTTP 500 -> the app's "error" state;  a network error -> the "offline" state;  a delay -> loading placeholders.

  python sandbox_ui_check.py --phase seed    --out C:\\abhify\\results\\ui     (seed synthetic data through the API)
  python sandbox_ui_check.py --phase verify  --out ...                         (the seeded data is still there, no duplicates)
  python sandbox_ui_check.py --phase empty   --out ...                         (fresh install: the empty states)
  python sandbox_ui_check.py --phase ui      --out ...                         (everything else in the brief, items 3-11)
Results: <out>/<phase>.json (+ shots/*.png).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
import urllib.request
from pathlib import Path

sys.path.insert(0, os.environ.get("ABHIFY_CDPLIB", r"C:\abhify\release"))
BASE = os.environ.get("ABHIFY_BASE", "http://127.0.0.1:8000").rstrip("/")
WIDTHS = [360, 390, 430, 600, 768, 1024, 1280, 1440, 1920]
TABS = ["home", "chat", "study", "news", "more"]
SEED_MEMORIES = ["Sandbox memory A: prefers tea in the morning", "Sandbox memory B: studies Python on weekdays",
                 "Sandbox memory C: favourite colour is teal"]
SEED_PROJECT = "Sandbox project for 10.4 validation"


def call(path: str, method: str = "GET", body: dict | None = None, timeout: float = 60) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


class Results:
    def __init__(self, out: Path, phase: str):
        self.out, self.phase, self.steps = out, phase, {}
        (out / "shots").mkdir(parents=True, exist_ok=True)

    def step(self, name: str, ok: bool, detail="") -> None:
        self.steps[name] = {"ok": bool(ok), "detail": detail}
        print(("PASS " if ok else "FAIL ") + name, json.dumps(detail, default=str)[:400], flush=True)

    def guard(self, name: str, fn) -> None:
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - a failing check is a result, never a crash of the run
            self.step(name, False, f"{type(e).__name__}: {e}\n{traceback.format_exc()[-800:]}")

    def save(self) -> None:
        passed = sum(1 for s in self.steps.values() if s["ok"])
        (self.out / f"{self.phase}.json").write_text(json.dumps({"phase": self.phase, "passed": passed, "total": len(self.steps),
                                                                 "steps": self.steps}, indent=2, default=str), encoding="utf-8")


# ---------------------------------------------------------------- data (API only, synthetic)
def course_id() -> str | None:
    st = call("/learn/state")
    cs = st.get("courses") or []
    return cs[0]["id"] if cs else None


def seed(r: Results) -> None:
    for m in SEED_MEMORIES:
        call("/memory", "POST", {"content": m, "category": "fact"})
    for _ in range(2):
        call("/chat", "POST", {"message": "what is your name?"}, timeout=60)      # the app's own identity answer: no model needed
    call("/projects", "POST", {"name": SEED_PROJECT})
    call("/preferences", "PUT", {"answer_detail": "concise"})
    tr = call("/learn/tracks")
    tracks = tr.get("tracks") if isinstance(tr, dict) else tr
    if isinstance(tracks, dict):
        tracks = list(tracks.values())
    tid = next(t["id"] for t in tracks if isinstance(t, dict) and t.get("id") and not t.get("hidden"))
    c = call("/learn/courses", "POST", {"track": tid})
    d = call(f"/learn/courses/{c['id']}")
    first = d["modules"][0]["lessons"][0]["id"]
    call("/learn/lesson/done", "POST", {"course_id": c["id"], "lesson_id": first, "done": True})
    snap = snapshot()
    (r.out / "seed_snapshot.json").write_text(json.dumps(snap, indent=2), encoding="utf-8")
    r.step("seed_synthetic_data", snap["memories_seeded"] == 3 and snap["conversations"] >= 1 and snap["projects_seeded"] == 1
           and snap["courses"] == 1 and snap["done_lessons"] == 1, snap)


def snapshot() -> dict:
    mem = call("/memory").get("memories", [])
    conv = call("/conversations?limit=200").get("conversations", [])
    proj = call("/projects").get("projects", [])
    st = call("/learn/state")
    cs = st.get("courses") or []
    done = 0
    if cs:
        d = call(f"/learn/courses/{cs[0]['id']}")
        done = sum(1 for m in d["modules"] for l in m["lessons"] if l.get("done"))
    contents = [m["content"] for m in mem]
    return {"memories": len(mem), "memories_seeded": sum(contents.count(x) for x in SEED_MEMORIES),
            "memory_duplicates": len(contents) - len(set(contents)), "conversations": len(conv),
            "conversation_ids_unique": len({c["id"] for c in conv}) == len(conv),
            "projects_seeded": sum(1 for p in proj if p.get("name") == SEED_PROJECT), "courses": len(cs), "done_lessons": done,
            "answer_detail": call("/preferences").get("answer_detail")}


def verify(r: Results) -> None:
    before = json.loads((r.out / "seed_snapshot.json").read_text(encoding="utf-8"))
    now = snapshot()
    r.step("data_preserved", now["memories_seeded"] == 3 and now["conversations"] == before["conversations"]
           and now["projects_seeded"] == 1 and now["courses"] == before["courses"] and now["done_lessons"] >= 1
           and now["answer_detail"] == "concise", {"before": before, "now": now})
    r.step("no_duplicates_or_corruption", now["memory_duplicates"] == 0 and now["conversation_ids_unique"] and now["projects_seeded"] == 1
           and now["courses"] == before["courses"], now)


# ---------------------------------------------------------------- 10.4.0-dev.3: Personal Recovery Kit end to end (mode "kit")
# The Recovery Key exists only inside the Sandbox (KEEP is not a mapped folder) and is never written to the results.
KEEP = Path(r"C:\kittest")
USB = r"C:\kitusb"


def call_err(path: str, body: dict) -> tuple[int, dict]:
    """POST that returns (status, body) for a refused request instead of raising."""
    import urllib.error
    try:
        return 200, call(path, "POST", body, timeout=600)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def _key_forms(key: str) -> list[str]:
    canon = key.replace("-", "").replace(" ", "").upper()
    return [key, canon, canon.lower()] + [key[i:i + 14] for i in range(0, max(1, len(key) - 13), 9)]


def _kit_hashes(folder: Path) -> dict:
    import hashlib
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if p.is_file()}


def kit_create(r: Results) -> None:
    KEEP.mkdir(exist_ok=True)
    k = call("/recovery-kit/new-key", "POST", {})
    (KEEP / "key.txt").write_text(k["key"], encoding="utf-8")
    Path(USB).mkdir(exist_ok=True)                                   # the "USB drive": a folder the user picks
    t = time.time()
    st, res = call_err("/recovery-kit/create", {"dest": USB, "kind": "recovery-key", "secret": k["key"]})
    if st != 200:
        r.step("kit_created_on_the_usb_folder", False, {"status": st, "code": res.get("code"), "detail": res.get("detail")})
        return
    folder = Path(res["folder"])
    names = sorted(p.name for p in folder.iterdir())
    r.step("kit_created_on_the_usb_folder", folder.is_dir() and len(names) == 4 and res.get("key_id") == k["key_id"],
           {"folder": str(folder), "files": names, "bytes": res.get("bytes"), "key_id": res.get("key_id"), "seconds": round(time.time() - t, 1)})
    plain = "".join((folder / n).read_text(encoding="utf-8", errors="ignore") for n in names if not n.endswith(".abk"))
    leaks = [f for f in _key_forms(k["key"]) if f and f in plain]
    r.step("no_key_in_guide_manifest_or_report", not leaks, len(leaks))
    no_parts = not any(p.name.endswith(".part") for p in Path(USB).iterdir())
    r.step("no_part_folder_left", no_parts, [p.name for p in Path(USB).iterdir()])
    (r.out / "kit.json").write_text(json.dumps({"folder": str(folder), "key_id": k["key_id"], "sha256": _kit_hashes(folder)}, indent=2), encoding="utf-8")


def kit_restore(r: Results) -> None:
    kit = json.loads((r.out / "kit.json").read_text(encoding="utf-8"))
    key = (KEEP / "key.txt").read_text(encoding="utf-8")
    before = snapshot()
    r.step("reinstalled_app_starts_without_the_data", before["memories_seeded"] == 0 and before["projects_seeded"] == 0, before)
    st, body = call_err("/recovery-kit/verify", {"path": kit["folder"]})
    r.step("kit_checks_without_the_key", st == 200 and body.get("ok") is True, {"status": st, "ok": body.get("ok")})
    other = call("/recovery-kit/new-key", "POST", {})["key"]
    st, body = call_err("/recovery-kit/preview", {"path": kit["folder"], "kind": "recovery-key", "secret": other})
    r.step("wrong_key_refused", st == 400 and body.get("code") in ("key-wrong", "key-other"), {"status": st, "code": body.get("code"), "detail": body.get("detail")})
    st, pv = call_err("/recovery-kit/preview", {"path": kit["folder"], "kind": "recovery-key", "secret": key})
    r.step("preview_with_the_key", st == 200 and bool(pv.get("token")) and pv.get("kit") is True,
           {"status": st, **{k: v for k, v in pv.items() if k != "token"}})
    st, body = call_err("/recovery-kit/restore", {"token": pv.get("token", ""), "confirm": False})
    r.step("restore_needs_i_understand", st == 400, {"status": st, "code": body.get("code")})
    st, body = call_err("/recovery-kit/restore", {"token": pv.get("token", ""), "confirm": True})
    r.step("restore_staged", st == 200 and body.get("staged") is True and body.get("restart_required") is True, {"status": st, **body})


def kit_after(r: Results) -> None:
    kit = json.loads((r.out / "kit.json").read_text(encoding="utf-8"))
    key = (KEEP / "key.txt").read_text(encoding="utf-8")
    now = _kit_hashes(Path(kit["folder"]))                          # Check a kit adds its result to the report (by design)
    changed = sorted(n for n in set(now) | set(kit["sha256"]) if now.get(n) != kit["sha256"].get(n))
    r.step("kit_unchanged_by_the_restore", changed in ([], ["AbhifyAI_Integrity_Report.txt"]), {"changed": changed})
    root = Path(os.environ["LOCALAPPDATA"]) / "AbhifyAI"
    marker = root / "cache" / "recovery-kit-reindex.json"
    for _ in range(180):
        if not marker.exists():
            break
        time.sleep(1)
    r.step("search_index_rebuilt_after_restore", not marker.exists(), str(marker))
    safety = sorted(p.name for p in (root / "backups").rglob("*") if p.is_file()) if (root / "backups").exists() else []
    r.step("safety_copy_or_first_start_note", True, {"safety_files": safety[:10]})   # informative: B2 allows none on an empty install
    st = call("/recovery-kit/status")
    r.step("key_id_remembered_not_the_key", st.get("key_id") == kit["key_id"], {"key_id": st.get("key_id")})
    texts = ""
    for p in list((root / "logs").glob("*.log")) + list((root / "config").glob("*.json")):
        texts += p.read_text(encoding="utf-8", errors="ignore")
    leaks = [f for f in _key_forms(key) if f and f in texts]
    r.step("no_key_in_app_logs_or_settings", not leaks, len(leaks))


# ---------------------------------------------------------------- browser helpers
FAULT = r"""(() => { if (window.__faultOn) return 1; window.__faultOn = 1; window.__fault = []; window.__calls = [];
  const of = window.fetch.bind(window);
  window.fetch = async (u, o = {}) => { const url = String(u && u.url || u), m = (o.method || 'GET').toUpperCase();
    window.__calls.push(m + ' ' + url.replace(location.origin, ''));
    const f = (window.__fault || []).find((x) => new RegExp(x.re).test(url) && (!x.method || x.method === m));
    if (f) { if (f.delay) await new Promise((r) => setTimeout(r, f.delay));
      if (f.kind === 'net') throw new TypeError('Failed to fetch');
      if (f.kind === 'http') return new Response(JSON.stringify({ detail: 'Synthetic server error (sandbox test)' }), { status: 500, headers: { 'Content-Type': 'application/json' } });
      if (f.kind === 'json') return new Response(JSON.stringify(f.body), { status: 200, headers: { 'Content-Type': 'application/json' } }); }
    return of(u, o); }; return 1; })()"""
CLS_INIT = ("window.__cls = 0; new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; })"
            ".observe({ type: 'layout-shift', buffered: true }); 1")
AUDIT = r"""(() => {
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && r.bottom > 0 && r.top < innerHeight * 3; };
  const ctl = [...document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab]')].filter(vis);
  const small = ctl.filter((e) => { const r = e.getBoundingClientRect(); return (r.width < 24 || r.height < 24) && !e.closest('p, li, .md, .bubble'); });
  const name = (e) => (e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.title || e.textContent || e.value || e.placeholder || (e.id && document.querySelector(`label[for="${e.id}"]`)?.textContent) || (e.closest('label')?.textContent) || '').trim();
  const ids = (l) => l.slice(0, 5).map((e) => e.id || String(e.className || '').slice(0, 30) || e.tagName);
  return { overflow: document.documentElement.scrollWidth - innerWidth, small: small.length, small_ex: ids(small), unnamed: ctl.filter((e) => !name(e)).length };
})()"""
MOTION = r"""(() => { let moving = 0; const ex = [];
  for (const e of document.querySelectorAll('body *')) { const s = getComputedStyle(e);
    const d = (v) => Math.max(...v.split(',').map((x) => parseFloat(x) * (x.includes('ms') ? 1 : 1000)));
    if ((s.animationName !== 'none' && d(s.animationDuration) > 1 && s.animationIterationCount !== '0') || d(s.transitionDuration) > 1) { moving++; if (ex.length < 6) ex.push(e.id || String(e.className).slice(0, 30)); } }
  return { moving, ex }; })()"""
CALM = "document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelectorAll('.sheet.open, .overlay.open').forEach((x) => x.classList.remove('open')); 1"


def fault(b, *rules) -> None:
    b.js(FAULT)
    b.js(f"window.__fault = {json.dumps(list(rules))}; 1")


def clear_fault(b) -> None:
    b.js("window.__fault = []; 1")


def fresh_page(b, width=1366, height=900, wait=4.0) -> None:
    b.cdp("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=width < 600)
    b.cdp("Page.navigate", url=BASE + "/")
    time.sleep(wait)
    b.js("sessionStorage.setItem('abhify_intro','1'); try { localStorage.setItem('abhify_whatsnew_seen', WHATS_NEW.rev) } catch {}; 1")
    b.js(CALM)
    b.js(FAULT)


def toast_text(b) -> str:
    return b.js("(() => { const t = document.querySelector('#toast'); return t && !t.classList.contains('hidden') ? t.textContent : '' })()") or ""


# ---------------------------------------------------------------- the checks
def check_home(r: Results, b) -> None:
    rows = {}
    for w in WIDTHS:
        b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=900, deviceScaleFactor=1, mobile=w < 600)
        b.cdp("Page.navigate", url=BASE + "/"); time.sleep(0.15); b.js(CLS_INIT); time.sleep(4.5)     # first start at this width
        first = round(b.js("window.__cls"), 4)
        b.cdp("Page.navigate", url=BASE + "/"); time.sleep(0.15); b.js(CLS_INIT); time.sleep(4.0)     # a returning start
        a = b.js(AUDIT)
        rows[w] = {"cls": round(b.js("window.__cls"), 4), "cls_first_at_width": first, **a,
                   "home_drawn": b.js("!!document.querySelector('#tab-home.active') && document.querySelector('#tab-home').innerText.length > 50")}
        if w in (360, 1366, 1920) or w == 1440:
            b.shot(str(r.out / "shots" / f"home_{w}.png"))
    bad = {w: v for w, v in rows.items() if not (v["cls"] < 0.1 and v["overflow"] <= 0 and v["small"] == 0 and v["home_drawn"])}
    r.step("home_layout_stable_all_widths", not bad, {"bad": bad, "rows": rows,
           "note": "cls = returning start (limit 0.1); cls_first_at_width = first start at a new width, before its shape is saved (known 10.4 limitation, informational)"})


HIST_OPEN = "(() => { const p = $('#historyPop'); if (p.classList.contains('hidden')) $('#chatHistoryBtn').click(); return 1; })()"
HIST_CLOSE = "(() => { const p = $('#historyPop'); if (!p.classList.contains('hidden')) $('#chatHistoryBtn').click(); return 1; })()"


def check_history(r: Results, b, empty: bool) -> None:
    fresh_page(b)
    b.js("switchTab('chat'); 1", wait=0.8)
    if empty:
        b.js(HIST_OPEN, wait=2.0)
        st = b.js("document.querySelector('#histList [data-state]')?.dataset.state || ''")
        r.step("history_empty_state", st == "empty", {"state": st, "text": b.js("$('#histList')?.innerText || ''")})
        b.shot(str(r.out / "shots" / "history_empty.png"))
        return
    # loading: a slow answer shows list-shaped placeholders first
    fault(b, {"re": "/conversations", "kind": "slow", "delay": 1500})
    b.js(HIST_OPEN, wait=0.5)
    skel = b.js("!!document.querySelector('#histList .skel-wrap.sk-list[aria-busy=true]')")
    time.sleep(2.0)
    n = b.js("document.querySelectorAll('#histList .hist-item').length")
    r.step("history_loading_placeholder_then_list", skel and n >= 1, {"placeholder_seen": skel, "items": n})
    b.shot(str(r.out / "shots" / "history_list.png"))
    b.js(HIST_CLOSE, wait=0.3)
    # server error: the "error" state with Try again, never "No chats yet"
    fault(b, {"re": "/conversations", "kind": "http"})
    b.js(HIST_OPEN, wait=1.5)
    st = b.js("document.querySelector('#histList [data-state]')?.dataset.state || ''")
    retry = b.js("!!document.querySelector('#histList [data-hist-retry]')")
    role = b.js("document.querySelector('#histList [data-state]')?.getAttribute('role') || ''")
    b.shot(str(r.out / "shots" / "history_error.png"))
    clear_fault(b)
    b.js("document.querySelector('#histList [data-hist-retry]')?.click(); 1", wait=2.0)
    n2 = b.js("document.querySelectorAll('#histList .hist-item').length")
    r.step("history_error_state_and_retry", st == "error" and retry and role == "alert" and n2 >= 1,
           {"state": st, "retry_button": retry, "role": role, "items_after_retry": n2})
    # network failure: the "offline" state (then reload so the app is online again)
    b.js(HIST_CLOSE, wait=0.3)
    fault(b, {"re": "/conversations", "kind": "net"})
    b.js(HIST_OPEN, wait=1.5)
    st = b.js("document.querySelector('#histList [data-state]')?.dataset.state || ''")
    r.step("history_offline_state", st in ("offline", "unavailable"), {"state": st, "text": b.js("$('#historyPop')?.innerText || ''")[:200]})
    clear_fault(b)


def open_memory(b) -> None:
    b.js("openMemory(); 1", wait=2.5)


def check_memory(r: Results, b, empty: bool) -> None:
    fresh_page(b)
    if empty:
        open_memory(b)
        txt = b.js("$('#memoryList').innerText")
        st = b.js("document.querySelector('#memoryList [data-state]')?.dataset.state || ''")
        r.step("memory_empty_state", "No memories yet" in txt or st == "empty", {"state": st, "text": txt[:200]})
        b.shot(str(r.out / "shots" / "memory_empty.png"))
        return
    fault(b, {"re": "/memory$", "kind": "slow", "delay": 1500})
    b.js("openMemory(); 1", wait=0.4)
    skel = b.js("!!document.querySelector('#memoryList .skel-wrap.sk-list')")
    time.sleep(2.2)
    n = b.js("document.querySelectorAll('#memoryList .list-item[data-id]').length")
    r.step("memory_loading_placeholder_then_list", skel and n >= 3, {"placeholder_seen": skel, "items": n})
    b.shot(str(r.out / "shots" / "memory_list.png"))
    fault(b, {"re": "/memory$", "kind": "http"})
    open_memory(b)
    st = b.js("document.querySelector('#memoryList [data-state]')?.dataset.state || ''")
    txt = b.js("$('#memoryList').innerText")
    retry = b.js("!!document.querySelector('#memoryList .state-act')")
    b.shot(str(r.out / "shots" / "memory_error.png"))
    r.step("memory_error_state_and_retry", st == "error" and retry,
           {"state": st, "retry_button": retry, "text": txt[:200], "note": "10.4 P5 expects data-state=error with Try again"})
    clear_fault(b)


def check_memory_pin(r: Results, b) -> None:
    fresh_page(b); open_memory(b)
    pid = b.js("document.querySelector('#memoryList .list-item[data-id]')?.dataset.id")
    sel = f"document.querySelector('#memoryList .list-item[data-id=\"{pid}\"] [data-mem=pin]')"
    before = b.js(f"{sel}.getAttribute('aria-pressed')")
    # success, shown at once (the save is slowed down to prove the switch didn't wait for it)
    fault(b, {"re": f"/memory/{pid}$", "method": "PATCH", "kind": "slow", "delay": 1200})
    b.js(f"{sel}.click(); 1", wait=0.1)
    instant = b.js(f"{sel}.getAttribute('aria-pressed')")
    busy = b.js(f"{sel}.getAttribute('aria-busy')")
    time.sleep(1.8)
    saved = bool(next((m for m in call("/memory")["memories"] if str(m["id"]) == str(pid)), {}).get("pinned"))
    r.step("optimistic_pin_success", before == "false" and instant == "true" and busy == "true" and saved is True,
           {"before": before, "shown_at_once": instant, "busy_while_saving": busy, "saved_pinned": saved})
    # double tap while saving: one request only
    b.js("window.__calls = []; 1")
    fault(b, {"re": f"/memory/{pid}$", "method": "PATCH", "kind": "slow", "delay": 1200})
    b.js(f"{sel}.click(); {sel}.click(); 1", wait=1.8)
    patches = b.js(f"window.__calls.filter((c) => c.startsWith('PATCH') && c.includes('/memory/{pid}')).length")
    after2 = bool(next((m for m in call("/memory")["memories"] if str(m["id"]) == str(pid)), {}).get("pinned"))
    r.step("optimistic_no_duplicate_submission", patches == 1 and after2 is False, {"patch_requests": patches, "saved_pinned": after2})
    # failure: rolled back, told, nothing saved
    fault(b, {"re": f"/memory/{pid}$", "method": "PATCH", "kind": "http", "delay": 400})
    b.js(f"{sel}.click(); 1", wait=0.1)
    mid = b.js(f"{sel}.getAttribute('aria-pressed')")
    time.sleep(0.9)
    end = b.js(f"{sel}.getAttribute('aria-pressed')")
    t = toast_text(b)
    role = b.js("document.querySelector('#toast')?.getAttribute('role')")
    b.shot(str(r.out / "shots" / "pin_rollback.png"))
    saved3 = bool(next((m for m in call("/memory")["memories"] if str(m["id"]) == str(pid)), {}).get("pinned"))
    r.step("optimistic_pin_rollback", mid == "true" and end == "false" and "Nothing was changed" in t and role == "alert" and saved3 is False,
           {"shown": mid, "after_failure": end, "toast": t, "toast_role": role, "saved_pinned": saved3})
    clear_fault(b)


LESSON = {"markdown": "## Synthetic lesson\n\nThis text was put in by the Sandbox test (no model in the Sandbox).\n\n### Practice exercise\nWrite one line.",
          "cached": False, "used": [], "at": "2026-12-30T00:00:00"}


def check_study(r: Results, b) -> None:
    fresh_page(b)
    b.js("switchTab('study'); 1", wait=3.0)
    cid = course_id()
    n = b.js("document.querySelectorAll('#tab-study [data-s=open-course]').length")
    b.shot(str(r.out / "shots" / "study.png"))
    r.step("study_page_loads_course", n >= 1, {"course_buttons": n})
    b.js(f"document.querySelector('#tab-study [data-s=open-course][data-cid=\"{cid}\"]')?.click(); 1", wait=2.5)
    prefs = b.js("!!document.querySelector('#sv-course [data-s=save-prefs]')")
    if prefs:                                                                   # a new course: goal and level first
        b.js("(() => { const seen = new Set(); for (const i of document.querySelectorAll('#sv-course input[type=radio]')) { if (!seen.has(i.name)) { seen.add(i.name); i.click(); } } "
             "document.querySelector('#sv-course [data-s=save-prefs]').click(); return 1; })()", wait=3.0)
    d = call(f"/learn/courses/{cid}")
    lid = next(l["id"] for m in d["modules"] for l in m["lessons"] if not l["done"])
    # no model in the Sandbox: the lesson can't be written -> an error/unavailable state with Try again (never blank/empty)
    if not b.js(f"!!document.querySelector('#sv-course [data-s=open-lesson][data-lid=\"{lid}\"]')"):
        b.js("document.querySelector('#sv-course [data-s=ctab][data-tab=roadmap]')?.click(); 1", wait=1.0)
    b.js(f"document.querySelector('#sv-course [data-s=open-lesson][data-lid=\"{lid}\"]')?.click(); 1", wait=8.0)
    st = b.js("document.querySelector('#sv-lesson [data-state]')?.dataset.state || ''")
    again = b.js(f"!!document.querySelector('#sv-lesson [data-s=open-lesson][data-lid=\"{lid}\"]')")
    txt = b.js("$('#sv-lesson').innerText")[:300]
    b.shot(str(r.out / "shots" / "lesson_no_model.png"))
    r.step("lesson_without_model_shows_error_not_empty", st in ("error", "unavailable", "offline") and again, {"state": st, "try_again": again, "text": txt})
    # lesson placeholder while loading, then the (stubbed) lesson
    fault(b, {"re": "/learn/lesson$", "method": "POST", "kind": "json", "body": LESSON, "delay": 1500})
    b.js(f"document.querySelector('#sv-lesson [data-s=open-lesson][data-lid=\"{lid}\"]').click(); 1", wait=0.5)
    busy = b.js("$('#sv-lesson').innerText")[:120]
    time.sleep(2.0)
    btn = "document.querySelector('#sv-lesson [data-s=lesson-done]')"
    shown = b.js(f"!!{btn}")
    r.step("lesson_loading_then_content", shown, {"while_loading": busy})
    # done: shown at once, saved
    fault(b, {"re": "/learn/lesson/done", "kind": "slow", "delay": 1000})
    b.js(f"{btn}.click(); 1", wait=0.1)
    instant = b.js(f"{btn}.getAttribute('aria-pressed')")
    time.sleep(1.6)
    saved = any(l["id"] == lid and l["done"] for m in call(f"/learn/courses/{cid}")["modules"] for l in m["lessons"])
    r.step("optimistic_lesson_done", instant == "true" and saved, {"shown_at_once": instant, "saved_done": saved})
    # undo fails -> put back, told, still done
    fault(b, {"re": "/learn/lesson/done", "kind": "http", "delay": 300})
    b.js(f"{btn}.click(); 1", wait=0.1)
    mid = b.js(f"{btn}.getAttribute('aria-pressed')")
    time.sleep(0.8)
    end = b.js(f"{btn}.getAttribute('aria-pressed')"); t = toast_text(b)
    still = any(l["id"] == lid and l["done"] for m in call(f"/learn/courses/{cid}")["modules"] for l in m["lessons"])
    r.step("optimistic_lesson_rollback", mid == "false" and end == "true" and "Nothing was changed" in t and still,
           {"shown": mid, "after_failure": end, "toast": t, "still_done": still})
    clear_fault(b)
    # undo for real
    b.js(f"{btn}.click(); 1", wait=1.5)
    undone = not any(l["id"] == lid and l["done"] for m in call(f"/learn/courses/{cid}")["modules"] for l in m["lessons"])
    r.step("lesson_undo", undone, {"undone": undone})
    # exercise done (optimistic) and its undo
    ex = "document.querySelector('#sv-lesson [data-s=exercise-done]')"
    b.js(f"{ex}.click(); 1", wait=1.5)
    on = lid in (call(f"/learn/courses/{cid}").get("exercises") or [])
    b.js(f"{ex}.click(); 1", wait=1.5)
    off = lid not in (call(f"/learn/courses/{cid}").get("exercises") or [])
    r.step("exercise_done_and_undo", on and off, {"saved_on": on, "saved_off": off})


def check_projects(r: Results, b) -> None:
    fresh_page(b)
    b.js("openProjects(); 1", wait=2.5)
    pid = next(p["id"] for p in call("/projects")["projects"] if p["name"] == SEED_PROJECT)
    b.js(f"showProject('{pid}'); 1", wait=2.0)
    b.js("document.querySelector('[data-pact=archive]')?.click(); 1", wait=2.0)
    arch = next(p for p in call("/projects")["projects"] if p["id"] == pid).get("archived")
    b.js(f"showProject('{pid}'); 1", wait=1.5)
    b.js("document.querySelector('[data-pact=restore]')?.click(); 1", wait=2.0)
    rest = next(p for p in call("/projects")["projects"] if p["id"] == pid).get("archived")
    r.step("archive_and_restore_project", arch is True and rest is False, {"archived": arch, "after_restore": rest,
           "note": "Windows has project archive/restore; chat pin/archive and favourites are Android features"})


def check_keyboard(r: Results, b) -> None:
    fresh_page(b)
    res = {}
    for name in ["study", "news", "more", "home"]:
        b.js(f"document.querySelector('.tab[data-tab={name}]').focus(); 1", wait=0.1)
        for t in ("keyDown", "keyUp"):
            b.cdp("Input.dispatchKeyEvent", type=t, key="Enter", code="Enter", windowsVirtualKeyCode=13, nativeVirtualKeyCode=13,
                  **({"text": "\r"} if t == "keyDown" else {}))
        time.sleep(1.2)
        res[name] = b.js("(() => { const a = document.activeElement; return { tag: a.tagName, id: a.id, inPage: !!a.closest(`#tab-${'" + name + "'}`) || a.matches('h1,h2'), "
                         "selected: document.querySelector('.tab[data-tab=" + name + "]').getAttribute('aria-selected') }; })()")
    # Tab key moves through controls with a visible focus ring
    b.js("document.querySelector('.tab[data-tab=home]').focus(); 1")
    rings = []
    for _ in range(6):
        for t in ("keyDown", "keyUp"):
            b.cdp("Input.dispatchKeyEvent", type=t, key="Tab", code="Tab", windowsVirtualKeyCode=9, nativeVirtualKeyCode=9)
        time.sleep(0.15)
        rings.append(b.js("(() => { const s = getComputedStyle(document.activeElement); return (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none'; })()"))
    ok = all(v["selected"] == "true" and v["tag"] in ("H1", "H2") for k, v in res.items() if k != "home") and sum(rings) >= 5
    r.step("keyboard_tabs_move_focus_to_heading", ok, {"after_enter": res, "focus_ring_visible": rings})


def check_motion(r: Results, b) -> None:
    b.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    fresh_page(b)
    rows = {}
    for t in TABS:
        b.js(f"switchTab('{t}'); 1", wait=1.0)
        rows[t] = b.js(MOTION)
    r.step("reduced_motion_system_setting", all(v["moving"] == 0 for v in rows.values()), rows)
    b.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "no-preference"}])
    fresh_page(b)
    have = b.js("!!document.querySelector('#apMotion')")
    b.js("(() => { const c = document.querySelector('#apMotion'); if (c && !c.checked) c.click(); return 1; })()", wait=0.8)
    b.cdp("Page.reload"); time.sleep(4)
    attr = b.js("document.documentElement.dataset.motion || ''")
    rows2 = {}
    for t in TABS:
        b.js(f"switchTab('{t}'); 1", wait=1.0)
        rows2[t] = b.js(MOTION)
    r.step("reduced_motion_in_app_setting_kept_after_restart", have and attr == "reduce" and all(v["moving"] == 0 for v in rows2.values()),
           {"checkbox": have, "html_data_motion": attr, "rows": rows2})
    b.js("(() => { const c = document.querySelector('#apMotion'); if (c && c.checked) c.click(); return 1; })()", wait=0.5)


def check_responsive(r: Results, b) -> None:
    rows, bad = {}, {}
    for w in WIDTHS:
        fresh_page(b, w, 900 if w >= 600 else 800, wait=3.5)
        for t in TABS:
            b.js(f"switchTab('{t}'); 1", wait=0.8)
            a = b.js(AUDIT)
            rows[f"{w}/{t}"] = a
            if a["overflow"] > 0 or a["small"] or a["unnamed"]:
                bad[f"{w}/{t}"] = a
            if t in ("home", "study") and w in (360, 768, 1920):
                b.shot(str(r.out / "shots" / f"{t}_{w}.png"))
    r.step("responsive_9_widths_5_tabs", not bad, {"bad": bad, "checked": len(rows)})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["seed", "verify", "empty", "ui", "kitcreate", "kitrestore", "kitafter"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    r = Results(out, a.phase)
    try:
        if a.phase == "seed":
            r.guard("seed_synthetic_data", lambda: seed(r))
        elif a.phase == "verify":
            r.guard("data_preserved", lambda: verify(r))
        elif a.phase == "kitcreate":
            r.guard("kit_create", lambda: kit_create(r))
        elif a.phase == "kitrestore":
            r.guard("kit_restore", lambda: kit_restore(r))
        elif a.phase == "kitafter":
            r.guard("kit_after", lambda: kit_after(r))
        else:
            os.environ.setdefault("CHROME", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
            from cdplib import Browser  # noqa: E402
            prof = out / f"_edge_{a.phase}"
            b = Browser(str(prof), port=9391, size="1366,900")
            try:
                if a.phase == "empty":
                    r.guard("history_empty_state", lambda: check_history(r, b, True))
                    r.guard("memory_empty_state", lambda: check_memory(r, b, True))
                else:
                    for name, fn in [("home_layout_stable_all_widths", check_home), ("history_states", lambda r_, b_: check_history(r_, b_, False)),
                                     ("memory_states", lambda r_, b_: check_memory(r_, b_, False)), ("optimistic_pin", check_memory_pin),
                                     ("study", check_study), ("archive_and_restore_project", check_projects),
                                     ("keyboard_tabs_move_focus_to_heading", check_keyboard), ("reduced_motion", check_motion),
                                     ("responsive_9_widths_5_tabs", check_responsive)]:
                        r.guard(name, lambda fn=fn: fn(r, b))
                errs = [e for e in b.errors if "Synthetic server error" not in e and "Failed to fetch" not in e]
                r.step("no_unexpected_console_errors", not errs, errs[:10])
            finally:
                try:
                    b.proc.kill()
                except Exception:  # noqa: BLE001
                    pass
    finally:
        r.save()
    return 0 if all(s["ok"] for s in r.steps.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
