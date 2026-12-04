"""8.8 Adaptive Personal AI: speed by model, context sized to the model, opt-in model choice per question."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import adaptive_core as ad

CASES = json.loads((Path(__file__).parent / "data" / "adaptive_cases.json").read_text(encoding="utf-8"))


def test_8_8_rules_match_the_reference_cases():
    for c in CASES["speed"]:
        assert ad.speed_update(c["entry"], c["tps"], c["first_s"]) == c["want"]
    for c in CASES["context"]:
        assert ad.context_for(c["model_ctx"], c["params_b"], c["free_gb"]) == c["want"]
    for c in CASES["pick"]:
        assert ad.adaptive_pick(c["text"], c["focus"], c["default"], c["models"], c["speed"]) == c["want"]


def _models(*names_sizes):
    async def fake():
        return {"ollama": True, "models": [{"name": n, "parameter_size": p, "default": i == 0} for i, (n, p) in enumerate(names_sizes)]}
    return fake


def test_8_8_speed_is_recorded_per_model_and_switches_are_off_by_default(migrated):
    from fastapi.testclient import TestClient
    import main
    import system_service
    c = TestClient(main.app)
    r = c.get("/models/speed").json()
    assert r == {"models": {}, "adaptive_model": False, "adaptive_context": False}
    meta = {"model": "qwen2.5:7b", "eval_count": 100, "eval_duration": 5_000_000_000, "load_duration": 200_000_000, "prompt_eval_duration": 300_000_000}
    system_service.record_inference(meta, "qwen2.5:7b")
    system_service.record_inference({**meta, "eval_duration": 2_500_000_000}, "qwen2.5:7b")
    m = c.get("/models/speed").json()["models"]["qwen2.5:7b"]
    assert m["answers"] == 2 and m["tps"] == 30.0 and m["first_s"] == 0.5
    assert c.put("/preferences", json={"adaptive_model": True}).json()["adaptive_model"] is True
    assert c.delete("/models/speed").json() == {"models": {}}


def test_8_8_pick_only_with_the_switch_and_measured_speeds(migrated, monkeypatch):
    import adaptive_service as svc
    import database as db
    import system_service
    monkeypatch.setattr(system_service, "chat_models", _models(("qwen2.5:7b", "7.6B"), ("qwen2.5:1.5b", "1.5B")))
    assert asyncio.run(svc.pick("hi", None)) is None                                   # off by default
    db.set_prefs(adaptive_model=True)
    assert asyncio.run(svc.pick("hi", None))["reason"].startswith("No speeds measured")  # default answers, says why
    for _ in range(2):
        svc.record("qwen2.5:1.5b", 60.0, 0.2)
        svc.record("qwen2.5:7b", 20.0, 0.6)
    r = asyncio.run(svc.pick("what time is it?", "auto"))
    assert r["model"] == "qwen2.5:1.5b" and r["kind"] == "quick"
    assert asyncio.run(svc.pick("Tell me about the history of the Roman empire and why it fell over the centuries please", None)) is None   # normal: default


def test_8_8_context_follows_the_switch_and_reaches_the_model_client(migrated, monkeypatch):
    import adaptive_service as svc
    import agent
    import database as db
    import system_service
    monkeypatch.setattr(system_service, "chat_models", _models(("qwen2.5:7b", "7.6B")))
    monkeypatch.setattr(svc, "_free_gb", lambda model: 12.0)
    async def limit(model):
        return 32768
    monkeypatch.setattr(svc, "_model_limit", limit)
    assert asyncio.run(svc.prepare_context("qwen2.5:7b")) is None and svc.ctx_hint("qwen2.5:7b") is None
    db.set_prefs(adaptive_context=True)
    assert asyncio.run(svc.prepare_context("qwen2.5:7b")) == 16384
    assert agent.get_llm(model="qwen2.5:7b").num_ctx == 16384
    db.set_prefs(adaptive_context=False)
    asyncio.run(svc.prepare_context("qwen2.5:7b"))
    assert agent.get_llm(model="qwen2.5:7b").num_ctx is None                            # back to Ollama's default
