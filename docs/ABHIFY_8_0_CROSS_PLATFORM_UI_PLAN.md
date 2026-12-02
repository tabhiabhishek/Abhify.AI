# Abhify.AI 8.0: cross-platform UI plan

Three independent applications with one visual language:
- **Windows:** the local backend plus the shared web UI, in an Edge app window.
- **Web:** the same UI in standalone mode (`abhify-platform=web`), using browser storage and the on-device model.
- **Android:** native Compose.

No platform depends on another, and there is no sync.

## 1. Navigation

| | Windows (desktop) | Web | Android |
|---|---|---|---|
| Main areas | Sidebar: Home, AI Assistant, Study, News, More | Same, plus a bottom bar on phones | Bottom bar: Chat, Career, Study, Documents, Knowledge; ⚙ Settings in the header |
| Everything else | Sidebar Workspace group (compact rows on mouse screens), Ctrl+K palette, brand launcher | Same; image questions hidden | More screen rows (NavRow), Home cards |
| New in 8.0 | Home shortcuts tile row | Home shortcuts | Home model card, Voice-first chip, Overview and Text-from-image rows |
| Back | Esc closes the page | Esc or browser back | System Back closes overlays first |

## 2. Responsive rules (Windows/Web)

| Breakpoint | Layout |
|---|---|
| ≥ 900 px with a pointer | Sidebar visible, compact Workspace rows, pages open as full pages (`.as-page`), shortcuts in 10 columns (≥ 1,100 px) |
| 520–1,100 px | Shortcuts in 5 columns, dashboard cards in fewer columns |
| < 520 px (phones) | Bottom bar, sheets slide up, shortcuts in 5 compact columns with 2-line labels, chat text 1rem |
| Chat on every width | Messages never exceed the chat width; code and tables scroll inside their box (fixed in this pass) |

**Verified (headless Chrome):**
- No horizontal overflow at 1440 × 900 or 390 × 844, in dark and light mode, on the pages checked: Home, Chat, Study, News, More, Overview, Goals, Actions, Research, Skills, Calendar, Focus, Settings.
- At 390 px the last chat answer measured inside the viewport.

## 3. Platform-specific behaviour kept

| Platform | Kept |
|---|---|
| **Windows** | Keyboard shortcuts (Ctrl+K, Esc, Enter / Shift+Enter in chat); high-DPI vector icons; the per-chat model picker with real model tags; the local image model |
| **Web** | Browser storage only; the on-device model; no backend calls; no image questions; recommendations from the browser's own report |
| **Android** | `imePadding` on input screens, so the keyboard doesn't cover the composer; safe drawing padding; TalkBack descriptions; device-specific model recommendation; WorkManager reminders |

## 4. Changes in this pass, by platform

| Change | Windows | Web | Android |
|---|---|---|---|
| Honest note on false action claims | ✓ | ✓ | ✓ |
| Model recommendation on Home | ✓ (`/setup/recommendation`) | ✓ (browser report) | ✓ (`ModelSelector.upgrade`) |
| Chat clipping fix, nested lists | ✓ | ✓ | (native renderer, unaffected) |
| Home shortcuts and identity line | ✓ | ✓ | — (Home already has hero, Today, cards) |
| Compact sidebar | ✓ | ✓ (desktop browsers) | — |
| Knowledge sidebar entry restored | ✓ | ✓ | — |
| Auto routing honours the selected provider; Auto chip names the model | — | — | ✓ |

## 5. Not changed (would need approval or a device)

- Merging the Android bottom-bar structure with the desktop's: a navigation architecture change.
- Renaming the default assistant from "Abhify" to "Abhi": identity rules and wake phrases.
- Android visual changes beyond the cards above: they can't be checked without a phone or emulator. No emulator image is installed on this PC.
