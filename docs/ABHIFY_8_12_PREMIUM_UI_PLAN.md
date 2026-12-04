# Abhify.AI 8.12: premium look and feel (plan)

**Date:** 2026-12-03 · **Base:** 8.11.1 (Android validated on the owner's phone; Windows laptop re-check pending; not committed) · **Rule:** extend, don't replace; no new permissions, no database schema change, no new network access.

## Owner requests (all platforms: Android, Windows, Web)

| Area | Request | Plan |
|---|---|---|
| Pending from 8.11.1 | Voice favourites; online voices with a note; Jarvis-like voice; names Abhify/Abhi/Custom; settings categories; nicer desktop sidebar | Section "Pending" below |
| Home | The Android "Today with Abhi" rows look like a list | Cards: a 2-column grid of tiles (Top 3, Agenda, Focus, Goals, Habits), each with an icon, a value and one action |
| Micro-interactions | Page transitions, hover/press, skeletons, success/error notifications, animated progress, consistent feedback | Shared motion tokens; styled toasts with icon + colour per kind; skeletons on every async page; press scale; progress bars animated; all respect "reduce motion" |
| Navigation | Desktop compact collapsible sidebar; mobile bottom nav; tablet rail; consistent icons; no duplicates | Desktop sidebar: grouped, larger hit areas, collapse to icons (remembered); bottom nav and tablet rail exist (8.10); duplicate check |
| Personalization | Dark/light/system, accent colour, compact/comfortable, text size, Home customization, assistant appearance and voice | One "Appearance" category in Settings on every platform; Home sections can be hidden and reordered |
| Workspace | Consistent cards; search across features; recent and pinned; clear empty states; contextual shortcuts | Shared card component; feature search; empty states that say what the feature does and offer one action |
| Text rendering | Answers should look premium | Answer typography, code blocks with language label and Copy, tables, quotes, callouts, smoother streaming |
| Settings | Categories; the text-formatting page should look good | Categories with icons; each setting card has a title, a one-line description and a live preview where it helps |

## Pending items (decided 2026-12-03)

- **Voices:** a ☆ on every voice; the list shows only starred voices (+ "Show all"), saved by the voice's real name. It replaces the Female / Male / AI Robot / Deep … style buttons on desktop/web, and the numbered list on Android.
- **Online voices** (Google on Android, Edge "Online (Natural)" on desktop): allowed. The first time, a note says the answer text goes to that company to be spoken. Offline voices remain the default.
- **Jarvis-like style:** a calm British male natural voice (Piper "northern_english_male", CC BY-SA 4.0, 63 MB, on request, SHA-256 `41199d55…bf2fb`), checked working with the bundled engine. No copy of any actor's voice.
- **Assistant name:** chips for Abhify and Abhi, plus a Custom field.

## Suggestions (from the audit)

1. **One design-token file per platform** (colours, radius, spacing, motion durations), so accent, density and text size change everything at once and stay consistent.
2. **Motion budget:** 150–250 ms transitions, no animation over 400 ms; everything off with the system "reduce motion" or the app's own switch.
3. **Empty states with one action** ("No goals yet — Add your first goal") instead of "None yet".
4. **Home customization stays simple:** show/hide + move up/down. No drag-and-drop on Android TV-style focus, to keep it accessible.
5. **Measure:** screenshots at 360/412 px (Android) and 320–1920 px (web) in dark and light, before and after, and frame timing on the emulator.
