# Abhify.AI 8.0: UI/UX audit

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Baseline | 8.0.0 workspace (uncommitted) on `release/7.0.0` @ `f833603` |
| Version | `backend/version.py` 8.0.0, Android 8000099 / 8.0.0 (unchanged) |
| Release folders | 7.2.1 … 8.0.0, fingerprinted before any change (82 files) |
| Method | Real screenshots of the desktop app at 1440 × 900 and 390 × 844, dark and light (13 pages), before and after (`scratchpad/ui_before`, `ui_after1`); a sweep that opens every page; code review |

## 1. Baseline findings

| # | Area | Finding | Severity | Action |
|---|---|---|---|---|
| U1 | Chat (phones) | Long answers were **clipped at the right edge**: a long code line or table made the message wider than the screen, and the chat cut off the text | High | **Fixed:** `min-width: 0`, bubbles capped to the chat width, code and tables scroll inside |
| U2 | Chat | Nested Markdown lists were flattened into a separate list | Medium | **Fixed:** real nesting in `md()` (headings kept exactly as before; a test pins them) |
| U3 | Sidebar (desktop) | **Knowledge did nothing:** the `documents` launcher entry had been commented out by a trailing comment since 7.4.0-dev.1 (confirmed in the 8.0.0 release build) | High | **Fixed**, plus a regression test that every sidebar destination has a live launcher entry |
| U4 | Sidebar (desktop) | About 20 entries; it scrolled on laptop heights | Medium | Compact 34 px rows on mouse/trackpad screens (touch keeps 44 px) |
| U5 | Home | The hero said "Ask Abhify" with no product line; no shortcuts to Knowledge, News, Abhi actions, Overview or Voice-first | Medium | Identity line, clearer placeholder, a shortcut row (10 existing features) |
| U6 | Home | No model recommendation | Medium (assignment) | Recommendation card on all three platforms (see the compatibility report) |
| U7 | Home "New chat" shortcut | Stayed on Home | Low | Fixed: opens the chat |
| U8 | Header subtitle (phones) | "Your local AI workspace", truncated | Low | "Personal AI Assistant" |
| U9 | Study light theme | The "Daily revision" button looks pale | Info | It's the **disabled** state when nothing is due. Kept |
| U10 | News | Placeholder art for stories without images; the mic button overlaps the last card on phones | Low | Kept (the placeholder is honest; the mic button is the existing floating action) |
| U11 | Text quality | No page overflowed horizontally at either width; 0 JavaScript errors | — | — |

## 2. What was not redesigned, and why

The 7.0 "Synapse" interface is already consistent. It has one token set, bundled fonts, documented contrast, skeletons, unified empty and error states, and reduced-motion support. A full visual rewrite would carry regression risk without fixing a verified problem. This pass fixed the verified defects (U1–U8) and added the Home pieces the assignment asked for.

- **Study and News** were reviewed on both widths and themes: readable, no overflow, working controls. No structural change.
- **Android** visuals were changed only where they can be verified by unit tests: the recommendation card and the routing labels. No phone or emulator is available here.

## 3. Verification

| Check | Result |
|---|---|
| Page sweep, desktop and Web | All 5 tabs, all launcher destinations (now including Knowledge) and all Home shortcuts open; 0 JS errors |
| Unlabelled controls on Home | 0 (both platforms) |
| Phone-width chat | The last answer's bubble fits the viewport; nested list present |
| Before/after screenshots | `scratchpad/ui_before/*.png`, `scratchpad/ui_after1/*.png` |
| Overflow at 1440 / 390, dark and light | None |

## 4. Proposals needing approval (not done)

1. Change the default assistant name to **Abhi**. This affects identity rules and wake phrases on all platforms.
2. Restructure the desktop sidebar into Navigate / Abhi / Workspace / System groups. Tests pin the current group, and the change is visible.
3. Unify Android's bottom-bar areas with the desktop's. This is a navigation architecture change.
