# Abhify.AI: Development Baseline

**All future Abhify.AI development must start from the stable 8.2.0 baseline** (Git tag `v8.2.0`). The baseline is
described in `docs/ABHIFY_8_2_0_STABLE_BASELINE.md`.

## Mandatory rules

1. **Keep everything that exists.** Preserve all existing functionality and modules.
2. **Extend, don't replace.** Build on the existing architecture.
3. **Ask before removing.** Never remove a page, feature, API, database field or workflow without explaining the impact (what, why, platforms, data, users) and getting the owner's approval.
4. **Separate installations.** Android, Windows and Web stay independent installations and environments.
5. **Separate data.** Each platform keeps its own local data, models, memory, settings and runtime.
6. **Local first.** Local, offline AI stays the default.
7. **Optional providers.** External AI providers stay optional and transparent: the user's own keys, off until set up, and every request disclosed.
8. **Real hardware.** Model selection must respect the device's actual hardware (memory, GPU, storage, battery).
9. **No silent deletion.** User data and release packages are never silently deleted or overwritten.
10. **No automatic sync.** There is no automatic cross-platform synchronization. Encrypted Drive backup stays manual and opt-in, and is hidden until approved.
11. **Ask first for new things.** No new Android permissions, paid APIs, external telemetry, major dependencies or large model downloads without approval.
12. **Confirm consequential actions.** Consequential AI actions need the user's confirmation (preview → confirm → undo where feasible).
13. **Stay compatible.** Preserve backwards compatibility wherever possible: safe migrations with backups, old data readable, old backups restorable.
14. **Test every change.** Every enhancement needs regression tests. Never weaken or delete tests to get a green run; a test pin changes only when the owner approves the behaviour it pins.
15. **One folder per release.** Every release gets its own versioned folder (`release/Abhify.AI-<version>/`); a version string is never reused for different content.
16. **Be honest about signing.** Never claim production signing unless it is verified. Today the Android APK is development-signed and the Windows installer is unsigned.
17. **Approval for Git.** Git commits, tags, pushes and any publication (GitHub Releases, GitHub Pages) need the owner's approval for that release.

## How to start a change

1. Branch from the baseline: `git switch -c feature/<name> v8.2.0`, or from the latest approved release commit.
2. Write down what changes, why, and its impact. Get approval when rule 3, 10, 11 or 17 applies.
3. Implement additively and add tests.
4. Run the full validation:
   - backend `pytest`, with Node.js for the JS harnesses;
   - Android `testDebugUnitTest` and `lintDebug`;
   - the Web screenshot sweep;
   - the Windows Sandbox upgrade and fresh-install runs for packaged releases.
5. Build into a new versioned release folder and write its report. Report "not tested" honestly.
