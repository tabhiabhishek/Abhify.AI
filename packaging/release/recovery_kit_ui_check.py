"""10.4.0-dev.3: the Personal Recovery Kit, end to end through the real UI, in headless Chrome. Synthetic data only.

  backend\\.venv\\Scripts\\python.exe packaging\\release\\recovery_kit_ui_check.py --out <dir> [--src .]

Windows (desktop): a backend on a NEW temporary data folder (never %LOCALAPPDATA%\\AbhifyAI) with fake data; the kit is
made into a temporary "USB drive" folder through Settings > Privacy & data > Personal Recovery Kit (new Recovery Key,
shown, two groups typed back), then restored through the Restore wizard (preview, confirm) and applied as at the next
start into a SECOND, empty data folder (as after a Windows reinstall). Web: the same in the standalone Web app (four
downloads, then chosen again), into a fresh browser profile.

Checked: every step, the four files, the counts after restore, 24 px targets, no key in any request URL, console line or
page text after the wizard closed, no request leaving 127.0.0.1. Writes <out>/recovery_kit_ui_check.json and shots.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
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

ROOT = HERE.parents[1]
PY = ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
RES: dict = {"steps": {}}


def step(n, ok, d=""):
    RES["steps"][n] = {"ok": bool(ok), "detail": d}
    print(("PASS " if ok else "FAIL ") + n, json.dumps(d, default=str, ensure_ascii=True)[:400], flush=True)


def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def seed(root: Path):
    env = {**os.environ, "ABHIFY_DATA_DIR": str(root), "PYTHONDONTWRITEBYTECODE": "1"}
    code = ("import local_file_service as lfs, database as db, memory_service as mem\n"
            "lfs.ensure_layout(); db.migrate()\n"
            "c = mem.ensure_conversation(None, 'Fake kit check chat')\n"
            "mem.add_message(c, 'user', 'fake question'); mem.add_message(c, 'assistant', 'fake answer')\n"
            "mem.add_memory('Fake kit check memory one'); mem.add_memory('Fake kit check memory two')\n")
    subprocess.run([str(PY), "-c", code], cwd=ROOT / "backend", env=env, check=True)


def counts(root: Path) -> dict:
    import sqlite3
    con = sqlite3.connect(root / "data" / "abhify.db")
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("conversations", "messages", "memories")}   # fixed names
    finally:
        con.close()


def backend(root: Path, port: int):
    env = {**os.environ, "ABHIFY_DATA_DIR": str(root), "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.Popen([str(PY), "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT / "backend", env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    import urllib.request
    for _ in range(120):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2); return p
        except Exception:
            time.sleep(0.5)
    p.kill(); raise RuntimeError("backend didn't start")


def open_card(b, url):
    b.cdp("Emulation.setDeviceMetricsOverride", width=1280, height=900, deviceScaleFactor=1, mobile=False)
    b.goto(url, 5)
    b.js("sessionStorage.setItem('abhify_intro','1'); try { localStorage.setItem('abhify_whatsnew_seen', WHATS_NEW.rev) } catch {}; "
         "document.querySelectorAll('dialog[open]').forEach((d) => d.close()); window.confirm = () => false; window.prompt = () => null; 1")
    b.js("openSettings(); showSettingsCat('data'); 1", 1.5)
    return b.wait_for("document.querySelector('#rkCard [data-rk-open=create]')", 20)


def small_targets(b) -> list:
    return b.js("[...document.querySelectorAll('#rkSheet:not(.hidden) button, #rkSheet:not(.hidden) input, #rkCard button')]"
                ".filter((e) => e.offsetParent !== null && e.type !== 'hidden').map((e) => { const r = e.getBoundingClientRect(); "
                "return (r.height < 24 || r.width < 24) && !(e.type === 'radio' || e.type === 'checkbox') ? (e.textContent || e.name || e.type).trim().slice(0, 30) + ':' + Math.round(r.width) + 'x' + Math.round(r.height) : null; }).filter(Boolean)") or []


def make_kit_ui(b, out: Path, tag: str, usb: str | None) -> str:
    """Create wizard with a new Recovery Key. Returns the key (read from the screen, as the user would)."""
    b.js("document.querySelector('#rkCard [data-rk-open=create]').click(); 1", 1.5)
    if usb is not None:
        b.wait_for("document.querySelector('#rkBody form[data-rk-form=path] input')", 15)
        b.js(f"var f = document.querySelector('#rkBody form[data-rk-form=path]'); f.elements.path.value = {json.dumps(usb)}; f.requestSubmit(); 1", 1.5)
        ok = b.wait_for("document.querySelector('#rkBody [data-rk=use-dest]:not([disabled])')", 15)
        step(f"{tag}: destination folder can be chosen", ok)
        b.js("document.querySelector('#rkBody [data-rk=use-dest]').click(); 1", 1)
    b.wait_for("document.querySelector('#rkBody [data-rk=secret-next]')", 15)
    b.js("document.querySelector('#rkBody input[value=\"new-key\"]').click(); document.querySelector('#rkBody [data-rk=secret-next]').click(); 1", 2)
    key = b.wait_for("document.querySelector('#rkBody .rk-key')?.textContent", 15) or ""
    label = b.js("document.querySelector('#rkBody .rk-key')?.getAttribute('aria-label') || ''")
    groups = [key[i:i + 4] for i in range(0, len(key), 4)]
    step(f"{tag}: key shown once in 9 groups with a screen-reader label", len(groups) == 9 and "9 groups" in label, {"groups": len(groups)})
    b.shot(str(out / f"{tag}_key.png"))
    b.js("document.querySelector('#rkBody [data-rk=show-next]').click(); 1", 0.8)
    step(f"{tag}: can't go on before ticking 'written down'", "Tick the box" in (b.js("document.querySelector('#rkBody .rk-err')?.textContent || ''") or ""))
    b.js("document.querySelector('#rkWrote').click(); document.querySelector('#rkBody [data-rk=show-next]').click(); 1", 1)
    labels = b.js("[...document.querySelectorAll('#rkBody form[data-rk-form=confirm] label')].map((l) => l.textContent.trim())") or []
    idx = [int(s.split()[1]) - 1 for s in labels[:2]]
    step(f"{tag}: two groups from 1-8 asked (R4)", len(idx) == 2 and all(0 <= i <= 7 for i in idx) and idx[0] != idx[1], labels)
    b.js("var f = document.querySelector('#rkBody form[data-rk-form=confirm]'); f.elements.g1.value = 'ZZZZ'; f.elements.g2.value = 'ZZZZ'; f.requestSubmit(); 1", 1)
    step(f"{tag}: wrong groups are refused", "don't match" in (b.js("document.querySelector('#rkBody .rk-err')?.textContent || ''") or ""))
    b.js("document.querySelector('#rkBody [data-rk=back-show]')?.click(); 1", 0.5)
    b.js("document.querySelector('#rkWrote').click(); document.querySelector('#rkBody [data-rk=show-next]').click(); 1", 1)
    labels = b.js("[...document.querySelectorAll('#rkBody form[data-rk-form=confirm] label')].map((l) => l.textContent.trim())") or []
    idx = [int(s.split()[1]) - 1 for s in labels[:2]]
    b.js(f"var f = document.querySelector('#rkBody form[data-rk-form=confirm]'); f.elements.g1.value = {json.dumps(groups[idx[0]].lower())}; "
         f"f.elements.g2.value = {json.dumps(groups[idx[1]])}; f.requestSubmit(); 1", 1)
    done = b.wait_for("document.querySelector('#rkBody .rk-done')", 240)
    step(f"{tag}: kit made and reported only after the read-back check", done, b.js("document.querySelector('#rkBody')?.innerText?.slice(0, 300) || ''"))
    b.shot(str(out / f"{tag}_done.png"))
    step(f"{tag}: targets are at least 24 px", not small_targets(b), small_targets(b))
    b.js("document.querySelector('#rkBody [data-rk=close]').click(); 1", 1)
    return key


def restore_ui_windows(b, kit: str, key: str, tag: str, out: Path):
    b.js("document.querySelector('#rkCard [data-rk-open=restore]').click(); 1", 1.5)
    b.wait_for("document.querySelector('#rkBody form[data-rk-form=path] input')", 15)
    b.js(f"var f = document.querySelector('#rkBody form[data-rk-form=path]'); f.elements.path.value = {json.dumps(str(Path(kit).parent))}; f.requestSubmit(); 1", 1.5)
    name = Path(kit).name
    b.wait_for(f"document.querySelector('#rkBody [data-rk-kit$={json.dumps(name)}]')", 15)
    b.js(f"document.querySelector('#rkBody [data-rk-kit$={json.dumps(name)}]').click(); 1", 2)
    b.wait_for("document.querySelector('#rkBody form[data-rk-form=unlock]')", 15)
    b.js("var f = document.querySelector('#rkBody form[data-rk-form=unlock]'); f.elements.key.value = 'AAAA-AAAA-AAAA-AAAA-AAAA-AAAA-AAAA-AAAA-AAAA'; f.requestSubmit(); 1", 2)
    err = b.wait_for("document.querySelector('#rkBody .rk-err')?.textContent", 30) or ""
    step(f"{tag}: a wrong key is refused before anything is opened", "typo" in err or "wrong" in err or "Recovery Key" in err, err)
    b.js(f"var f = document.querySelector('#rkBody form[data-rk-form=unlock]'); f.elements.key.value = {json.dumps(key.lower())}; f.requestSubmit(); 1", 2)
    ok = b.wait_for("document.querySelector('#rkUnderstand')", 240)
    text = b.js("document.querySelector('#rkBody')?.innerText || ''") or ""
    step(f"{tag}: preview shows counts and what won't come back", ok and "2 messages" in text and "Not restored" in text, text[:400])
    b.shot(str(out / f"{tag}_preview.png"))
    b.js("document.querySelector('#rkBody [data-rk=do-restore]').click(); 1", 1)
    step(f"{tag}: nothing happens without ticking 'I understand'", "Tick the box" in (b.js("document.querySelector('#rkBody .rk-err')?.textContent || ''") or ""))
    b.js("document.querySelector('#rkUnderstand').click(); document.querySelector('#rkBody [data-rk=do-restore]').click(); 1", 3)
    staged = b.wait_for("/Restart Abhify.AI/.test(document.querySelector('#rkBody')?.innerText || '')", 60)
    step(f"{tag}: restore staged, restart required", staged)
    b.js("document.querySelector('#rkBody [data-rk=close]')?.click(); 1", 1)


def leaks(b, key: str) -> list:
    c = key.replace("-", "")
    forms = {key, c, c.lower(), key.lower()}
    page_text = b.js("document.body.innerText + document.body.innerHTML") or ""
    hits = [f"request:{u[:80]}" for u in b.requests if any(f in u for f in forms)]
    hits += [f"console:{x[:80]}" for x in b.console if any(f in x for f in forms)]
    hits += ["page text after close" for f in forms if f in page_text]
    hits += [f"outside 127.0.0.1: {u[:80]}" for u in b.requests if u.startswith("http") and "127.0.0.1" not in u]
    return hits


def windows(out: Path):
    tmp = Path(tempfile.mkdtemp(prefix="abhify-rkui-"))
    a, fresh, usb = tmp / "PC-A" / "AbhifyAI", tmp / "PC-B-after-reinstall" / "AbhifyAI", tmp / "usb-drive"
    usb.mkdir(parents=True)
    seed(a)
    before = counts(a)
    port = free_port(); srv = backend(a, port)
    b = Browser(str(tmp / "chrome-a"), port=free_port())
    try:
        url = f"http://127.0.0.1:{port}/"
        step("windows: the card is in Settings > Privacy & data", open_card(b, url))
        key = make_kit_ui(b, out, "windows", str(usb))
        kits = [p for p in usb.iterdir() if p.is_dir()]
        files = sorted(f.name for f in kits[0].iterdir()) if kits else []
        step("windows: one kit folder with exactly four files, no .part", len(kits) == 1 and len(files) == 4 and not kits[0].name.endswith(".part"), files)
        guide = (kits[0] / "AbhifyAI_Recovery_Guide.txt").read_text(encoding="utf-8") if kits else ""
        step("windows: the guide has no key", key.replace("-", "") not in guide.replace("-", "") and "Key ID" in guide)
        step("windows: no key leak, nothing outside this PC", not leaks(b, key), leaks(b, key))
    finally:
        b.close(); srv.kill(); srv.wait()
    # restore on a brand-new install (no secrets/, no Windows account keys from PC A), as after a reinstall
    seed(fresh)
    shutil.rmtree(fresh / "secrets", ignore_errors=True)
    port = free_port(); srv = backend(fresh, port)
    b = Browser(str(tmp / "chrome-b"), port=free_port())
    try:
        open_card(b, f"http://127.0.0.1:{port}/")
        # the fresh PC has its own seed data, so a safety copy is made first (a real restore over existing data)
        restore_ui_windows(b, str(kits[0]), key, "windows-restore", out)
        step("windows-restore: no key leak, nothing outside this PC", not leaks(b, key), leaks(b, key))
    finally:
        b.close(); srv.kill(); srv.wait()
    port = free_port(); srv = backend(fresh, port)                 # "the next start": the staged restore is applied
    srv.kill(); srv.wait()
    after = counts(fresh)
    step("windows-restore: after the restart the kit's data is there", after == before, {"before": before, "after": after})
    safety = list((fresh / "data" / "backups").glob("abhify-backup-pre-restore-*.abz"))
    step("windows-restore: the current data was saved as an encrypted safety copy first", len(safety) == 1, [p.name for p in safety])
    step("windows-restore: the kit wasn't changed", sorted(f.name for f in kits[0].iterdir()) == files)
    RES["windows_tmp"] = str(tmp)


def serve_web(src: Path):
    tmp = Path(tempfile.mkdtemp(prefix="abhify-rkweb-")) / "web"
    shutil.copytree(src / "frontend", tmp)
    idx = (tmp / "index.html").read_text(encoding="utf-8")
    (tmp / "index.html").write_text(idx.replace('<meta name="abhify-platform" content="desktop">', '<meta name="abhify-platform" content="web">'), encoding="utf-8")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}/", httpd


def web(src: Path, out: Path):
    url, httpd = serve_web(src)
    tmp = Path(tempfile.mkdtemp(prefix="abhify-rkweb-run-"))
    dl = tmp / "downloads"; dl.mkdir()
    b = Browser(str(tmp / "chrome-web-a"), port=free_port())
    try:
        b.cdp("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(dl))
        open_card(b, url)
        b.js("localStorage.setItem('abhify.kitcheck.v1', 'fake kit value'); localStorage.setItem('abhify_theme', 'dark'); "
             "window.showDirectoryPicker = undefined; 1")          # the download fallback (a folder picker can't be driven headless)
        key = make_kit_ui(b, out, "web", None)
        for _ in range(40):
            if len([f for f in dl.iterdir() if not f.name.endswith(".crdownload")]) >= 4:
                break
            time.sleep(0.5)
        files = sorted(f.name for f in dl.iterdir())
        step("web: four kit files downloaded", files == sorted(["AbhifyAI_Backup_Manifest.json", "AbhifyAI_Encrypted_Backup.abk",
                                                                  "AbhifyAI_Integrity_Report.txt", "AbhifyAI_Recovery_Guide.txt"]), files)
        step("web: no key leak, nothing outside this browser", not leaks(b, key), leaks(b, key))
    finally:
        b.close()
    kitdir = tmp / "kit"; shutil.copytree(dl, kitdir)
    dl2 = tmp / "downloads-b"; dl2.mkdir()
    b = Browser(str(tmp / "chrome-web-b"), port=free_port())                 # a fresh browser profile
    try:
        b.cdp("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(dl2))
        open_card(b, url)
        b.js("localStorage.setItem('abhify_theme', 'light'); 1")              # a different value: kept unless the kit's is chosen
        b.js("document.querySelector('#rkCard [data-rk-open=restore]').click(); 1", 1.5)
        b.wait_for("document.querySelector('#rkFiles')", 15)
        doc = b.cdp("DOM.getDocument")
        node = b.cdp("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#rkFiles")["nodeId"]
        b.cdp("DOM.setFileInputFiles", nodeId=node, files=[str(p) for p in sorted(kitdir.iterdir())])
        got = b.wait_for("document.querySelector('#rkBody form[data-rk-form=unlock]')", 20)
        step("web-restore: the chosen kit files are checked without the key", got, b.js("document.querySelector('#rkBody')?.innerText?.slice(0, 300) || ''"))
        b.js(f"var f = document.querySelector('#rkBody form[data-rk-form=unlock]'); f.elements.key.value = {json.dumps(key)}; f.requestSubmit(); 1", 2)
        ok = b.wait_for("document.querySelector('#rkUnderstand')", 120)
        text = b.js("document.querySelector('#rkBody')?.innerText || ''") or ""
        step("web-restore: preview with new / already here / different per category", ok and "Different" in text, text[:400])
        b.shot(str(out / "web_preview.png"))
        b.js("document.querySelector('#rkUnderstand').click(); document.querySelector('#rkBody [data-rk=do-restore]').click(); 1", 4)
        b.wait_for("/Restored/.test(document.querySelector('#rkBody')?.innerText || '')", 60)
        time.sleep(5)                                                             # the page reloads
        vals = b.js("({ kit: localStorage.getItem('abhify.kitcheck.v1'), theme: localStorage.getItem('abhify_theme') })") or {}
        step("web-restore: new items added, this browser's different value kept (D8)", vals.get("kit") == "fake kit value" and vals.get("theme") == "light", vals)
        safety = [f.name for f in dl2.iterdir()]
        step("web-restore: a safety backup of this browser was downloaded first", any(n.startswith("AbhifyAI_Safety_Backup_before_restore_") for n in safety), safety)
        step("web-restore: no key leak, nothing outside this browser", not leaks(b, key), leaks(b, key))
    finally:
        b.close(); httpd.shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--src", default=str(ROOT))
    ap.add_argument("--only", choices=["windows", "web"])
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for name, fn in (("windows", lambda: windows(out)), ("web", lambda: web(Path(a.src), out))):
        if a.only and a.only != name:
            continue
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            import traceback
            step(f"{name}: ran to the end", False, f"{type(e).__name__}: {e} {traceback.format_exc()[-800:]}")
    RES["ok"] = all(s["ok"] for s in RES["steps"].values())
    (out / "recovery_kit_ui_check.json").write_text(json.dumps(RES, indent=2), encoding="utf-8")
    print("OK" if RES["ok"] else "FAILED", sum(s["ok"] for s in RES["steps"].values()), "/", len(RES["steps"]))
    sys.exit(0 if RES["ok"] else 1)


if __name__ == "__main__":
    main()
