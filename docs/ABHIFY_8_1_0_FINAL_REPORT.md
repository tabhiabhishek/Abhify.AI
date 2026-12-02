# Abhify.AI 8.1.0: Final Build Report (the Abhify logo look)

Date: 2026-12-01.

**What this build is.** 8.1.0 is the 8.0.1-dev.1 code with an approved visual redesign. Nothing else changed:
- no feature was added, removed or hidden;
- navigation, APIs, database schemas and Android permissions are unchanged.

**Packaging and signing.** It is packaged like 8.0.0:
- the APK is development-signed;
- the Windows installer is not Authenticode-signed.

**Physical checks.** Physical device checks are still to be done by the owner (section 6). Nothing in this report claims they passed.

## 1. What the owner approved

- **From the Synapse 2.0 preview:**
  - the **Particle halo with the A-mark inside**;
  - the colour choice: **style 1 (logo blue and green on navy)** for dark mode and **style 5 (deepened logo colours)** for light mode.
- **Delegated:** "transition, layout, fonts, background effects, overall look and feel: you decide". After that, the instruction was to build and release the final build.

## 2. What changed

**Colours (all platforms).** The design-token names stay the same; their values are now the logo palette.

| Token | Dark | Light | Notes |
|---|---|---|---|
| Background `--bg-0` / `Brand.Bg1` | `#060A14` navy | `#F5F7FC` | |
| Primary fill `--violet` / `Brand.Violet` | `#2A62F0` | `#2456E0` | White text: 5.1:1 dark, 6.0:1 light |
| Brand text `--violet-2` / `Brand.Violet2` | `#9DBBFF` | `#2456E0` | ≥ 9:1 dark, 5.3:1 light |
| Live data `--cyan` / `Brand.Cyan` | `#7ED957` logo green | `#2F7A14` | |
| Orb blue / green | `#2F6BFF` / `#7ED957` | `#2456E0` / `#3E9B1F` | The logo green is only 1.8:1 on white, so light mode deepens it (3.5:1) |

**The orb (all platforms).** It is the same orb element in every place it already appears:

| Platform | Where the orb appears |
|---|---|
| Web and Windows | Home hero, Chat welcome, briefing, News, voice overlay, launcher |
| Android | Every `AiOrb` call |

The redrawn orb has:
- three rings of data points:
  - an inner green ring;
  - a middle blue ring turning in reverse;
  - a light outer ring turning slowly;
- a navy disc with a blue-to-green rim, carrying the logo's **A** (blue left leg, green right leg);
- a light **swoosh** travelling along the curve.

How it behaves:
- **Thinking:** everything speeds up.
- **Listening:** the rings turn green, with a ripple.
- **Speaking:** the orb pulses.
- **Error and offline:** the orb turns coral or grey and stops moving.
- **Small orbs:** still orbs and Android orbs under 40 dp keep one ring, so the A stays sharp.
- **Chat avatar:** a small A-mark.

**Background and motion (Web/Windows).**
- **Background:** a slow navy aurora (logo blue top-left, green low right) and a faint field of data points that fades out below the header. Both are fixed layers that animate only transform and opacity, so scrolling stays smooth.
- **Motion:**
  - Home cards rise in with a 40 ms stagger;
  - buttons and chips press in;
  - text selection, focus rings and scrollbars are brand-coloured.

**Android.**
- The dark and light colour schemes, the chat bubble, the hero card and the navigation pill use the palette.
- The orb is drawn natively in Compose.

**Accessibility.**
- **Reduce motion:** with the system setting on, everything stops, including the aurora and the stagger.
- **Text contrast:** at least 4.5:1 in both themes, checked by tests.

**Fonts.** Kept: Inter (body), Space Grotesk (headings), JetBrains Mono (facts). They are bundled and work offline, and they already suit the logo's geometric wordmark.

**Considered but not done:**
- **Sidebar regroup:** not done. The sidebar order is pinned by four existing tests, and navigation changes need explicit approval.
- **Hiding Home cards:** not done. Your rules say features are never hidden.
- **Home layout:** the structure is unchanged. It was restyled and given motion only.

## 3. Files changed

- **Web/Windows:**
  - `frontend/styles.css`: tokens in both themes, the orb section, section 9 (the 8.1 brand layer), the voice overlay and avatar colours;
  - `frontend/index.html`: six orbs and their gradients;
  - `frontend/sw.js`: `CACHE_VERSION abhify-v8.1.0`, `SHELL_REV ui81.0`;
  - `frontend/app.js`: `CACHE_HINT v8.1.0`.
- **Backend:** `backend/version.py` 8.1.0.
- **Android:**
  - `ui/Theme.kt`: palette;
  - `ui/Aurora.kt`: `AiOrb` and the navigation pill;
  - `ui/V45Screens.kt`: hero gradient;
  - `build.gradle.kts`: 8.1.0 / **8010099**.
- **Tests:**
  - Pinned design values updated to the approved palette: `test_web_desktop_70.py`, `test_web_desktop_61.py` (version pin), Android `V56bTest`, `V70Test`.
  - New tests: `test_8_1_orb_is_the_particle_halo_around_the_logo_a_mark` and `Brand81Test`.
  - No test was weakened or deleted; the contrast tests are unchanged and still pass.
- **Docs:** `CHANGELOG.md`, `README.md` and this report.

## 4. Verification (automated, on this PC)

| Check | Result |
|---|---|
| Backend + JS harness tests (`pytest`, with portable Node) | **1158 passed, 0 failed, 3 skipped** |
| Android unit tests | **671 passed, 0 failed, 4 skipped**; lint **0 errors** |
| UI sweep: 13 screens × phone/laptop × dark/light (52 screenshots) | No horizontal overflow, no JS errors |
| APK | `ai.abhify.android` 8.1.0 / 8010099; development certificate SHA-256 `1d2d1fdb0b2dc934…` (same as 8.0.x, so it installs over them); **permissions identical to 8.0.1-dev.1** |
| Windows build (`build.py` from `requirements.lock`) | 283 routes; DLL, path, package and secrets checks passed |
| Packaging tests after the build | 46 passed, 2 skipped. The skips: the dev.2 installer isn't in this checkout, and Node.js wasn't on the PATH. Re-run with Node: the privacy tests pass 17/17 |
| Windows Sandbox: upgrade from 8.0.1-dev.1 | **42/42**: user data kept (conversation, setting, goal, calendar event, document, memories) |
| Windows Sandbox: fresh install | **34/34** |
| Standalone Web: service worker | Activated; offline reload works |

## 5. Release folder: `release/Abhify.AI-8.1.0/`

| Artifact | SHA-256 |
|---|---|
| `android/Abhify.AI-8.1.0-debug.apk` (84,871,126 B) | `ff2481bfbdcb1a2976ed9ffd20fd64ed9f25b691a4c7c3287a465002ab90f551` |
| `windows/installer/Abhify.AI-8.1.0-Setup.exe` (128,544,952 B, NotSigned) | `827ba889e2b6735c10c493ca18a064d398ebc15d26c2ddcd94d0bba6f522a932` |
| `windows/portable/Abhify.AI-8.1.0-Portable.zip` (15,523 files) | `3e867bc1c3a6114497a65bf3fce22d2008c1d40928c7c219353c08973a018971` |
| `web/standalone/` (56 files, no backend) | listed in `web/SHA256SUMS.txt` |

The folder also holds `manifests/release-manifest.json`, per-folder `SHA256SUMS.txt` files and `docs/`. No earlier release folder was touched.

## 6. Owner checks (physical; NOT done by me)

**Laptop (Windows), installing over 8.0.1-dev.1:**
1. Your chats, memories, goals and settings are all still there.
2. The orb on Home looks right:
   - three dotted rings and the blue/green A;
   - the swoosh moves;
   - when you send a message (thinking), it speeds up.
3. Talk: the orb turns green with a ripple while listening.
4. Theme button: light mode shows a white disc and the darker blue and green, and the text is easy to read.
5. With Windows "Animation effects" off, the orb and background are still.
6. Scrolling feels smooth on Home, Chat and News.

**Phone (Android), installing over 8.0.1-dev.1:**
1. Data is kept.
2. The orb on Home, in the launcher and in voice looks right in dark and light.
3. Buttons and the chat bubble are blue, with readable text.
4. Remove animations (Accessibility): everything is still.

**Web:** open the standalone app over HTTPS or localhost. Check the new look and that it works offline after one visit.

## 7. Not done (needs your decision)

- **Git:** nothing committed, tagged or pushed. The 7.3–8.1 work is still uncommitted on `release/7.0.0`.
- **GitHub:** the GitHub release and the gh-pages Web demo were not refreshed. Your usual publish flow (push main and tag, refresh gh-pages, release with the Web zip only) needs your go-ahead.
- **Signing:** no production signing (APK debug certificate; installer unsigned).
