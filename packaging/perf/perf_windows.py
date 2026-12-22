"""9.6 dev.5 Windows performance baseline. Measures one backend source tree with THROW-AWAY data (never the real data folder):

  * start      : import + app start-up (FastAPI lifespan) in seconds
  * prepare_ms : the local context step before the model runs (_prepare: history, memory, personal context, prompt), at 10/50/100
                 saved messages, median of 5
  * prompt_chars: size of the assembled prompt at 10/50/100 messages
  * first_token_s: time to the first token from Ollama for that prompt (optional, --ollama MODEL), median of 3, model warmed first
  * peak_mb    : peak Python memory (tracemalloc) during the context step at 100 messages, and the process RSS

Usage:  python perf_windows.py --src <backend folder> --label 9.3.0 [--ollama llama3.2] [--out build/perf]
Run it with the backend's own virtual environment. Compare two runs with compare.py.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--ollama", default="")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "build" / "perf"))
    a = ap.parse_args()
    data = Path(tempfile.mkdtemp(prefix="abhify-perf-")) / "AbhifyAI"
    os.environ["ABHIFY_DATA_DIR"] = str(data)                       # throw-away data, set before anything is imported
    src = str(Path(a.src).resolve())
    sys.path.insert(0, src)
    os.chdir(src)

    t0 = time.perf_counter()
    import main as app_main                                          # noqa: E402
    from fastapi.testclient import TestClient                        # noqa: E402
    with TestClient(app_main.app) as c:
        c.get("/health") if any(getattr(r, "path", "") == "/health" for r in app_main.app.routes) else None
        start = time.perf_counter() - t0
    import agent                                                     # noqa: E402
    import memory_service as mem                                     # noqa: E402

    agent.get_agent = lambda *x, **k: "agent"                        # the context step only: no model is called here
    agent.document_context = lambda q: ("", [])                      # no embedding model needed (same for every version)
    for i in range(20):
        mem.add_memory(f"Preparing for the Kotlin interview, topic {i}: coroutines, flows and testing", "goal")
    other = mem.ensure_conversation(None, "Kotlin interview prep")
    for i in range(40):
        mem.add_message(other, "user", f"How do I prepare for question {i} of the Kotlin interview?")
        mem.add_message(other, "assistant", f"Practise coroutines and collections, answer {i}. " * 5)

    def conv(n: int) -> str:
        cid = mem.ensure_conversation(None, f"bench {n}")
        for i in range(n // 2):
            mem.add_message(cid, "user", f"Question {i}: explain gradient descent and learning rates in detail please")
            mem.add_message(cid, "assistant", "Gradient descent updates the weights against the gradient. " * 12)
        return cid

    async def prepare(cid: str):
        return await agent._prepare("Tips for my Kotlin interview prepare plan?", cid, None, None)

    out = {"label": a.label, "src": src, "at": int(time.time()), "start_s": round(start, 3), "prepare_ms": {}, "prompt_chars": {},
           "first_token_s": {}, "python": sys.version.split()[0]}
    prompts = {}
    for n in (10, 50, 100):
        cid = conv(n)
        times = []
        for _ in range(5):
            t = time.perf_counter()
            _, _, inputs, *_ = asyncio.run(prepare(cid))
            times.append((time.perf_counter() - t) * 1000)
        out["prepare_ms"][str(n)] = round(statistics.median(times), 1)
        msgs = inputs["messages"]
        out["prompt_chars"][str(n)] = sum(len(m.content) for m in msgs)
        prompts[n] = [{"role": {"system": "system", "human": "user", "ai": "assistant"}.get(m.type, "user"), "content": m.content} for m in msgs]

    import tracemalloc
    tracemalloc.start()
    asyncio.run(prepare(conv(100)))
    out["peak_mb"] = round(tracemalloc.get_traced_memory()[1] / 1048576, 1)
    tracemalloc.stop()
    try:
        import psutil
        out["rss_mb"] = round(psutil.Process().memory_info().rss / 1048576, 1)
    except Exception:                                                # noqa: BLE001
        out["rss_mb"] = None

    if a.ollama:
        import httpx
        url = "http://127.0.0.1:11434/api/chat"

        runs = iter(range(10**6))

        def first_token(msgs) -> float:
            # a unique first line: Ollama would otherwise reuse the cached prompt and the number would not include reading it
            msgs = [{**msgs[0], "content": f"[run {next(runs)}]\n" + msgs[0]["content"]}] + msgs[1:]
            t = time.perf_counter()
            with httpx.stream("POST", url, json={"model": a.ollama, "messages": msgs, "stream": True,
                                                  "options": {"num_predict": 8, "temperature": 0}}, timeout=300) as r:
                for line in r.iter_lines():
                    if line and json.loads(line).get("message", {}).get("content"):
                        return time.perf_counter() - t
            return time.perf_counter() - t
        first_token([{"role": "user", "content": "hi"}])                # warm the model
        for n, msgs in prompts.items():
            out["first_token_s"][str(n)] = round(statistics.median(first_token(msgs) for _ in range(3)), 3)
        out["ollama_model"] = a.ollama

    Path(a.out).mkdir(parents=True, exist_ok=True)
    dest = Path(a.out) / f"windows-{a.label}.json"
    dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    print("saved", dest)


if __name__ == "__main__":
    main()
