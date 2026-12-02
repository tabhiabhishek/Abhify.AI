# Abhify.AI accessibility register

**Status:** register started 2026-11-26. **No full accessibility audit has been done yet.**

- Entries marked *Observed* come from code reading and screenshots taken during development, not from an audit with assistive technology.
- *Not audited* means unknown.

**Target:** WCAG 2.2 AA on Windows (the PWA UI) and Web; Android accessibility guidelines (TalkBack, touch targets, font scaling).

## Method (for the 7.5 audit)

1. **Automated:**
   - axe-core (vendored, offline) on every Web/desktop screen in light and dark themes, at 390 px and 1366 px;
   - Android Accessibility Scanner on the owner's phone (physical).
2. **Manual:**
   - keyboard-only walkthrough (Windows/Web);
   - NVDA (Windows) and TalkBack (Android) on the core flows: chat, voice, Study lesson and quiz, Privacy Center, settings, backup;
   - 200% zoom / largest font.
3. **Every finding gets an ID, a severity (A = blocker, B = serious, C = minor) and a remediation milestone.**

## Register

| ID | Area | Platform | Item | Evidence | Status | Severity | Remediation |
|---|---|---|---|---|---|---|---|
| A11Y-001 | Privacy Center | W B | Uses `role="dialog"` with `aria-labelledby`, `aria-live="polite"` for changes, real `<input type=checkbox>` with labels | Observed (code) | Not audited | — | Verify with NVDA/keyboard in 7.5 |
| A11Y-002 | Section headings | W B | `.set-h` headings are visually uppercase via CSS (screen readers read normal case; fine). Contrast of muted headings not measured | Observed (screenshot) | Not audited | — | Contrast check (axe) |
| A11Y-003 | Answer meta lines ("Used:", "Searched the web for:") | W B | Small muted text (`--fs-xs`); contrast unmeasured | Observed | Not audited | — | Contrast check; consider `--fs-sm` |
| A11Y-004 | Chat input and microphone button | W B | Mic button has an accessible name (`aria-label`) | Observed (code) | Not audited | — | Keyboard and NVDA test |
| A11Y-005 | Phone layout 390 px | B | No horizontal overflow on the Privacy Center (automated check) | Automated (2026-11-26) | Partial | — | Extend to all screens |
| A11Y-006 | Android switches (`SwitchRow`) | A | Title + subtitle text; TalkBack labelling not verified | Observed (code) | Not audited | — | TalkBack pass |
| A11Y-007 | Android touch targets | A | Not measured | — | Not audited | — | Accessibility Scanner |
| A11Y-008 | Voice-only use | A W B | Hands-free conversation exists; wake word not available on Android/Web | Observed | Not audited | — | Document alternatives |
| A11Y-009 | Motion | W B | Intro logo reveal animation; `prefers-reduced-motion` handling not verified | Observed | Not audited | — | Check and honour reduced motion |
| A11Y-010 | Language of page / dynamic text | W B | `lang` attribute present? Not verified | — | Not audited | — | Check in audit |

## Remediation policy

- **Severity A** findings block the release they're found in.
- **B** findings get fixed in the next milestone.
- **C** findings are tracked here.
