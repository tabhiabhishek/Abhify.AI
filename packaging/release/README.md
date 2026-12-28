# Release tooling

These scripts build, check and package a candidate release on the Windows build PC. Since 9.2.0-dev.6 they live here instead of in temporary session folders.

None of them commits, tags, pushes, signs, publishes or installs anything. They also never touch an existing `release/` folder or the real Abhify data folder (`%LOCALAPPDATA%\AbhifyAI`).

All output (logs, test results, screenshots, APK copies) goes to `build/release-checks/<version>/`. That folder is ignored by git, as are `*.apk` files and signing material.

## Prerequisites

| Tool | Where it is expected | Override |
|---|---|---|
| JDK 17 | `D:\AndroidDev\jdk17` | `JAVA_HOME` |
| Gradle cache | `D:\AndroidDev\gradle-home` | `GRADLE_USER_HOME` (`ANDROID_USER_HOME` must be unset) |
| Android SDK (build-tools with aapt2, apksigner) | `D:\AndroidDev\sdk` | `ANDROID_SDK_ROOT` |
| Node.js (JS tests in the backend suite) | `D:\AndroidDev\node-v22.23.5-win-x64` | `NODE_DIR` |
| Python 3.11 (`py -3.11`) | Windows build, release assembly | |
| `backend\.venv` | backend tests; the Web checks (needs `websocket-client`) | |
| Google Chrome | Web checks | `CHROME` |
| Windows Sandbox | install checks | |

Run the shell script from Git Bash, the `.ps1` from PowerShell, and the Python scripts from the repo root.

## Order for a candidate build

1. Set the version everywhere first:
   - `backend/version.py`
   - `frontend/app.js` (`CACHE_HINT`)
   - `frontend/sw.js` (`CACHE_VERSION`, plus `SHELL_REV` when the shell changed)
   - `android/app/build.gradle.kts`
   - the README current-state line
   - the version pins in `backend/tests/test_web_desktop_61.py` and `backend/tests/test_web_desktop_70.py`
2. Run the tests and builds: `bash packaging/release/run_checks.sh <version>`.
   - Steps: backend tests, Android unit tests and lint, Android screen tests, a clean build of the debug and optimized APKs, then the Windows installer.
   - Test results are copied out before the clean build.
   - After each step it prints `REAL DATA FOLDER UNCHANGED (...)`; anything else is a failure.
   - Set `SKIP_BACKEND=1` and/or `SKIP_WINDOWS=1` to skip those steps.
   - The screen tests stop after `SCREENS_TIMEOUT` seconds (default 1500). A Robolectric focus timeout once hung a run for about an hour; if it happens, run `./gradlew --stop` and start again.
3. Compare the APKs:
   ```
   py -3.11 packaging/release/apk_check.py --expect-version <v> --expect-code <code> --reference <APK on the phone> build/release-checks/<v>/app-optimized.apk build/release-checks/<v>/app-debug.apk
   ```
   - It checks the package, version, signing certificate, permissions, native libraries per ABI, and the classes that shrinking must keep.
4. Check the Windows installer in Sandbox: `powershell -File packaging\release\sandbox_checks.ps1 -Version <v>`.
   - It runs a fresh install, then an upgrade from 9.0.0 (`-UpgradeFromVersion` / `-UpgradeFromPath`).
5. Assemble the release folder:
   ```
   py -3.11 packaging/release/make_release.py --version <v> --version-code <code> --optimized-apk ... --debug-apk ... --kind-file ... --permissions ... --docs ...
   ```
   - It creates a NEW `release/Abhify.AI-<v>/` and refuses to overwrite.
6. Check the Web build (each takes about 30 s, using `backend\.venv\Scripts\python.exe`):
   - `web_update_check.py --old <previous web/standalone> --new <new web/standalone> --out build/release-checks/<v>`
     - An installed older copy updates to the new one.
     - The old cache is dropped.
     - The new files are served.
     - It opens offline.
     - Nothing overflows at 390 px.
     - The page contacts no other host and logs no errors.
     - The test server's socket is closed before the offline step, so the browser fails at once instead of hanging for 5 minutes.
   - `web_layout_check.py --web <web/standalone> --out build/release-checks/<v>`
     - Every tab at 360, 390, 768, 1024, 1366 and 1920 px: overflow, console errors, and a screenshot of each.
7. Verify the checksums: `py -3.11 packaging/release/verify_release.py release/Abhify.AI-<v>`.

## Files

| File | What it does |
|---|---|
| `run_checks.sh` | Tests, screens, APKs and the Windows build, with real-data fingerprints |
| `apk_check.py` | APK identity, certificate, permissions, native libraries and kept classes (read-only) |
| `dex_method_check.py` | Largest methods in the APK; fails above 30,000 code units or 255 registers (ART interpreter safety, 9.6; run by `run_checks.sh`) |
| `sandbox_checks.ps1` | Windows Sandbox fresh install and upgrade (wraps `packaging/windows/sandbox/run-sandbox-test.ps1`) |
| `make_release.py` | Builds a new release folder with checksums and a manifest |
| `verify_release.py` | Re-checks every `SHA256SUMS.txt` |
| `web_update_check.py` | Web update, offline start and platform-independence check |
| `web_layout_check.py` | Web responsive screenshots and console check |
| `web_agents_check.py` | 9.7: the Agents page at 390 and 1366 px (views, overflow, errors, a plan made without the AI, the chat offer card); run it like `web_layout_check.py` |
| `web_learning_check.py` | 9.8: the Learning & Career screens at 390 and 1366 px (Due today with four buttons, a course practice interview, the job check, the Progress page; overflow, errors, one host); run it like `web_layout_check.py` |
| `cdplib.py` | Small headless-Chrome driver used by the Web checks |

## Android packages

- **Optimized** (`app-optimized.apk`):
  - R8-shrunk, arm64-v8a only.
  - Signed with the same development certificate as debug, so it installs over earlier builds with `adb install -r` and keeps data.
  - It is the primary candidate, but not the only supported package until it has been tested on the physical phone.
- **Debug** (`app-debug.apk`): the fallback.
- **Signing:** no production key is used or stored here.
