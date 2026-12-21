# Abhify.AI 9.2.x: Feature Validation Matrix

Date: 2026-12-15. Build: **9.2.0-dev.2** (`release/Abhify.AI-9.2.0-dev.2/`). The statuses use the same rules as the 9.2.0 feature audit:

| Status | Meaning |
|---|---|
| PASS | The behaviour is checked by automated functional tests on that platform (saved and read back, failures handled, privacy rules enforced) |
| PARTIAL | The logic is tested, but part of it can only be proven on real hardware or a real outside service, or a known limitation remains |
| FAIL | Broken in this build |
| NOT TESTED | No verification possible |
| N/S | Not supported on that platform, by design |

Evidence: **U** unit/functional tests, **S** simulated device (Robolectric), **R** screen rendering, **SB** Windows Sandbox, **C** headless Chrome, **P** physical device.
"Physical" is the last column. **No 9.2.0-dev.2 feature has been tested on a physical device yet.**

| # | Feature | Android | Windows | Web | Evidence (dev.2) | Physical (dev.2) |
|---|---|---|---|---|---|---|
| 1 | Home dashboard and navigation | PASS | PASS | PASS | U, R | Pending |
| 2 | Chat and conversation management | PASS | PASS | PARTIAL | U, S | Pending (dev.1: phone chat with Qwen2.5 1.5B worked) |
| 3 | Adaptive AI and model routing | PASS | PASS | N/S | U (shared cases), S | Pending |
| 4 | Model Hub and benchmarking | PARTIAL | PARTIAL | N/S | U, S, R | Pending (real speed, temperature, GPU) |
| 5 | Model switching and memory (start guard, GPU→CPU) | PARTIAL | PASS | N/S | U, S | Pending |
| 6 | **Android music control** | **PARTIAL** (was FAIL in dev.1) | N/S | N/S | U, S: 23/23 incl. the owner's sentence | **Pending: first priority** |
| 7 | Personal knowledge graph | PASS | PASS | PASS | U (21 shared cases on all three), S, R, C | Pending |
| 8 | Connections (confirm, hide, link, unlink, related-to) | PASS | PASS | PASS | U, S, C | Pending |
| 9 | Memory and semantic search | PASS | PASS | PASS | U, S | Pending |
| 10 | Documents and file analysis | PASS | PASS | PASS | U, S, R | Pending |
| 11 | Study and MCQs | PASS | PASS | PASS | U, S, R | Pending |
| 12 | Learning paths and Career | PASS | PASS | PASS | U, R | Pending |
| 13 | Projects, notes, tasks, AI tasks | PASS | PASS | PASS | U, S, R | Pending |
| 14 | Goals and progress | PASS | PASS | PASS | U, R | Pending |
| 15 | Calendar and Focus | PASS | PASS | PASS | U, R | Pending |
| 16 | Routines | PASS | PASS | N/S | U | Pending |
| 17 | Voice (speech recognition, text-to-speech) | PARTIAL | PARTIAL | PARTIAL | U, S | Pending (real microphone) |
| 18 | Wake word | PARTIAL | PARTIAL | N/S | U, S | Pending (real microphone) |
| 19 | Audio/video transcription | N/S | PARTIAL | N/S | U (fake speech model) | Pending |
| 20 | Privacy Center and AI Privacy Firewall | PASS | PASS | PASS | U (shared cases), C (own host only) | Pending |
| 21 | Online providers and fallback | PARTIAL | PARTIAL | PARTIAL | U (fake providers) | Pending (no real keys used) |
| 22 | Settings and personalization (incl. new "Jump to") | PASS | PASS | PASS | U, R (Jump-to row rendered in Assistant & voice) | Pending |
| 23 | Backup and restore | PASS | PASS | PASS | U, SB upgrade keeps data | Pending |
| 24 | Offline operation | PASS | PASS | PASS | U, C offline | Pending |
| 25 | Accessibility and responsive UI | PARTIAL | PARTIAL | PARTIAL | R, contrast tests | Pending (TalkBack/NVDA) |
| 26 | Installation and upgrade | PARTIAL | PASS | PASS | APK checks; SB 34/34 + 42/42; C cache upgrade | Pending (dev.1 by USB kept data; tap-to-install refused, BUG-4) |
| 27 | Live information and news | PASS | PASS | PASS | U, R | Pending |

## Totals

| | dev.1 audit | dev.2 |
|---|---|---|
| Applicable cells | 73 | 73 |
| PASS | 55 | 55 |
| PARTIAL | 17 | **18** (music moved from FAIL to PARTIAL: fixed and tested automatically, not yet on the phone) |
| FAIL | 1 | **0** |
| NOT TESTED | 0 | 0 |
| Automated validation (PASS / applicable) | 75 % | **75 %** |
| Physically validated in dev.2 | — | **0** |

Music control is **not** counted as PASS until it works on the owner's phone. The 75 % is automated coverage only. It is not a device validation figure.
