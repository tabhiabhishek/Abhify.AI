# Abhify.AI 9.0.0 stable: release report

**Date:** 2026-12-04 · **Folder:** `release/Abhify.AI-9.0.0` (new; nothing overwritten) · **Git:** local commit on branch `release/9.0.0` (not pushed, not tagged)
**Contents:** see `docs/ABHIFY_9_0_0_FINAL_REPORT.md`:
- the AI Privacy Firewall on Android, Windows and Web;
- the Windows Model Hub Discover view;
- the instant model picker;
- two-way voice;
- the speech model choice;
- the opening that covers start-up;
- memory release;
- background document indexing;
- the compact layout and What's new card;
- plain errors;
- browser-recognition consent.

## Packages

| Package | File | Size | SHA-256 |
|---|---|---|---|
| Android | `android/Abhify.AI-9.0.0-debug.apk` (versionCode 9000099) | 85.45 MB | `523f1b247190482632a1425a1c23adfd6ff5ca4b1487ce2c3de4b6b37583ccf1` |
| Windows installer | `windows/installer/Abhify.AI-9.0.0-Setup.exe` (from `dist/windows/9.0.0-build3`) | 128.6 MB | `de701155b9dae7759c2fdf4831b08f758cffceeaf6956bc1463ebf6b05042e68` |
| Windows portable | `windows/portable/Abhify.AI-9.0.0-Portable.zip` (15,540 files) | n/a | `22160ad063969e960b5dc18165123b5249fafa3634d7bcb90412ab5e5142cce3` |
| Web standalone | `web/standalone/` (61 files, `abhify-platform=web`) | n/a | `web/SHA256SUMS.txt` |

- **Signing:** the APK uses the development certificate, the same as every earlier build, so it upgrades in place. The installer is not Authenticode-signed.
- **Checksums:** all `SHA256SUMS.txt` files verify. The manifest is `manifests/release-manifest.json`.
- **Build notes:**
  - `dist/windows/9.0.0` is an obsolete build from before the privacy firewall and is not used.
  - The first firewall build was refused by the packager's secret scan, because the synthetic test cases contained a long fake key. The fake key was shortened and the scan passed.

## Tests

| Kind | Result |
|---|---|
| Backend (pytest, isolated data folders) | **1,292 passed, 0 failed** (3 skipped) |
| Android (unit + lint + build) | **717 tests, 0 failures**, lint clean |
| Privacy firewall (shared cases) | 48/48 on Windows, Web and Android; self-test in each app |
| Network level | Windows (real backend + fake provider): only public questions left, as system + user only. Web (Chrome capture): only the site itself contacted |
| Browser checks | Interruption (writing, speaking, voice-then-instant: pass; typed-and-speak-at-the-same-instant: 3/4), model picker, upload progress, UI audit (12 screens × dark/light × desktop/phone), opening |
| Windows Sandbox | Upgrade from 8.12.0: **42/42**. Fresh install: **34/34** |
| Emulator | **Not done** (BlueStacks offline) |
| Physical devices | **Pending**: the owner's phone and laptop |

## What the owner should check on the devices
- **Windows laptop:**
  - Settings → Privacy & data → AI Privacy Firewall (Test).
  - An online model with a public question (it goes online) and a personal one (answered locally, with the reason).
  - Voice: Bluetooth earbuds; More accurate (and the Hindi offer); interrupting while Abhi thinks, writes and speaks.
  - The opening; the model picker; Discover models; a large document upload with progress.
- **Android phone:**
  - Privacy → AI Privacy Firewall (Test).
  - An online provider with a public and a personal question.
  - The opening (first launch, then later launches); Compact layout; What's new; that the model reloads after time in the background.
- **Web:** Settings → AI Privacy Firewall ("Not available in the Web app" for online AI; the Test passes).

## Not in 9.0 (planned, approved, each needs an owner step)

| Version | Content |
|---|---|
| 9.1 | Approval dialog and usage limits for online routing; OpenRouter online search (charged even on free models) |
| 9.2 | Read-only online model discovery |
| 9.3 | Android llama.cpp upgrade with Qwen3.5, Gemma 4 and Phi-4, validated on the phone; benchmark downloads |
| 9.4 | Web |
