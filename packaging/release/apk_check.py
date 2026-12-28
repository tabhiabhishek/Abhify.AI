"""Compares Android APKs before they go into a release folder (read-only: nothing is changed or installed).

For each APK: package id, versionCode/versionName, signing certificate (SHA-256), declared permissions, native libraries by ABI,
and the classes Abhify must keep (Vosk/JNA, PdfBox, llama.cpp JNI). Prints a JSON report and exits 1 when the APKs disagree on
package, version, certificate or permissions, or when a required native library or class is missing.

  py -3.11 packaging/release/apk_check.py --expect-version 9.2.0-dev.6 --expect-code 9020006 \
      --reference release/Abhify.AI-9.2.0-dev.5/android/Abhify.AI-9.2.0-dev.5-debug.apk  app-optimized.apk app-debug.apk

--reference: an APK that is already on the phone (its certificate and permissions are the ones to match).
Needs the Android SDK build-tools (aapt2, apksigner) and a JDK (JAVA_HOME); see README.md.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import zipfile

SDK = os.environ.get("ANDROID_SDK_ROOT", r"D:\AndroidDev\sdk")
JAVA_HOME = os.environ.get("JAVA_HOME", r"D:\AndroidDev\jdk17")
REQUIRED_LIBS = ["libabhify_llm.so", "libllama.so", "libggml.so", "libggml-base.so", "libc++_shared.so", "libomp.so",
                 "libjnidispatch.so", "libvosk.so", "libmlkit_google_ocr_pipeline.so"]   # llama.cpp + bridge, JNA + Vosk (speech), ML Kit (OCR)
REQUIRED_CLASSES = ["org/vosk/Model", "com/sun/jna/Native", "ai/abhify/android/llm/LlmEngine", "ai/abhify/android/storage/StorageCore"]


def tool(name):
    found = sorted(glob.glob(os.path.join(SDK, "build-tools", "*", name + (".bat" if name == "apksigner" else ".exe"))))
    if not found:
        sys.exit(f"{name} not found under {SDK}\\build-tools (set ANDROID_SDK_ROOT)")
    return found[-1]


def run(cmd):
    env = dict(os.environ, JAVA_HOME=JAVA_HOME, PATH=os.path.join(JAVA_HOME, "bin") + os.pathsep + os.environ.get("PATH", ""))
    return subprocess.run(cmd, capture_output=True, text=True, env=env, check=True).stdout


def inspect(apk):
    badging = run([tool("aapt2"), "dump", "badging", apk])
    pkg = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging)
    perms = sorted(set(re.findall(r"uses-permission: name='([^']+)'", badging)))
    certs = run([tool("apksigner"), "verify", "--print-certs", apk])
    cert = re.findall(r"certificate SHA-256 digest: ([0-9a-f]+)", certs)
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        dex = b"".join(z.read(n) for n in names if re.fullmatch(r"classes\d*\.dex", n))
    libs = {}
    for n in names:
        m = re.fullmatch(r"lib/([^/]+)/([^/]+\.so)", n)
        if m:
            libs.setdefault(m.group(1), []).append(m.group(2))
    return {
        "file": apk, "bytes": os.path.getsize(apk),
        "package": pkg.group(1) if pkg else None, "versionCode": int(pkg.group(2)) if pkg else None, "versionName": pkg.group(3) if pkg else None,
        "cert_sha256": cert, "permissions": perms, "abis": {k: sorted(v) for k, v in sorted(libs.items())},
        "missing_libs": [l for l in REQUIRED_LIBS if l not in libs.get("arm64-v8a", [])],          # phones are arm64; x86_64 is for emulators only
        "missing_classes": [c for c in REQUIRED_CLASSES if ("L" + c + ";").encode() not in dex],
    }


def main():
    a = argparse.ArgumentParser()
    a.add_argument("apks", nargs="+")
    a.add_argument("--reference")
    a.add_argument("--expect-version")
    a.add_argument("--expect-code", type=int)
    o = a.parse_args()
    rows = [inspect(p) for p in o.apks]
    ref = inspect(o.reference) if o.reference else None
    problems = []
    base = ref or rows[0]
    for r in rows:
        name = os.path.basename(r["file"])
        if r["package"] != base["package"]:
            problems.append(f"{name}: package {r['package']} != {base['package']}")
        if r["cert_sha256"] != base["cert_sha256"]:
            problems.append(f"{name}: signing certificate differs from {os.path.basename(base['file'])}")
        if o.expect_version and r["versionName"] != o.expect_version:
            problems.append(f"{name}: versionName {r['versionName']}")
        if o.expect_code and r["versionCode"] != o.expect_code:
            problems.append(f"{name}: versionCode {r['versionCode']}")
        if "arm64-v8a" not in r["abis"]:
            problems.append(f"{name}: no arm64-v8a libraries (every supported phone needs them)")
        if r["missing_libs"]:
            problems.append(f"{name}: missing arm64 native libraries {r['missing_libs']}")
        if ref and set(ref["abis"].get("arm64-v8a", [])) - set(r["abis"].get("arm64-v8a", [])):
            problems.append(f"{name}: arm64 libraries missing vs the reference {sorted(set(ref['abis']['arm64-v8a']) - set(r['abis'].get('arm64-v8a', [])))}")
        if r["missing_classes"]:
            problems.append(f"{name}: classes removed by shrinking {r['missing_classes']}")
    first = rows[0]["permissions"]
    for r in rows[1:]:
        if r["permissions"] != first:
            problems.append(f"{os.path.basename(r['file'])}: permissions differ: +{sorted(set(r['permissions']) - set(first))} -{sorted(set(first) - set(r['permissions']))}")
    report = {"apks": rows, "reference": ref, "permissions_vs_reference": None, "problems": problems}
    if ref:
        report["permissions_vs_reference"] = {"added": sorted(set(first) - set(ref["permissions"])), "removed": sorted(set(ref["permissions"]) - set(first))}
    print(json.dumps(report, indent=1))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
