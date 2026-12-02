# Abhify.AI 8.2.0: Machine Cleanup Report

Date: 2026-12-02.

**Scope:** remove disposable build and test data only, and archive older release packages with checksum verification. Originals are kept, and nothing that holds user data was touched.

## 1. Directories inspected

| Directory | Size | Decision |
|---|---|---|
| `D:\Abhify.AI\release\*` (12 folders, 7.2.1 → 8.2.0) | ~12.4 GB | **Kept.** Older ones archived (section 2) |
| `D:\Abhify.AI\dist\windows\*` (13 builds) | ~1.6 GB | **Kept.** Pre-8.2.0 builds archived; they are also used by the Sandbox upgrade tests |
| `D:\Abhify.AI\build\windows\staging` | 0.69 GB | **Removed.** Recreated by `build.py` on every build; 8.2.0's portable package was already zipped |
| `D:\Abhify.AI\build\*.log`, `build\sandbox-archive`, `build\sandbox-results` | < 1 MB | **Kept** (test evidence) |
| `D:\Abhify.AI\android\app\build` | 1.44 GB | **Removed.** Gradle output, recreated by the next build; the 8.2.0 APK is in the release folder |
| `D:\Abhify.AI\android\app\.cxx` | 0.86 GB | **Kept.** Native llama.cpp build cache; removing it only makes the next build much slower |
| `D:\Abhify.AI\android\.gradle`, `packaging\.cache` | 61 MB | **Kept.** Build caches the next build uses offline |
| `backend`, `packaging` `__pycache__` folders, `backend\.pytest_cache` | 6 MB | **Removed.** Recreated automatically (`.venv` untouched) |
| Session scratchpad: Chrome test profiles (62 folders) | 3.80 GB | **Removed** (headless test browsers). Screenshots, results and scripts kept |
| Session scratchpad: APK copies (9 files) | 0.74 GB | **Removed.** Each was first verified byte-identical (SHA-256) to its copy in `release\` |
| `%TEMP%\abhify-*`, `v80p-*`, `swp-*` (215 test folders) | 0.18 GB | **Removed.** Isolated test data folders created by test runs |

**Space reclaimed: about 6.86 GB.** C: had 102.2 GB free before the cleanup step and 106.9 GB right after it. The later Robolectric download for the 8.2.1 screen tests uses part of that again. The D: archive adds 13.12 GB (D: has 177 GB free).

## 2. Archive of previous release packages

**Location:** `D:\Abhify_Backups\release-archives\2026-12-02-pre-8.2.0\`. It is a new, uniquely named folder; the script refuses to reuse an existing one.

**Method:**
- copy (never move);
- SHA-256 of every file **before** and **after** copying;
- inventory in `ARCHIVE_INVENTORY.json`, with each file's path, size, hash and verification flag.

**Result: 161,391 files, 13.12 GB, 0 mismatches.** Every folder was verified.

### Release folders (`release/`)

| Folder | Files | Size | Packages |
|---|---|---|---|
| 7.2.1 | 15,552 | 1,117 MB | APK, Setup.exe, Portable.zip |
| 7.3.0-dev.1 | 15,553 | 1,118 MB | APK, Setup.exe, Portable.zip |
| 7.3.2-dev.1 | 15,542 | 1,131 MB | APK, Setup.exe, Portable.zip |
| 7.4.0-dev.1 | 15,560 | 1,132 MB | APK, Setup.exe, Portable.zip |
| 7.5.0-dev.1 | 15,569 | 1,132 MB | APK, Setup.exe, Portable.zip |
| 7.5.0-dev.1-build1-SUPERSEDED | 21,160 | 1,192 MB | APK, Setup.exe, Portable.zip |
| 7.8.0-dev.1 | 15,587 | 1,133 MB | APK, Setup.exe, Portable.zip |
| 8.0.0 | 15,596 | 1,133 MB | APK, Setup.exe, Portable.zip |
| 8.0.1-dev.1 | 12 | 214 MB | APK, Setup.exe |
| 8.1.0 | 15,595 | 1,135 MB | APK, Setup.exe, Portable.zip |
| 8.1.1 | 15,593 | 1,133 MB | APK, Setup.exe, Portable.zip |

### Windows builds (`dist/windows/`)

- 7.2.1, 7.3.0-dev.1, 7.3.2-dev.1, 7.4.0-dev.1, 7.4.0-dev.1-build2, 7.5.0-dev.1, 7.5.0-dev.1-build2, 7.8.0-dev.1, 8.0.0, 8.0.1-dev.1, 8.1.0, 8.1.1.
- 6 files each (installer, INSTALL, RELEASE_NOTES, checksums, update template), 128–136 MB each.
- All verified.

The per-file SHA-256 of every package is in `ARCHIVE_INVENTORY.json`. **The originals were not deleted**; there is enough storage to keep both.

## 3. Intentionally preserved

- Source code and the Git repository with its history (no `git clean`, `reset` or `stash`).
- The 8.2.0 release.
- Every older release folder and Windows build: the originals and the archive copy.
- Signing material:
  - `C:\Users\Administrator\.android\debug.keystore`;
  - its project copy `abhify-debug-signing-key.keystore` (git-ignored).
- User data, databases, chats, memory, documents, settings and backups, under `%LOCALAPPDATA%\AbhifyAI` and `D:\Abhify_Backups`.
- Model weights (`.ollama`, the phone model folders) and datasets.
- Test evidence: build logs, Sandbox results and reports, and the scratchpad screenshots and results.

## 4. Items for manual review (left untouched)

- **`C:\v8`** (0.1 GB): an old test folder from 8.0 work. The safety guard does not allow deleting folders directly under `C:\`, so please delete it in Explorer if you agree.
- **`D:\Abhify_Backups\archive-pre-7.2.1-build-artifacts`** (4.8 GB, from 2026-11-25): earlier build artifacts you archived. Keep it or remove it as you prefer.
- **`dist\windows\7.4.0-dev.1` and `7.5.0-dev.1`** (the first builds; superseded by `-build2`): archived and kept. They can be removed later if you want.

## 5. Earlier cleanup (2026-12-01, owner-requested, separate from this task)

This was done at your request before this task:
- the Ubuntu WSL distribution was removed (permanently, without a backup, as you asked);
- hibernate was turned off;
- the pip caches were cleared.

C: went from 7.1 GB to 99.3 GB free.
