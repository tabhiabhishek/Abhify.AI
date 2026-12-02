# Abhify.AI 8.0: device-specific model compatibility and Home recommendations

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Workspace | 8.0.0 |
| Version | No version change |

## 1. Rules: never recommend an unverified model

Each platform judges only **its own device**. A model that suits one platform is never assumed to suit another.

| Platform | Facts used (each labelled verified or estimate) | Candidate models | Recommended only if |
|---|---|---|---|
| **Windows** | OS, CPU, RAM total and available, NVIDIA GPU and VRAM (driver-verified), free disk in the Ollama models folder, Ollama running, installed models (`hardware_advisor`) | The catalog in `model_catalog.json`: sizes, digests, quantization and licences read from the Ollama registry | Compatible **and** comfortable (VRAM or RAM headroom, disk + headroom), not installed, not "Library only", a **higher tier** than the current default, and Ollama reachable |
| **Android** | API level, CPU ABIs, total and available RAM, low-RAM class, free storage, temperature, battery (`DeviceProbe`) | `model_catalog.json` GGUFs with pinned URL and SHA-256 | Passes every `ModelSelector.check`, is **comfortable right now** (leaves 3.5 GB for Android, fits in free memory, not overheating), not installed, larger than the active model, and the active model is in the catalog |
| **Web** | WebGPU adapter, device memory as the browser reports it (rounded or capped), storage this site may use (`ondevice.capabilities`) | The two on-device models (sizes measured from their caches) | `chooseModel` picks it, it isn't downloaded, a smaller one is, and it needs more memory (an upgrade) |

**Never recommended:**
- unverified or unknown models;
- "Library only" models;
- installed models;
- anything that doesn't fit memory, disk or acceleration;
- anything when the current model can't be compared.

Excluded models are listed with the reason (Windows `GET /setup/recommendation` → `excluded`), for diagnostics only.

## 2. Results on this PC (Windows, verified)

**Hardware:**

| Item | Value |
|---|---|
| CPU | Intel Xeon E-2288G, 16 logical cores |
| RAM | 15.8 GB total, 2.7 GB available at the time of the check |
| GPU | NVIDIA RTX A2000 12 GB (CUDA 13.0) |
| Disk | 17.9 GB free in the Ollama folder |
| Ollama | 0.40.16, running |
| Installed models | llama3.2, qwen2.5 (7B), nomic-embed-text |

**Recommendation: none.** Excluded models and why:

| Model | Reason |
|---|---|
| qwen2.5:14b | Would leave too little memory for comfortable use (a 12 GB card) |
| llama3.2:3b, qwen2.5:7b | Installed already |
| llama3.2:1b, qwen2.5:1.5b | No better than the current model |
| 11 others | Offered in the Model Library only |

So this PC correctly shows **no** Home recommendation.

**Simulated hardware (tests):**

| Machine | Result |
|---|---|
| 24 GB GPU, 100 GB free | qwen2.5:14b recommended, with its registry size, licence and "Local · GPU (NVIDIA CUDA)" |
| Same GPU, 5 GB free | Nothing, reason "free disk" |
| 12 GB GPU | Nothing |
| Ollama not running | Nothing |
| Current default not in the catalog | Nothing |

**Android (JVM tests, no phone available):**

| Phone | Result |
|---|---|
| 12 GB phone with 9 GB free and the small model active | The larger catalog model is recommended |
| Model already installed, best model already active, 4 GB phone, no storage, overheating, or unknown active model | Nothing |

**Web:** follows `chooseModel`. Browsers report rounded or capped memory, so a recommendation appears only for the clear Llama 1B → Qwen 1.5B upgrade.

## 3. The Home notification

**When it shows.** "A better AI model is available for your device", followed by:
- a "Compatible" badge;
- the model, its download size, the benefit (the catalog's own description) and how it runs (local, GPU or CPU, or in the browser);
- the current model and the licence.

**Actions:**

| Action | What happens |
|---|---|
| View details | Opens the Model Library (Windows), Settings (Web) or AI models (Android) |
| Install model | Asks for confirmation with the size, then uses the existing download path. It never changes the current or default model |
| Remind me later | Hidden for 7 days |
| Dismiss | Never shown for that model again |

**Repetition:**
- On Windows/Web, once it has been seen it stays quiet for a day, though it stays visible during the same session. The hardware check runs at most every 10 minutes.
- It never interrupts chat; it's a Home section only.
- Choices are stored per device: `abhify.modelrec.v1` (Windows/Web), and preferences `model_rec_*` (Android).

**Preserved:** current models, weights, default model, provider permissions. Nothing is downloaded automatically.

## 4. Tests

| Platform | Tests |
|---|---|
| Windows | `test_model_recommendation_only_for_verified_comfortable_upgrades`, `test_recommendation_route_is_local_only_and_read_only` |
| Web | `os_local_harness.js`: 5 visibility checks (dismiss, remind later, quiet for a day, same session) |
| Android | `ModelSwitch80Test.upgradeRecommendationIsDeviceSpecificAndConservative` (7 cases) |

The real-PC result is in section 2. Physical phone results are **not available**: no device.
