"""9.0 Model Hub (Windows): recommendation categories for this computer, publisher traits labelled as such, estimates never
called benchmarks, and the Discover search/filters in the Model Library. Nothing downloads without confirmation."""
from pathlib import Path

import hardware_advisor as ha

ROOT = Path(__file__).parent.parent.parent
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def _row(name, mem, tier, comfortable=True, installed=False, dl=1.0):
    return {"name": name, "memory_required_gb": mem, "tier": tier, "comfortable": comfortable, "installed": installed, "download_gb": dl}


def test_categories_pick_only_models_that_fit_and_say_why():
    rows = [_row("qwen2.5:7b", 6.0, 3), _row("qwen2.5-coder:7b", 6.2, 3), _row("deepseek-r1:8b", 7.0, 3), _row("llama3.2:1b", 1.9, 1),
            _row("gemma2:9b", 9.5, 4, comfortable=False)]
    primary = {**rows[0], "why": "comfortable on this computer"}
    cats = {c["category"]: c for c in ha.hub_categories(primary, rows)}
    assert cats["best"]["name"] == "qwen2.5:7b" and cats["fastest"]["name"] == "llama3.2:1b"
    assert cats["coding"]["name"] == "qwen2.5-coder:7b" and cats["reasoning"]["name"] == "deepseek-r1:8b"
    assert cats["multilingual"]["name"] in ("qwen2.5:7b", "qwen2.5-coder:7b")              # gemma2:9b isn't comfortable here
    assert cats["low_memory"]["name"] == "llama3.2:1b" and "estimate" in cats["low_memory"]["why"]
    assert all("not measured" in c["basis"] for c in cats.values())                       # never presented as a benchmark
    assert "(publisher)" in cats["coding"]["why"]


def test_categories_with_nothing_compatible_are_empty():
    assert ha.hub_categories(None, []) == []


def test_real_catalog_has_checksums_licences_and_sources():
    cat = ha.catalog()
    for m in cat["models"]:
        assert m["manifest_digest"].startswith("sha256:") and m["license"] and m["source"].startswith("registry.ollama.ai/")
        assert m["memory_required_gb"] > 0 and m["download_bytes"] > 0


def test_discover_ui_search_filters_and_categories():
    assert 'id="hubSearch"' in HTML and 'data-hub-f="fits"' in HTML and 'data-hub-f="multilingual"' in HTML and 'id="hubCats"' in HTML
    assert "function hubMatch(r, fits)" in APP and "function renderHubCats()" in APP
    assert "memory needs are estimates, not measurements on this computer" in HTML
    assert "Nothing downloads without your confirmation." in HTML
