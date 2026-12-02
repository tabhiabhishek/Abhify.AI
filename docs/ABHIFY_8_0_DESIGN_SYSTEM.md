# Abhify.AI 8.0 design system ("Synapse")

There is one design system, shared by Windows/Web (`frontend/styles.css` `:root`) and Android (`ui/Theme.kt` `Brand`, `Dimens`). It was introduced in 7.0 and is kept in 8.0; no second system was added. This document describes it as it exists, plus the 8.0 UI-pass additions.

## 1. Identity

**Abhi: Personal AI Assistant, powered by Abhify.AI.**

| Element | Text |
|---|---|
| Header subtitle (no name set) | "Personal AI Assistant" |
| Home hero line | "Your personal AI assistant, powered by Abhify.AI. Private by default: it runs on your own device." |

The assistant's spoken and written name comes from the existing identity setting, which defaults to "Abhify". Changing that default to "Abhi" needs approval: see the final report.

## 2. Colour tokens (dark)

| Token | Value | Use | Contrast |
|---|---|---|---|
| `--bg-0` | #06070D | App background (obsidian) | |
| `--bg-1` | #090A13 | Navigation, inputs, code | |
| `--surface` / `--raised` / `--raised-2` | #0C0E1A / #121527 / #1A1E36 | Cards / sheets and toasts / menus and hover | |
| `--text` | #EEF0FF | Body text | 17.8:1 |
| `--muted` | #AEB4D6 | Secondary text | 9.9:1 |
| `--text-3` | #8A92B8 | Metadata, eyebrows | 6.6:1 |
| `--violet` / `--violet-2` | #9D7BFF / #C9B8FF | Primary fill / violet text | 11.3:1 for text |
| `--cyan` / `--cyan-2` | #3DE0FF / #8FEFFF | Live data / cyan text | 15.3:1 |
| `--ok` / `--warn` / `--bad` | #34D399 / #FBBF24 / #F87171 | States | |
| `--focus` | #8FEFFF | Focus ring | |
| `--brand-grad` | violet → cyan | Send button, core | |

The light theme redefines the same tokens (`--line` #DCD8F0 and so on) under the existing theme switch (`data-theme`). Android mirrors them: `Brand.Bg1` #06070D, `Violet` #7350F5 (white text 5.0:1), `Synapse` #9D7BFF, `Cyan` #3DE0FF, `LightBg` #F6F5FF.

## 3. Typography

| Role | Font | Notes |
|---|---|---|
| Body and UI | Inter (bundled `fonts/Inter.ttf`, SIL OFL) | Falls back to Segoe UI Variable, then the system font |
| Display (greeting, hero) | Space Grotesk (bundled) | |
| Code, eyebrows, metadata | JetBrains Mono (bundled) | |

- **Scale:** `--fs-xs` .75rem, `--fs-sm` .8125rem, `--fs-md` .9375rem (chat), `--fs-lg` 1.125rem, `--fs-xl` 1.5rem, `--fs-2xl` 2rem.
- **Phones:** chat text is 1rem.
- **Line height:** chat 1.6, code 1.55.

## 4. Spacing, radii, elevation

| Group | Values |
|---|---|
| Spacing | `--sp-1`…`--sp-8` = 4, 8, 12, 16, 20, 24, 32, 48 px |
| Radii | `--r-xs` 6, `--r-sm` 10, `--r-md` 12, `--r-lg` 16, `--r-xl` 20, `--r-pill` 999 |
| Elevation | `--elev-0`…`--elev-3`, card shadows, `--glow-core` |
| Android | `Dimens.gutter` 16 dp, `Dimens.gap` 12 dp, plus field radii |

Touch targets are `--tap` (44 px+). The compact sidebar rows (34 px, see section 6) apply only to mouse and trackpad screens.

## 5. Components

The existing set is used everywhere:
- `.btn` (primary / ghost / sm), `.chip`, `.card` and `.b-card`, `.sheet` and `.sheet-backdrop` (bottom sheet on phones, full page on desktops: `.as-page`);
- `.field` and `.input`, `.tag`, toasts, `stateHtml()` for empty, error and loading states (one look everywhere);
- `.skel-line` loading skeletons, `.code-block` (language label + Copy), `.md-table`.

On Android: `SettingsGroup`, `BentoCard`, `NavRow` (with the glyph→icon map `AppIcons`), `ScreenTitle`, `PageBody`, `InfoNote`, `DialogText`. Dialog button rows use `FlowRow`, a rule enforced by a test.

## 6. Additions in the 8.0 UI pass

| Component | Description |
|---|---|
| `.home-shortcuts` / `.home-sc` | Shortcut tiles on Home. They reuse the sidebar's own SVG icons. 10 columns on desktop, 5 below 1,100 px, compact 5 columns with wrapping labels on phones |
| `.model-rec` | The recommendation card: a green-tinted border, a "Compatible" tag, a fact list (`.rec-facts`), four actions |
| `.hero-tag` | The identity line in the hero |
| Chat | `.msg > .bubble { min-width: 0 }`, and bot bubbles `max-width: min(72ch, 100% − avatar)`. Code and tables scroll inside their own box instead of widening the message (this was the phone clipping bug) |
| Sidebar | On pointer-fine screens ≥ 900 px, Workspace rows are 34 px |
| Earlier 8.0 additions | Overview grid (`.os-grid`), voice-first banner (`.voicefirst-bar`), image preview (`.vision-img`) |

## 7. Motion

- Existing tokens: `--dur-base`, `--ease`, `--ease-out`.
- Messages fade in (`msgIn`). Cards lift slightly on hover. The core pulses only while busy.
- With `prefers-reduced-motion: reduce`, animations and transforms are switched off, including those of the new shortcut tiles and the recommendation card.
- No continuous decorative animation was added.

## 8. Accessibility rules

- Every control has a label or text: the E2E tests count 0 unlabelled controls on the checked pages.
- Focus is visible (`--focus`, `:focus-visible` outlines).
- Status regions use `role="status"` / `aria-live`.
- Colour is never the only signal: tags carry text such as "Compatible", "On" and "Off".
- Contrast values are documented next to each token.
