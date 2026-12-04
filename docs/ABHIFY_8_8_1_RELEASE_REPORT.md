# Abhify.AI 8.8.1: release report and physical validation checklist

**Build date:** 2026-12-02 · **Base:** 8.8.0 (8.2.0 stable + 8.2.1 + 8.3–8.8) · **Status:** built and tested on the build PC and on an Android emulator (BlueStacks, Android 16); **not yet validated on a physical device**.

8.8.1 is 8.8.0 plus review fixes, faster chat formatting, the owner-approved "living aurora" look, dynamic Android pages and a tidier More tab. Database schemas (Windows 7, Android 17) and Android permissions (the same 9) are unchanged. Use the [8.8.0 checklist](ABHIFY_8_8_0_RELEASE_REPORT.md) for all features, plus the checks below.

## What changed since 8.8.0

| Area | Change | Platforms |
|---|---|---|
| Review fixes | Connections respects the Privacy Center (Windows); stable context size; voice hint can't lock; damaged routines file handled; identical rules on all platforms for odd input; clear transcription language error | all |
| Speed | Chat formatting regexes fixed (a heading could stall for seconds; links scanned the whole paragraph per word); claimed-action and code-hint checks no longer slow on long whitespace or long tokens. Output unchanged | Android (formatting), all (claims), Windows (code hint) |
| Living aurora | Background follows the time of day and glows while Abhi thinks or listens; off with "reduce motion"; Android updates 4×/s (battery) | all |
| Dynamic pages | Groups and cards rise in; rows press in, arrow nudges; **Quick access** on More (pages opened at least twice) | Android |
| Tidier More | Removed duplicate rows Documents, Search everything, Resume Assistant (classic); OCR settings moved to Settings; Storage icon | Android |

## Tests on the build PC

| Check | Result |
|---|---|
| Backend + JS harnesses | **1190 passed, 0 failed**, 3 skipped |
| Android unit tests | **693 passed, 0 failed**, 4 skipped; lint 0 errors |
| Regex worst cases (new tests) | heading with 8,000 spaces, 24k-character paragraph, claim check with 20,000 spaces: all well under their limits |
| Emulator walk-through (BlueStacks, 360 dp phone window) | 16 screens reached; layouts aligned; Quick access and rise-in seen working |
| APK | 8.8.1 / 8080199; same 9 permissions and development certificate as 8.2.0 (installs over it) |

## Extra checks for 8.8.1 (owner)

**Android phone**
- [ ] Open More: groups rise in smoothly; rows press in when touched. Open two pages twice each and come back: **Quick access** shows them.
- [ ] More no longer lists Documents, Search everything or Resume Assistant (classic). Documents opens from Knowledge and the Home tile, search from the 🔍 icon, and Resume Assistant from Career.
- [ ] Settings shows "Documents and text recognition" (OCR) with the self-test.
- [ ] Ask a long question with headings, links and citations. The answer streams smoothly with no stutter, and links and headings look as before.
- [ ] The background drifts slowly and glows while Abhi answers. With "Remove animations" on, everything is still.
- [ ] Battery: after 10 minutes on Home, no unusual drain.

**Windows / Web**
- [ ] The background is slightly different at dawn, day, dusk and night, and glows while Abhi is thinking.
- [ ] Abhi overview sections and AI task rows rise in. The Performance page does not flicker.
- [ ] Connections: turn off "Your saved memories" in the Privacy Center; memories no longer appear in Connections.

## Not done / needs your decision

- **Per-token chat throttling (Android):** the formatting still re-reads the whole answer for each streamed word. It's much cheaper now, but updating the screen at most every ~60 ms (as the Web app already does) would remove the remaining cost on very long answers. This changes how often text appears, so it awaits your approval.
- Commit, tag and push still need your approval and a GitHub sign-in.
