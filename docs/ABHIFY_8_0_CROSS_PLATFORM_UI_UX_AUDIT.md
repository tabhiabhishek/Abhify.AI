# Abhify.AI 8.0.0: cross-platform UI/UX audit (stabilization cycle)

| Item | Value |
|---|---|
| Date | 2026-12-01 |
| Version | No version change |
| Builds | No new builds |
| Previous UI pass | `ABHIFY_8_0_UI_UX_AUDIT.md`, `ABHIFY_8_0_DESIGN_SYSTEM.md`, `ABHIFY_8_0_CROSS_PLATFORM_UI_PLAN.md` |

## 1. Method (measured, not subjective)

**Viewport sweep** (`scratchpad/viewports80.py`, the desktop app with isolated data):

| Dimension | Values |
|---|---|
| Pages (23) | Home, Chat (with a long answer: nested list, wide table, long code line, long URL), Study, News, More, Overview, Goals, Abhi actions, Research, Skills, Calendar, Focus, Memory, Knowledge, Privacy, Settings, Tasks, Projects, Models, System, Ask about an image, Question Bank, MCQs |
| Widths (6) | 360, 390, 430, 768, 1280, 1440 px |
| Themes (2) | Dark and light |
| Total | **276** combinations |

**For each combination it checks:**
- horizontal page overflow;
- elements sticking out of the viewport without their own scroll area (clipped buttons or text);
- text under 11 px on widths below 800 px;
- buttons under 24 px on touch widths;
- JavaScript errors.

**Screenshots** of every page at 360 and 1280 px are in `scratchpad/vp80b/`.

## 2. Results

| Run | Overflow / clipped | JS errors | Small text | Tiny buttons |
|---|---|---|---|---|
| Before this cycle's fixes | 0 / 276 | 0 | Bottom-tab labels 10.9 px at ≤ 380 px (46 pages); tablet-rail labels 10.5 px (46 pages); metadata 10.8 px | 0 |
| After | **0 / 276** | **0** | Only metadata `small.muted` 10.8 px (16) and the model capability badge `.cap` 10.9 px (8): decorative, kept | 0 |

**Chat** at 360/390/430 px: the long answer stays inside the screen. Code and tables scroll inside their own box, nested lists render, and URLs wrap. This rests on the previous cycle's fix and is re-checked here.

## 3. Findings and changes

| # | Platform / page | Finding | Change |
|---|---|---|---|
| UX1 | Windows / Web at phone width: **More** | Phones don't show the sidebar, but More lacked Calendar, Focus, Goals & habits, Skills & jobs, Research, Abhi actions, Abhi overview, Voice-first mode and Ask about an image (Windows app). They could only be found via search | **Added** two More groups, "Plan & track" and "Abhi", plus a test that every sidebar destination is in More |
| UX2 | Windows / Web: bottom tabs (≤ 380 px) and tablet rail | Labels 10.5–10.9 px | 11.5 px (tabs) and 11 px (rail); still fit at 360 px |
| UX3 | Web: offline | The service worker never installed in the standalone package (see the bug report) | Fixed: Web works offline after one load again |
| UX4 | Android | Keyboard: chat and input screens use `imePadding` with `adjustResize`. Back: 12 `BackHandler`s, overlays close first. Every page is in More. Dialog button rows wrap (test-enforced) | No change needed (code review + JVM tests; no device or emulator here) |
| UX5 | All platforms | Study, News, Knowledge, Calendar, Focus, Memory, Privacy and Settings: no overflow, readable at every width | No change |

## 4. By platform

| Platform | Status |
|---|---|
| **Windows** | Sidebar and Ctrl+K reach every page (the Knowledge entry was restored last cycle). Pages open as full pages on wide screens. Compact Workspace rows on mouse screens. Resizing to 768/1280/1440 px gives no overflow |
| **Web** | The same UI with browser storage. Deep links `/study`, `#news` and refresh work. No other host contacted. Offline install fixed. More now reaches every page on phones |
| **Android** | Native Compose. Bottom areas Chat, Career, Study, Documents, Knowledge plus a More screen with all 7.4–8.0 rows. Visual checks need a device. **Not performed** |

## 5. Accessibility

- 0 unlabelled controls on Home and the 8.0 pages (desktop and Web E2E).
- Focus is visible.
- Status regions use `aria-live`.
- Reduced motion turns off the new animations.
- Navigation labels are now at least 11 px.

## 6. Not changed (approval required)

1. Sidebar regrouping.
2. Android navigation restructuring.
3. Default assistant name change.

These were proposed in the previous report.
