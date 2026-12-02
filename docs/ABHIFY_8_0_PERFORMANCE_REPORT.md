# Abhify.AI 8.0: performance report (UI pass)

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Measured on | This PC: Intel Xeon E-2288G, 16 cores; RTX A2000 12 GB; 15.8 GB RAM |
| Method | Headless Chrome via CDP, the desktop app with an isolated data folder (`scratchpad/perf80.py`) |
| Physical phone measurements | **Not available** (no device) |

## 1. Windows/Web shell

| Measure | Result | Notes |
|---|---|---|
| DOMContentLoaded | 360 ms | Navigation timing |
| Load event | 401 ms | |
| First contentful paint | 672 ms | Headless; includes font load |
| `renderHome()` | 14 ms | All Home cards, including the new shortcuts. The model recommendation is checked at most every 10 minutes, because it reads the hardware |
| Rendering 500 chat messages (250 exchanges with lists and code) | 405 ms | `addMsg` + `botHtml`, about 0.8 ms per message |
| Scrolling the 500-message chat | 17.4 ms per frame | About 57 fps |
| DOM nodes after 500 messages | 7,309 | |
| Shell sizes | app.js 362 KB, styles.css 125 KB, index.html 91 KB | 8.0 modules: os-ui 16 KB, os-core 14 KB, actions-ui 21 KB, vision-ui 6 KB; all lazy-loaded on first use |

**Result.** No change was needed: long conversations stay smooth, and Home renders in 14 ms. The UI pass added about 4 KB of CSS and one lazy-loaded section. No new dependencies or fonts were added (Inter, Space Grotesk and JetBrains Mono were already bundled).

## 2. Shared rules (Python vs JS, identical output, median of 5)

| Operation | Python | JS |
|---|---|---|
| Monthly review (20,000 learning events, 2,000 focus sessions, 200 goals, 100 habits) | 19.1 ms | 13.7 ms |
| 1,000 model replies validated | 13.5 ms | 9.6 ms |
| 999 plans | 29.3 ms | 15.9 ms |
| Reminders for 100 habits | 4.5 ms | 3.7 ms |

## 3. Backend

All 79 GET routes without parameters respond without a server error. Slowest:

| Route | Time | Why |
|---|---|---|
| `/setup/advice` | 1.6 s | Reads the hardware: GPU query, disk, Ollama |
| `/models` | 1.4 s | |
| `/system/performance` | 1.0 s | |

Home uses the cached recommendation (10-minute throttle), so this cost isn't paid on every Home visit.

## 4. Model and AI timings (real, this PC)

| Task | Time |
|---|---|
| AI action suggestion (llama3.2), first call (model loading) | 22.7 s |
| Same, once loaded | 3.1 s |
| llama3.2 short answer | 142–151 tokens/s |
| qwen2.5 7B short answer | 25.6–40.9 tokens/s |

## 5. Android

Not measured on a device. The UI pass changed one card (the model recommendation, computed from in-memory device facts) and labels; no new background work was added. Habit reminders (8.0) run a WorkManager check every 15 minutes, and only while a habit has a reminder.
