"""7.3.2 unified consent completion (Windows): new cells and their upgrade rules (extend), sensitivity, provenance and recent
changes for the permission review, and the online-provider switch (fake provider: a refused switch means zero requests)."""
import asyncio
import json
from pathlib import Path

import httpx
import pytest

import providers as P

CASES = json.loads((Path(__file__).parent / "data" / "consent_cases.json").read_text(encoding="utf-8"))
CLOUD = "@groq:llama-3.3-70b-versatile"


def run(c):
    return asyncio.run(c)


@pytest.mark.parametrize("case", CASES["extend"], ids=lambda c: c["name"])
def test_extend_cases(case):
    import consent
    assert consent.extend(case["platform"], case["grants"], case["existing"], case["legacy"]) == case["expect"]


@pytest.mark.parametrize("case", CASES["sensitive_cases"], ids=lambda c: c["cell"])
def test_sensitive_cases(case):
    import consent
    assert consent.sensitive(case["cell"]) is case["expect"]


def test_a_7_3_0_store_is_extended_without_changing_choices(migrated):
    import consent
    import local_file_service as lfs
    old = {k: v for k, v in consent.migrate("windows", True).items() if k != "providers.access.online"}
    old["assistant.preferences.local"] = False                           # a choice the user made in 7.3.0-dev.1
    (lfs.config_dir() / "consent.json").write_text(json.dumps({"version": 1, "grants": old}), encoding="utf-8")
    assert consent.ensure_initialized() == "extended"
    g = consent.load()
    assert g["assistant.preferences.local"] is False and g["providers.access.online"] is True
    assert consent.ensure_initialized() == "kept"
    v = consent.view()
    assert next(c for c in v["cells"] if c["id"] == "providers.access.online")["set_by"] == "added in this version"


def test_new_install_needs_an_explicit_yes_for_online_providers(migrated):
    import consent
    import local_file_service as lfs
    (lfs.config_dir() / "consent.json").unlink()
    consent.ensure_initialized()
    assert "providers.access.online" in consent.view()["undecided"]
    assert consent.allows("providers.access.online") is False


def test_view_has_provenance_sensitivity_info_and_recent_changes(migrated):
    import consent
    consent.set_grant("assistant.records.local", False)
    v = consent.view()
    rec = next(c for c in v["cells"] if c["id"] == "assistant.records.local")
    assert rec["set_by"] == "you" and rec["changed_at"] and rec["sensitive"] is False
    mem = next(c for c in v["cells"] if c["id"] == "assistant.memories.local")
    assert mem["sensitive"] is True
    assert v["recent_changes"][0]["cell"] == "assistant.records.local" and v["recent_changes"][0]["action"] == "revoke"
    titles = [r["title"] for r in v["info"]]
    assert "Backups" in titles and "Speech recognition" in titles
    assert any(c["id"] == "search.semantic.local" for c in v["cells"])          # 7.3.4: search is a permission now
    assert not any(c["id"].startswith(("voice.", "backup.")) for c in v["cells"])          # Android-only cells aren't offered here


# --------------------------------------------------------------------------- provider switch (fake provider payload inspection)
@pytest.fixture
def cloud(migrated, monkeypatch):
    import agent
    import local_file_service as lfs
    lfs.reset_cache()
    rec = type("Rec", (), {"sent": [], "calls": 0})()

    def handler(req):
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "llama-3.3-70b-versatile"}]})
        rec.calls += 1
        rec.sent.append(json.loads(req.content))
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"Hi"},"finish_reason":"stop"}]}\ndata: [DONE]\n',
                              headers={"content-type": "text/event-stream"})
    monkeypatch.setattr(P, "_transport", httpx.MockTransport(handler))
    run(P.save_key("groq", "gsk_" + "c" * 40))
    monkeypatch.setattr(agent, "record_inference", lambda *a, **k: None)
    yield rec
    lfs.reset_cache()


def test_refused_provider_switch_sends_nothing(cloud):
    import agent
    import consent
    consent.set_grant("providers.access.online", False)
    with pytest.raises(ValueError, match="Privacy Center"):
        run(agent.run_agent("Explain recursion", None, model=CLOUD))

    async def drain():
        async for _ in agent.stream_agent("Explain recursion", None, model=CLOUD):
            pass
    with pytest.raises(ValueError, match="Privacy Center"):
        run(drain())
    assert cloud.calls == 0


def test_revoking_the_provider_switch_applies_to_the_next_request(cloud):
    import agent
    import consent
    run(agent.run_agent("Explain recursion", None, model=CLOUD))
    assert cloud.calls == 1
    consent.set_grant("providers.access.online", False)
    with pytest.raises(ValueError):
        run(agent.run_agent("Explain recursion again", None, model=CLOUD))
    assert cloud.calls == 1


def test_auto_router_stays_local_when_providers_are_off(cloud):
    import consent
    P.save_router(auto=True, coding=CLOUD)
    assert P.route("fix this python error: TypeError", {"focus": "coding"})[0] == CLOUD
    consent.set_grant("providers.access.online", False)
    assert P.route("fix this python error: TypeError", {"focus": "coding"}) == (None, None)


def test_web_privacy_center_has_review_and_provenance():
    app = (Path(__file__).resolve().parents[2] / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "function privacyReviewHtml(v)" in app and "Review your permissions" in app and "consentOrigin(c)" in app
    assert "Not a switch" in app and "Sensitive · " in app
