"""Assembles release/Abhify.AI-<version>/ from already-built and already-tested artifacts.

A NEW folder only: refuses to run when it exists (earlier releases are never touched). Copies the Android APK(s), the Windows
installer (from dist/windows/<version>/) and a portable copy (build/windows/staging + launchers), the standalone Web app (frontend
with abhify-platform=web), writes SHA256SUMS.txt per platform and manifests/release-manifest.json. Release documents are copied by
--docs (any number of files). Nothing is signed, committed, published or uploaded.

  py -3.11 packaging/release/make_release.py --version 9.2.0-dev.6 --version-code 9020006 \
      --optimized-apk build/release-checks/9.2.0-dev.6/app-optimized.apk --debug-apk build/release-checks/9.2.0-dev.6/app-debug.apk \
      --kind-file build/release-checks/9.2.0-dev.6/kind.txt --permissions "unchanged vs 9.2.0-dev.5 (10)" --docs CHANGELOG.md README.md ...
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def walk(base):
    return sorted(os.path.relpath(os.path.join(r, f), base) for r, _, fs in os.walk(base) for f in fs)


a = argparse.ArgumentParser()
a.add_argument("--version", required=True)
a.add_argument("--version-code", type=int, required=True)
a.add_argument("--debug-apk", required=True)
a.add_argument("--optimized-apk")
a.add_argument("--kind-file", required=True, help="text file: what this build is (written into the manifest)")
a.add_argument("--permissions", required=True, help="the Android permissions note for the manifest")
a.add_argument("--baseline", default="release/Abhify.AI-9.0.0 (validated) and every earlier release folder (all untouched)")
a.add_argument("--db-schema", default="7")
a.add_argument("--android-db-schema", default="17")
a.add_argument("--docs", nargs="*", default=[])
o = a.parse_args()
V, VC = o.version, o.version_code
R = os.path.join(ROOT, "release", f"Abhify.AI-{V}")
if os.path.exists(R):
    sys.exit(f"{R} exists: refusing to overwrite")
for p in [o.debug_apk, o.optimized_apk, *o.docs]:
    if p and not os.path.isfile(p):
        sys.exit(f"missing: {p}")
names = [os.path.basename(d) for d in o.docs]
if len(set(names)) != len(names):
    sys.exit(f"two --docs files have the same name {sorted(n for n in names if names.count(n) > 1)}: copy one under another name first")
dist = os.path.join(ROOT, "dist", "windows", V)
if not os.path.isfile(os.path.join(dist, f"Abhify.AI-Setup-{V}.exe")):
    sys.exit(f"no installer in {dist}: run packaging/windows/build.py first")
sw = open(os.path.join(ROOT, "frontend", "sw.js"), encoding="utf-8").read()
shell_rev = re.search(r"const SHELL_REV = '([^']+)'", sw).group(1)

for d in ("android", "windows/installer", "windows/portable", "web", "manifests", "docs"):
    os.makedirs(os.path.join(R, d))
apks = {}
if o.optimized_apk:
    apks["android_apk_optimized"] = os.path.join(R, "android", f"Abhify.AI-{V}-optimized.apk")
    shutil.copy2(o.optimized_apk, apks["android_apk_optimized"])
apks["android_apk_debug"] = os.path.join(R, "android", f"Abhify.AI-{V}-debug.apk")
shutil.copy2(o.debug_apk, apks["android_apk_debug"])

inst = os.path.join(R, "windows", "installer", f"Abhify.AI-{V}-Setup.exe")
shutil.copy2(os.path.join(dist, f"Abhify.AI-Setup-{V}.exe"), inst)
for f in ("INSTALL.html", "RELEASE_NOTES.md"):
    if os.path.isfile(os.path.join(dist, f)):
        shutil.copy2(os.path.join(dist, f), os.path.join(R, "windows", "installer", f))
port = os.path.join(R, "windows", "portable", f"Abhify.AI-{V}-Portable")
shutil.copytree(os.path.join(ROOT, "build", "windows", "staging"), port)
open(os.path.join(port, "Start Abhify.AI.vbs"), "w", encoding="ascii", newline="\r\n").write(
    f"' Abhify.AI {V} portable: starts the app without a console window (same as the installed Start Menu shortcut).\n"
    'Set fso = CreateObject("Scripting.FileSystemObject")\nd = fso.GetParentFolderName(WScript.ScriptFullName)\n'
    'CreateObject("WScript.Shell").Run """" & d & "\\runtime\\pythonw.exe"" """ & d & "\\app\\desktop\\launcher.pyw""", 0, False\n')
open(os.path.join(port, "Stop Abhify.AI.vbs"), "w", encoding="ascii", newline="\r\n").write(
    f"' Abhify.AI {V} portable: stops the running app cleanly.\n"
    'Set fso = CreateObject("Scripting.FileSystemObject")\nd = fso.GetParentFolderName(WScript.ScriptFullName)\n'
    'CreateObject("WScript.Shell").Run """" & d & "\\runtime\\pythonw.exe"" """ & d & "\\app\\desktop\\launcher.pyw"" --stop", 0, True\n')
pzip = os.path.join(R, "windows", "portable", f"Abhify.AI-{V}-Portable.zip")
with zipfile.ZipFile(pzip, "w", zipfile.ZIP_DEFLATED) as z:
    for base, _, files in os.walk(port):
        for f in files:
            full = os.path.join(base, f)
            z.write(full, os.path.join(f"Abhify.AI-{V}-Portable", os.path.relpath(full, port)))

web = os.path.join(R, "web", "standalone")
shutil.copytree(os.path.join(ROOT, "frontend"), web, ignore=shutil.ignore_patterns("mock-data.js"))
idx = open(os.path.join(web, "index.html"), encoding="utf-8").read()
assert '<meta name="abhify-platform" content="desktop">' in idx
idx = idx.replace('<meta name="abhify-platform" content="desktop">', '<meta name="abhify-platform" content="web">')
# 10.1 (D2): the standalone copy carries its own Content-Security-Policy (<meta>), with its inline scripts hashed and what the
# in-browser AI needs (WebAssembly, the model download hosts). frame-ancestors can't be set this way: see README-HOSTING.txt.
sys.path.insert(0, os.path.join(ROOT, "backend"))
import web_headers  # noqa: E402
assert '<meta charset="UTF-8">' in idx
idx = idx.replace('<meta charset="UTF-8">', '<meta charset="UTF-8">\n  ' + web_headers.meta_tag(idx), 1)
open(os.path.join(web, "index.html"), "w", encoding="utf-8").write(idx)
open(os.path.join(web, "README-HOSTING.txt"), "w", encoding="utf-8").write(
    f"Abhify.AI {V} standalone Web app\n\nA static site: serve this folder over HTTPS (or http://localhost for testing), e.g. `python -m http.server 8080`.\n"
    "It never contacts a backend: chats, memories, the assistant name and voice settings stay in this browser, and the AI runs in the\n"
    "browser (WebLLM/WebGPU) after you approve a one-time model download inside the app. Browsers without WebGPU can't run the AI.\n"
    "Music control is Android-only: a browser can't control other apps.\n"
    "Security headers (10.1): index.html carries a Content-Security-Policy <meta> tag. A <meta> tag can't forbid framing, so also\n"
    "send these headers from your web server: X-Frame-Options: DENY, Content-Security-Policy: frame-ancestors 'none',\n"
    "X-Content-Type-Options: nosniff, Referrer-Policy: no-referrer.\n"
    "AI Privacy Firewall: the Web app has no online AI providers (a browser can't keep an API key secret); every request the page makes goes only to this site and the model files, and no outside request may carry text.\n")
for d in o.docs:
    shutil.copy2(d, os.path.join(R, "docs", os.path.basename(d)))


def write_sums(folder, rels, title):
    lines = [f"# Abhify.AI {V} {title}: SHA-256 (PowerShell: Get-FileHash <file>)"]
    lines += [f"{sha(os.path.join(folder, rel))}  {rel.replace(os.sep, '/')}" for rel in rels]
    open(os.path.join(folder, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")


write_sums(os.path.join(R, "android"), [os.path.basename(p) for p in apks.values()], "Android")
write_sums(os.path.join(R, "windows"), [os.path.relpath(inst, os.path.join(R, "windows")), os.path.relpath(pzip, os.path.join(R, "windows"))]
           + [os.path.join(os.path.relpath(port, os.path.join(R, "windows")), f) for f in walk(port)], "Windows")
write_sums(os.path.join(R, "web"), [os.path.join("standalone", f) for f in walk(web)], "Web (standalone)")
if o.docs:
    write_sums(os.path.join(R, "docs"), walk(os.path.join(R, "docs")), "documents")

artifacts = {}
for k, p in apks.items():
    artifacts[k] = {"path": f"android/{os.path.basename(p)}", "bytes": os.path.getsize(p), "sha256": sha(p), "package": "ai.abhify.android",
                    "versionName": V, "versionCode": VC,
                    "signing": "development (debug) certificate 1d2d1fdb… (same as 9.0.0, so it installs over it); NOT production-signed",
                    "role": ("PRIMARY CANDIDATE (R8-shrunk, arm64-v8a only); NOT validated until installed and tested on the physical phone"
                             if k == "android_apk_optimized" else "FALLBACK (debug build, arm64-v8a + x86_64)")}
artifacts["windows_installer"] = {"path": f"windows/installer/{os.path.basename(inst)}", "bytes": os.path.getsize(inst), "sha256": sha(inst), "signing": "not Authenticode-signed"}
artifacts["windows_portable"] = {"zip": f"windows/portable/{os.path.basename(pzip)}", "zip_sha256": sha(pzip), "files": len(walk(port))}
artifacts["web_standalone"] = {"folder": "web/standalone/", "files": len(walk(web)), "backend": "none"}
manifest = {
    "product": "Abhify.AI", "release": V, "kind": open(o.kind_file, encoding="utf-8").read().strip(),
    "date": datetime.date.today().isoformat(), "baseline": o.baseline,
    "platforms": "independent installations: Android, Windows desktop, standalone Web (no shared runtime, no sync)",
    "artifacts": artifacts, "android_permissions": o.permissions,
    "versions": {"backend": V, "web": V, "android": f"{V} / {VC}", "database_schema": o.db_schema, "android_db_schema": o.android_db_schema, "shell_rev": shell_rev},
    "source": {"git": "uncommitted working tree (not committed, pushed or tagged)"},
    "checksums": ["android/SHA256SUMS.txt", "windows/SHA256SUMS.txt", "web/SHA256SUMS.txt"] + (["docs/SHA256SUMS.txt"] if o.docs else []),
}
json.dump(manifest, open(os.path.join(R, "manifests", "release-manifest.json"), "w", encoding="utf-8"), indent=2)
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("sha256", "zip_sha256", "bytes", "files")} for k, v in artifacts.items()}, indent=1))
