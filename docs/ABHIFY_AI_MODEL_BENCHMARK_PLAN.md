# Abhify.AI model benchmark plan

**Goal:** repeatable measurements of local models per device, so the hardware-aware recommendations rest on numbers.

**Status:** plan. No benchmark results are claimed here.

**Rules:**
- **Local only.** Nothing is sent online.
- **No new model downloads without owner approval.** Benchmarks use models already installed.
- **Results are labelled with the exact device, model file, quantisation and app version.**
- **Owner-device runs are labelled "physical"; Sandbox and emulator runs are labelled as such.**

## 1. What is measured

| Metric | Definition | Tool |
|---|---|---|
| Load time | from request to the first token being possible (model resident) | timer around the runtime load |
| First-token latency | prompt sent → first token, p50/p95 over N = 10 runs | runtime callbacks |
| Throughput | generated tokens / second (decode), p50 | Ollama `eval_count / eval_duration`; llama.cpp timings; WebLLM stats |
| Prompt processing | prompt tokens / second | Ollama `prompt_eval_*`; llama.cpp |
| Peak memory | resident set during generation | Windows: `psutil` on the Ollama process; Android: `Debug.getNativeHeapAllocatedSize` + `ActivityManager`; Web: not measurable reliably (report as n/a) |
| Quality | pass rate on a fixed local suite: Study JSON MCQ validity, lesson section compliance, arithmetic, RAG citation faithfulness | existing `QUALITY_PROBES` (study_plus), `eval_local.py`, Android `V36Test` retrieval eval (opt-in) |
| Energy (Android) | battery % per 10 answers (screen on, fixed brightness) | physical only |

## 2. Fixed workload

- **Prompts:** 12 prompts (short Q&A, code fix, summarise 1,500 words, Study JSON, RAG with 4 excerpts), versioned in `backend/tests/data/bench_prompts.json`. That file is a planned deliverable.
- **Sampling:** temperature 0.2, fixed seed where the runtime supports it, max 256 tokens.
- **Runs:** warm-up 1 run (discarded), then 10 measured runs per prompt.

## 3. Devices and models

| Device | Runtime | Models (already installed) |
|---|---|---|
| Owner laptop | Ollama | the installed chat models (e.g. `qwen2.5`, `llama3.2`), `nomic-embed-text` |
| Build PC (no GPU) | Ollama | the same where present |
| Owner phone (Redmi K50i) | llama.cpp | the installed GGUF models |
| Web (Chrome, WebGPU) | WebLLM | Qwen 2.5 1.5B / Llama 3.2 1B (if already cached) |

## 4. Deliverables (next implementation)

1. `backend/tools/bench_local.py`: runs the workload against Ollama and writes `bench-<device>-<date>.json`.
2. Android: an opt-in debug screen (developer settings) that runs the same workload on the phone model and exports JSON. **No upload.**
3. Web: an opt-in page in Settings → Models, run only when the user starts it.
4. `docs/benchmarks/`: results tables. The recommendation thresholds in `hardware_advisor.py` / Android `ModelSelector` are updated only from these numbers.

## 5. Acceptance (AC-REL-BENCH)

| ID | Requirement |
|---|---|
| BENCH-01 | Two runs on the same device differ by ≤ 10% p50 throughput |
| BENCH-02 | Every result file records device, model hash, quantisation, app version and date |
| BENCH-03 | Nothing leaves the device during a run (network capture) |
