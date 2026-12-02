# Abhify.AI signing preparation (owner-controlled)

**Rule:** the owner creates, holds and uses every signing key.

I never:
- request a key or password;
- generate, copy or move one;
- store one, or sign anything with one.

Nothing in this document has been run. The signing configuration is unchanged.

## 1. Current state (verified 2026-11-26)

| Package | Signing | Notes |
|---|---|---|
| Android APK | Development (debug) certificate SHA-256 `1d2d1fdb0b2dc934ca9a9e722fa6c03d9f039f408b0c68b0a4ff3fa22fe6246f` | Every 7.x build uses it, so installs upgrade in place. The keystore stays at `C:\Users\Administrator\.android\debug.keystore` (protected; not in Git or releases) |
| Windows installer and portable | Not Authenticode-signed | SmartScreen warns on first run. `signtool` is likely missing (Windows SDK removed 2026-11-24) |
| Web | Served over HTTPS by GitHub Pages | No code signing applies |

## 2. Android: moving to a production key without breaking upgrades

Android accepts an update only if it's signed by the same key, **or** by a key the old key has authorised through **APK Signature Scheme v3 key rotation**.

**Steps for the owner:**
1. Create a production keystore (`keytool -genkeypair …`) on the owner's machine. Choose and keep the password yourself; never write it into scripts or Git.
2. Back up the keystore and the password separately (offline media). Losing them means no further updates.
3. Create the rotation lineage once with `apksigner rotate --out lineage --old-signer --ks <debug.keystore> --new-signer --ks <production.jks>`.
4. Sign each release with `apksigner sign --lineage lineage --ks <production.jks> …`. Existing installs accept it.
5. Verify: `apksigner verify --print-certs -v` shows both certificates in the lineage.

**Before any of this:** a test on a spare phone with a debug-signed install. That test is owner-run.

**Play Store (optional, later):** Play App Signing with an upload key; the lineage keeps sideloaded installs upgradable.

The full commands are in `docs/SIGNING_GUIDE.md`.

## 3. Windows: Authenticode

1. The owner obtains a code-signing certificate:
   - an OV/EV certificate from a CA (paid, so it needs the owner's decision); or
   - Azure Trusted Signing (paid).
   - Self-signed certificates don't remove SmartScreen warnings.
2. Install the Windows SDK `signtool` (owner approval: about 1 GB).
3. The build already supports an external signing step (`packaging/windows/sign.ps1`, documented in `docs/CODE_SIGNING.md`). The owner runs it with their certificate; the build never sees the key.
4. Verify with `signtool verify /pa /v`, then run the Sandbox install test.

## 4. Repository guarantees (already in place)

- **Kept out of Git and releases:** `.gitignore` excludes keystores, `*.jks`, `*.pfx`, `*.p12` and key files. The release builders check packages for secrets.
- **History is clean:** the Git history has no keys (scanned 2026-11-26; only fake test keys).

## 5. Acceptance (AC-REL-SIGN)

| ID | Requirement | Status |
|---|---|---|
| SIGN-01 | A production-signed APK installs over the debug-signed 7.x app (rotation lineage) | Owner-run, pending |
| SIGN-02 | A signed Windows installer passes `signtool verify` and installs in the Sandbox without a SmartScreen block | Owner-run, pending |
| SIGN-03 | No key, password or certificate appears in Git, logs or release folders | Pass (scan) |
