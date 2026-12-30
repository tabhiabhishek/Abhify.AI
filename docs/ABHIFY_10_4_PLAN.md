# Abhify.AI 10.4.0-dev.1: UI/UX & Accessibility: audit and plan

Prepared 2026-12-29 from the 10.3.0-dev.1 source in `D:\Abhify.AI` (branch `dev/10.3.0`, uncommitted; snapshot in
`source-snapshots/10.3.0-dev.1`) and the release `release/Abhify.AI-10.3.0-dev.1` (verified: 15,836 files, 0 problems).
**Implementation waits for the owner's confirmation that 10.3.0-dev.1 passed physical testing on Windows and Android.**
Scope: P1–P6 + accessibility + consistency only. No change to the AI engine, assistant routing, Privacy Firewall, models,
data, permissions or dependencies.

## 1. Audit

### Windows and Web (one frontend: `frontend/app.js`, `styles.css`, page modules)
Baseline measured on the released 10.3 Web copy in headless Chrome at 360, 390, 430, 600, 768, 1024, 1280, 1440 and 1920 px,
every main tab (`build/ui-baseline-10.3/ui_baseline.json`):

| Measure | Result |
|---|---|
| Horizontal overflow | none at any width or tab |
| Page switch (`switchTab`, script time) | 4–29 ms (10.2's fast fade kept) |
| **Layout shift at start-up (CLS)** | **0 at ≤ 430 px; 0.56 / 0.70 / 0.51 / 0.42 / 0.30 / 0.21 at 600–1920 px** (good is < 0.1). Source: Home (`#homeDash`, `.home-lower`, `#homeNewsCard`, `#homeToday`) growing as its cards arrive and pushing the page |
| Layout shift on tab switch | ≤ 0.017 (Study chips row at 1024 px) |
| Controls < 24×24 px (WCAG 2.2 2.5.8) | 1 (an input on Study) |
| Controls without an accessible name | 0 |
| Console errors | 0 |
| JS heap / DOM nodes | 16–20 MB / 1,949 |

Existing building blocks (reuse, don't duplicate): `skeleton(n)` and `.skel-line` (generic 120 px blocks, used in 13
places), `stateHtml(kind, title, text)` with `empty` / `error` / `loading` (about 55 uses), reduced-motion CSS (11 blocks;
shimmer becomes still), page fade 0.12 s (10.2), `prefers-contrast` and `forced-colors` support, focus trap in dialogs,
Study return without placeholders (10.2), the Home refresh limits (10.2).

Gaps: skeletons are generic boxes, not the content's shape; Home reserves no space (the CLS above); `stateHtml` has no
offline / not-available / permission kinds, so some pages show an error or offline condition as text or as "empty";
safe toggles (Study lesson done, saved lessons, favourites, settings switches that call the API) wait for the server
before the UI changes; chat streaming appends at the end (no reflow above), images in news/markdown have no reserved
ratio in some cards.

### Android (Compose)
- Exists: `SkeletonCard` (used on 1 screen), `EmptyState` (about 25 uses, already "no data" vs "nothing matches"),
  `ErrorBanner` with retry, `BusyBanner`, `reducedMotion()` (in-app switch + system animator scale), `PageTransition` for
  main tabs, rail at ≥ 600 dp, `imePadding` on about 15 screens, 48 dp touch token, Roborazzi screenshot tests.
- Problems: Chat history and Memory flash "No … yet" before the first load (no loaded flag); Study courses and the lesson
  body show a bare spinner or nothing; Knowledge graph shows a failure as muted text (no retry); Agents and Career show
  plain text for empty/loading; Search's progress bar pushes results down; `Route` pages change with no transition; the
  card rise replays on every revisit; NoticeHost slides even with reduced motion; the system animator scale is read once.
- Toggles that wait for storage: lesson done/exercise, pin/archive, favourite, Studio lesson/task; News bookmark is
  optimistic without rollback.

## 2. Plan (each item names the platforms)

**P1 Skeletons (all three).** One shaped-skeleton helper per platform: `skel.list(rows)`, `skel.cards(n)`,
`skel.lesson()`, `skel.stats()` on Windows/Web; `SkeletonList`, `SkeletonCourseCard`, `SkeletonLesson` in Compose (built on
`SkeletonCard`). Shown only when nothing usable is cached and data is really loading (a 150 ms delay so fast loads show
no flash); cached content is shown at once and refreshed quietly. Areas: Home cards, chat history, Study courses and
lesson, Memory, Knowledge graph, Agents, Career, search results, Performance Center. Still under reduced motion.

**P2 Safe optimistic updates (all three).** One small helper per platform: apply the change, run it, keep it on success,
roll back + clear error on failure, ignore repeat taps while in flight, last-write-wins per item. Used for: lesson done,
exercise done, saved/unsaved lessons, favourites, pin/archive (Android), News bookmark rollback, API-backed setting
switches (Windows). Never for delete, restore, export, backup, model downloads or anything with a confirmation.

**P3 Layout stability (Windows/Web mainly).** Reserve Home's card areas with min-heights matching their skeletons and
fill in place (target start-up CLS < 0.1 at every width); fixed aspect ratio for news and markdown images; `overflow-wrap`
and scrollable tables/code in answers; keep the streaming bubble's position (no re-render above it); reserved space for
banners/progress (Android Search). Measured with the browser's layout-shift metric before/after.

**P4 Responsive (all three).** Fix the Study input below 24 px; check dialogs, tables, charts and the composer at the nine
widths and at 200 % zoom; large-screen density at 1440/1920 (content width, Home grid columns). Android: landscape and
keyboard-open screenshot tests, `minimumInteractiveComponentSize` on chip/text-button rows, font scale 1.3–2.0 checks.

**P5 Empty and other states (all three).** Extend `stateHtml` / a Compose `StateView` with kinds: no data, empty search,
loading, offline, permission unavailable, error (with retry), not available on this platform. Apply to the listed pages;
never an error shown as empty; no dummy data.

**P6 Transitions (all three).** Keep the 0.12 s opacity page fade; no replay of existing content on revisit (Android card
rise, Web chat messages); Android `Route` pages get the same short fade; reduced motion = no movement and no fades (re-read
the system setting on resume on Android); focus moves to the page heading after navigation (Windows/Web) and is announced.

**Accessibility and consistency.** Contrast check of text/status colours in light, dark and high-contrast themes; visible
focus on every control; headings order; form labels; error announcements (`role=alert` / live regions); colour-only status
gets an icon or text; consistent radii, spacing, button sizes and state cards. Tagline "Think. Learn. Create. Achieve." kept.
No WCAG certification is claimed.

**Measurements before/after:** start-up rendering and CLS, page switch time, DOM nodes, heap, skeleton duration,
interaction response (same script at the nine widths); Android screenshot sets at w360 portrait, w800 landscape,
keyboard open, font 2.0.

**Release:** 10.4.0-dev.1 / 10040001 from `D:\Abhify.AI` (branch `dev/10.4.0` created from the current state), release in
`release/Abhify.AI-10.4.0-dev.1`, same checks as 10.3 plus a new `web_ui_check.py` (widths, skeletons, empty states,
optimistic rollback, reduced motion, keyboard, CLS). No commit, tag, push or publication.
