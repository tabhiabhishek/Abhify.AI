"""
model_discovery.py: 9.0 Model Hub, online discovery (owner's 9.2 list, built into 9.0). Read-only search of Hugging Face's public
model list for GGUF models that Ollama can run (`ollama pull hf.co/<repo>:<quant>`), with each file's size, checksum and an
estimate of whether it fits this computer. Nothing is downloaded here: a model is pulled only through the normal Download
(confirmation, disk check, Ollama verifies the files' digests). Results are labelled "community: not verified by Abhify".
The search words pass the AI Privacy Firewall like any other outbound text (purpose "discovery", host huggingface.co).
"""
from __future__ import annotations

import re
from typing import Any

import httpx

API = "https://huggingface.co/api/models"
_transport: httpx.AsyncBaseTransport | None = None            # tests install an httpx.MockTransport
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
QUANT_RE = re.compile(r"(?i)[-_.](I?Q[0-9]_[A-Z0-9_]+|Q[0-9]_[0-9]|F16|BF16|F32|Q8_0)(?=\.gguf$)")
GB = 1e9


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=15, transport=_transport, follow_redirects=False, headers={"User-Agent": "Abhify.AI (model discovery)"})


def _guard(query: str) -> None:
    import privacy_firewall as pf
    pf.guard("discovery", API, [pf.ContextItem("user_message", query)])


def license_of(tags: list[str]) -> str | None:
    return next((t.split(":", 1)[1] for t in tags or [] if t.startswith("license:")), None)


async def search(query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Public GGUF repositories matching [query], most downloaded first (read-only)."""
    q = (query or "").strip()[:80]
    if len(q) < 2:
        raise ValueError("Type at least two characters to search.")
    _guard(q)
    async with _client() as c:
        r = await c.get(API, params={"search": q, "filter": "gguf", "sort": "downloads", "direction": "-1", "limit": min(max(limit, 1), 40), "full": "true"})
        r.raise_for_status()
        rows = r.json()
    out = []
    for m in rows:
        repo = m.get("id") or m.get("modelId") or ""
        if not REPO_RE.match(repo) or m.get("gated") or m.get("private"):
            continue
        out.append({"repo": repo, "author": repo.split("/")[0], "downloads": m.get("downloads"), "likes": m.get("likes"),
                    "license": license_of(m.get("tags") or []), "updated": m.get("lastModified"), "source": f"huggingface.co/{repo}",
                    "trust": "community: not verified by Abhify"})
    return out


def fit(size_gb: float, diag: dict[str, Any]) -> dict[str, Any]:
    """Will a GGUF of [size_gb] run here? The hardware advisor's rules with an estimated need (file + context + buffers).
    An estimate, never a benchmark. Pure (tested)."""
    need = round(size_gb * 1.15 + 0.7, 1)
    ram = (diag.get("ram") or {}).get("total_gb") or 0
    usable = max(0.0, ram - max(4.0, 0.30 * ram))
    vram = max((g.get("vram_gb") or 0 for g in diag.get("gpus") or [] if g.get("driver")), default=0.0)
    if vram and need <= vram * 0.85:
        mode = "GPU"
    elif need <= usable:
        mode = "CPU"
    else:
        mode = None
    return {"need_gb_estimate": need, "fits": mode is not None, "mode": mode,
            "why": f"needs about {need} GB (estimate); {'fits the GPU' if mode == 'GPU' else 'fits in memory' if mode == 'CPU' else 'more than this computer can spare'}"}


async def files(repo: str, diag: dict[str, Any]) -> list[dict[str, Any]]:
    """The GGUF files of [repo] with size, SHA-256 (from Hugging Face's LFS metadata) and the fit estimate."""
    if not REPO_RE.match(repo or ""):
        raise ValueError("Unknown repository.")
    _guard(repo)
    async with _client() as c:
        r = await c.get(f"{API}/{repo}/tree/main")
        r.raise_for_status()
        tree = r.json()
    out = []
    for f in tree:
        path = f.get("path", "")
        if not path.endswith(".gguf") or "mmproj" in path.lower() or "/" in path:
            continue
        m = QUANT_RE.search(path)
        quant = m.group(1).upper() if m else None
        size = (f.get("lfs") or {}).get("size") or f.get("size") or 0
        out.append({"file": path, "quant": quant, "size_gb": round(size / GB, 2), "sha256": (f.get("lfs") or {}).get("oid"),
                    "ollama_name": f"hf.co/{repo}:{quant}" if quant else None, **fit(size / GB, diag)})
    return sorted(out, key=lambda x: x["size_gb"])
