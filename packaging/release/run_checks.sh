#!/usr/bin/env bash
# Abhify.AI release checks and builds, in order (Git Bash on the build PC):
#   backend tests → Android unit tests + lint → Android screen tests → debug + optimized APKs → method sizes → Windows installer.
# Test results are COPIED OUT before the clean build (a clean deletes app/build). The real Abhify data folder
# (%LOCALAPPDATA%\AbhifyAI) is fingerprinted before and after every step and must not change.
#
#   bash packaging/release/run_checks.sh 9.2.0-dev.6              # everything
#   SKIP_BACKEND=1 SKIP_WINDOWS=1 bash packaging/release/run_checks.sh 9.2.0-dev.6
#
# Output (logs, results, screenshots, APK copies): build/release-checks/<version>/ (git-ignored). Nothing is committed.
set -u
V="${1:?usage: run_checks.sh <version>}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${OUT:-$ROOT/build/release-checks/$V}"
mkdir -p "$OUT"
L="$LOCALAPPDATA/AbhifyAI"
snap() { if [ -d "$L" ]; then (cd "$L" && find . -type f -print0 | sort -z | xargs -0 sha256sum); else echo "no data folder"; fi; }
same() { snap > "$OUT/data_after_$1.txt"; cmp -s "$OUT/data_before.txt" "$OUT/data_after_$1.txt" && echo "REAL DATA FOLDER UNCHANGED ($1)" || echo "REAL DATA FOLDER CHANGED ($1)"; }
export JAVA_HOME="${JAVA_HOME:-/d/AndroidDev/jdk17}" GRADLE_USER_HOME="${GRADLE_USER_HOME:-/d/AndroidDev/gradle-home}"
export PATH="${NODE_DIR:-/d/AndroidDev/node-v22.23.5-win-x64}:$PATH"
unset ANDROID_USER_HOME
snap > "$OUT/data_before.txt"

if [ -z "${SKIP_BACKEND:-}" ]; then
  echo "== backend"; cd "$ROOT/backend"
  .venv/Scripts/python.exe -m pytest -q -rs -p no:cacheprovider tests > "$OUT/backend.log" 2>&1; echo "exit $?"
  grep -E "^(FAILED|ERROR)|passed|failed" "$OUT/backend.log" | tail -8; same backend
fi

cd "$ROOT/android"
results() { rm -rf "$OUT/$1"; mkdir -p "$OUT/$1"; cp app/build/test-results/testDebugUnitTest/*.xml "$OUT/$1/" 2>/dev/null; }
echo "== android unit + lint"; ./gradlew :app:testDebugUnitTest :app:lintDebug --console=plain > "$OUT/android.log" 2>&1; echo "exit $?"
results unit_results
t=0; f=0; e=0; sk=0
for x in "$OUT"/unit_results/*.xml; do read a b c d < <(grep -o 'tests="[0-9]*" skipped="[0-9]*" failures="[0-9]*" errors="[0-9]*"' "$x" | head -1 | tr -dc '0-9 '); t=$((t+a)); sk=$((sk+b)); f=$((f+c)); e=$((e+d)); done
echo "android tests $t failures $f errors $e skipped $sk"
cp app/build/reports/lint-results-debug.xml "$OUT/" 2>/dev/null; grep -c 'severity="Error"' "$OUT/lint-results-debug.xml" | sed 's/^/lint errors: /'

# Screen tests alone. A Robolectric focus timeout has hung once (~1 h); if so, stop it and run again.
echo "== screens"; timeout "${SCREENS_TIMEOUT:-1500}" ./gradlew :app:testDebugUnitTest -Pscreens --console=plain > "$OUT/screens.log" 2>&1; echo "exit $?"
results screen_results
grep -h -o '<testsuite name="[^"]*" tests="[0-9]*" skipped="[0-9]*" failures="[0-9]*" errors="[0-9]*"' "$OUT"/screen_results/*.xml
rm -rf "$OUT/screens"; cp -r app/build/screens "$OUT/screens" 2>/dev/null; find "$OUT/screens" -name "*.png" 2>/dev/null | wc -l | sed 's/^/screenshots: /'
same android_tests

echo "== apks (clean build: debug fallback + optimized)"
./gradlew clean :app:assembleDebug :app:assembleOptimized --console=plain > "$OUT/apk.log" 2>&1; echo "exit $?"
cp app/build/outputs/apk/debug/app-debug.apk "$OUT/app-debug.apk"
cp app/build/outputs/apk/optimized/app-optimized.apk "$OUT/app-optimized.apk"
cp -r app/build/outputs/mapping "$OUT/mapping" 2>/dev/null                 # R8 mapping (names are not obfuscated; kept for reports)
ls -l "$OUT"/app-*.apk; sha256sum "$OUT"/app-*.apk
# 9.6: no method too large for ART's interpreter (the debug APK is interpreted; 9.3.0 crashed on Stop with one of 76k units)
echo "== method sizes (debug APK)"; py -3.11 "$ROOT/packaging/release/dex_method_check.py" "$OUT/app-debug.apk" --json "$OUT/dex_methods.json" > "$OUT/dex_methods.log" 2>&1; echo "exit $?"; tail -1 "$OUT/dex_methods.log"
same apks

if [ -z "${SKIP_WINDOWS:-}" ]; then
  echo "== windows build"; cd "$ROOT"
  py -3.11 packaging/windows/build.py > "$OUT/windows.log" 2>&1; echo "exit $?"; tail -2 "$OUT/windows.log"; same windows
fi
echo "== done: $OUT"
