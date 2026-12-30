# Abhify.AI roadmap after 10.1 (owner's list, 2026-12-29): what exists and what is new

Checked against the 10.2 source on Windows (W), Web (Wb) and Android (A). E = exists, P = partial, M = missing.
Only the P and M items need work; nothing that exists is rebuilt.

## Proposed order (one release line at a time, owner approval at each step)

| Version | Theme | Why this position |
|---|---|---|
| 10.2 | Performance and stability + Performance Center | the owner's current priority; half done |
| 10.3 | Smarter assistant and voice + Action Transparency | agreed earlier; a reviewed patch is parked |
| 10.4 | UI/UX and accessibility + Command Center coverage | agreed earlier |
| 10.5 | Study and learning | most of it exists; small gaps |
| 10.6 | Knowledge graph and memory | timeline and "what did I work on" |
| 10.7 | Career and productivity | coding practice, portfolio |
| 10.8 | Multimodal | biggest downloads; optional and hardware-adaptive |
| 10.9 | Agent workspace | builds on all of the above |

## Gaps per theme

**Performance (10.2):** P1-P5 in `ABHIFY_10_2_PERF.md` (Home refetch/rebuild, wake polling, Study stability,
diagnostics off the event loop, Performance Center). Database queries measured fast (15-35 ms): no change needed.

**Assistant and voice (10.3):** personal vocabulary (P; parked patch), push-to-talk shortcut on Windows (M), microphone
test with device choice on Android and Web (P), intent confidence before ambiguous actions (P; parked patch), Action
Transparency card: understood / action / why / result / can undo (P; preview, confirm and undo exist), voice accuracy
measured with a word-error benchmark first.

**UI/UX (10.4):** optimistic UI (P), systematic reserved sizes against layout shift (P), shared empty-state component on
Windows/Web (P), keyboard shortcut list and more shortcuts (P), customizable sidebar (P), recently used pages (P), a
palette on Android (M), Command Center also searching study courses, settings and installed models (P), one search
experience on Web (P). Exists: skeletons, themes, customizable Home, Ctrl+K, screen-reader basics, page fade.

**Study (10.5):** course import from the user's own PDFs, screenshots and notes (P), encrypted course export/import
(P; export is plain JSON today), adaptive quiz difficulty (P), study plans by available time (P). Exists: source label,
AI tutor, spaced repetition, unified "Due today" queue, weak-topic analytics, offline.

**Knowledge and memory (10.6):** timeline (M), "what did I work on last week" across projects, notes, chats and tasks
(P), related content on Android (P). Exists: graph, retrieval, inspect/correct/delete.

**Career (10.7):** coding practice (M), portfolio tracker (P), resume analyzer on Windows/Web (P). Exists: job skill
gap, mock interview coach, roadmap, weekly report, goals, daily planner.

**Multimodal (10.8):** screenshot-to-task (M), voice questions about a document (M), model-written transcript and video
summaries (P; rule-based today), image understanding on Web (M), local image generation (M; large download, needs
approval). Exists: OCR and vision on Windows, document Q&A, transcription, multimodal search on Windows.

**Agent workspace (10.9):** visual workflow builder (P; form-based today), scheduled workflows (P; scheduled AI tasks
only), agent evaluation (M). Exists: specialist agents, planning, tool calling, approval checkpoints, history, retry.
All agent tools keep passing the privacy firewall; no unrestricted autonomous execution.
