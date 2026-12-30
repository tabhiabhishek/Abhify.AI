"""Shared fixtures: every test gets its own throw-away Abhify.AI data root."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

# 9.2 audit (bug fix): a run started without ABHIFY_DATA_DIR let tests that don't use `data_root` write into the REAL
# %LOCALAPPDATA%\AbhifyAI (model_speed.json, logs/privacy_activity.jsonl). Every test session now starts on its own
# throw-away root before any backend module is imported; `data_root` still gives each test a fresh one of its own.
os.environ["ABHIFY_DATA_DIR"] = str(Path(tempfile.mkdtemp(prefix="abhify-tests-")) / "AbhifyAI")

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


@pytest.fixture(autouse=True)
def _never_open_a_real_browser(monkeypatch):
    """Tests must never open the user's browser (7.2 OAuth sign-in calls webbrowser.open)."""
    import webbrowser
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: opened.append(url) or True)
    monkeypatch.setattr(webbrowser, "open_new", lambda url, *a, **k: opened.append(url) or True)
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda url, *a, **k: opened.append(url) or True)
    yield opened


@pytest.fixture(autouse=True)
def _fresh_model_list():
    """8.13: the remembered Ollama model list never leaks from one test into another."""
    import system_service
    system_service.invalidate_models()
    system_service._HW.update(data=None, task=None)        # 10.2: nor the 60 s hardware facts (faked GPUs, RAM, sizes)
    yield
    system_service.invalidate_models()
    system_service._HW.update(data=None, task=None)


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    """Point the app at an empty temp data root (never the real user data)."""
    import local_file_service as lfs
    root = tmp_path / "AbhifyAI"
    monkeypatch.setenv("ABHIFY_DATA_DIR", str(root))
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("EMBED_MODEL", raising=False)
    monkeypatch.setattr(lfs, "LEGACY_DATA_DIR", tmp_path / "no-legacy-data")   # never adopt real dev data
    lfs.reset_cache()
    lfs.ensure_layout()
    import json
    import consent                      # 7.3 M1: tests start as an upgraded 7.2.1 install (new-install tests remove this file)
    (lfs.config_dir() / "consent.json").write_text(json.dumps({"version": 1, "grants": consent.migrate("windows", True)}), encoding="utf-8")
    yield root
    lfs.reset_cache()


@pytest.fixture
def migrated(data_root):
    """Data root with the database migrated to the latest schema."""
    import database as db
    db.migrate()
    return data_root


# --------------------------------------------------------------------------- knowledge-base fixtures (no Ollama)
import hashlib
import math

from langchain_core.embeddings import Embeddings


class FakeEmbeddings(Embeddings):
    """Deterministic bag-of-words vectors. Different model names -> different dimensions,
    so mixing models is detectable exactly like with real embeddings."""
    fail_with: Exception | None = None          # set to simulate Ollama being down

    def __init__(self, model: str):
        self.model = model
        self.dim = 16 + (int(hashlib.md5(model.encode()).hexdigest(), 16) % 5) * 8

    def _vec(self, text: str) -> list[float]:
        if FakeEmbeddings.fail_with:
            raise FakeEmbeddings.fail_with
        v = [0.0] * self.dim
        for w in text.lower().split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


@pytest.fixture
def kb(migrated, tmp_path, monkeypatch):
    """Migrated data root + fake embeddings + an empty knowledge folder."""
    import knowledge
    FakeEmbeddings.fail_with = None
    monkeypatch.setattr(knowledge, "embeddings_factory", FakeEmbeddings)
    knowledge.reset_caches()
    folder = tmp_path / "Abhify_Knowledge"
    folder.mkdir()
    import local_file_service as lfs
    lfs.update_settings(knowledge={"folder": str(folder)})
    yield folder
    FakeEmbeddings.fail_with = None
    knowledge.reset_caches()


# --------------------------------------------------------------------------- real-time engine: never the real internet in tests
@pytest.fixture(autouse=True)
def _no_live_network(monkeypatch):
    """realtime.py must never reach DuckDuckGo, Google News, Open-Meteo, Frankfurter, Brave or Tavily from pytest: every
    test starts "offline" for the live engine, with blocked HTTP, search and news hooks (tests that need them mock them)."""
    import httpx
    import realtime

    def blocked(request):
        raise httpx.ConnectError("network blocked in tests", request=request)

    def no_ddgs(*a, **k):
        raise RuntimeError("network blocked in tests")

    async def no_news(*a, **k):
        raise RuntimeError("network blocked in tests")
    monkeypatch.setattr(realtime, "_transport", httpx.MockTransport(blocked))
    monkeypatch.setattr(realtime, "_online", lambda: False)
    monkeypatch.setattr(realtime, "_ddgs_text", no_ddgs)
    monkeypatch.setattr(realtime, "_news_search", no_news)
    monkeypatch.setattr(realtime, "_news_top", no_news)
    monkeypatch.setattr(realtime, "MIN_INTERVAL", 0.0)
    realtime.reset()
    yield
    realtime.reset()


def pytest_configure(config):
    config.addinivalue_line("markers", "tool_routing: test the 7.1.0-dev.2 tool routing (agent.needs_tools) for real")


@pytest.fixture(autouse=True)
def _previous_tool_routing(request, monkeypatch):
    """7.1.0-dev.2 offers the agent's tools only when a message asks for one (agent.needs_tools). Older agent tests stub the
    TOOL agent for general questions and test other things (prompts, history, modes), so they keep the previous rule (tools
    for everything except calculations and code). Tests of the routing itself use @pytest.mark.tool_routing."""
    if "tool_routing" in request.keywords:
        return
    import agent
    monkeypatch.setattr(agent, "needs_tools", lambda message, detection=None: not agent.self_solvable(message, detection))
