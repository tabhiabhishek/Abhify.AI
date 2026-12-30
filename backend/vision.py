"""vision.py: 7.9 Multimodal on this computer: ask about an image with a LOCAL vision model (Ollama).

- Optional: nothing is installed by default. The Model Library / "Ask about an image" panel offers the models below with
  their real download size and licence; a model is downloaded only when you press Download (the existing
  /setup/models/pull flow with confirm=true and the disk-space check).
- The image goes only to Ollama on this computer (127.0.0.1). It is not stored, indexed or sent anywhere; online
  providers are never used for images.
- Checks: JPEG, PNG or WebP (by content, not by name), at most 8 MB, a question of at most 1000 characters.
Sizes and digests were read from the Ollama registry's own manifests (registry.ollama.ai/v2/library/<name>/manifests/<tag>)
on 2026-11-27. memory_required_gb is an estimate (model files + 1.5 GB working memory), not a benchmark.
"""
from __future__ import annotations

import base64
import re
from typing import Any

import httpx

from config import get_settings
import net_tls  # 10.2: one shared TLS context (see net_tls.py)

MAX_BYTES = 8 * 1024 * 1024
MAX_QUESTION = 1000
TIMEOUT_S = 300
GB = 1024 ** 3
MODELS: list[dict[str, Any]] = [
    {"name": "moondream:1.8b", "download_bytes": 1738451197, "manifest_digest": "sha256:55fc3abd386771e5b5d1bbcc732f3c3f4df6e9f9f08f1131f9cc27ba2d1eec5b",
     "license": "Apache-2.0", "use": "Smallest and fastest: short descriptions of photos; weak at reading text", "memory_required_gb": 3.2},
    {"name": "granite3.2-vision:2b", "download_bytes": 2437852465, "manifest_digest": "sha256:3be41a661804ad72cd08269816c5a145f1df6479ad07e2b3a7e29dba575d2669",
     "license": "Apache-2.0", "use": "Documents, charts and tables in images", "memory_required_gb": 3.9},
    {"name": "qwen2.5vl:3b", "download_bytes": 3200627168, "manifest_digest": "sha256:fb90415cde1ef08aa669ae74b082d49b158729b6db1ab183c941417d507e71a1",
     "license": "Apache-2.0", "use": "Best all-round: describes photos and reads text in screenshots", "memory_required_gb": 4.7},
    {"name": "gemma3:4b", "download_bytes": 3350272403, "manifest_digest": "sha256:68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7",
     "license": "Gemma Terms of Use", "use": "General images and questions about them; also a capable chat model", "memory_required_gb": 4.9},
]
NAMES = [m["name"] for m in MODELS]


class VisionError(ValueError):
    pass


def image_kind(data: bytes) -> str | None:
    """The image type from its first bytes (never from the file name)."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def decode(image_b64: str) -> bytes:
    s = (image_b64 or "").strip()
    if s.startswith("data:"):
        s = s.split(",", 1)[-1]
    if len(s) > (MAX_BYTES * 4) // 3 + 16:
        raise VisionError("The image is larger than 8 MB.")
    try:
        data = base64.b64decode(s, validate=True)
    except (ValueError, TypeError):
        raise VisionError("The image couldn't be read.") from None
    if not data or len(data) > MAX_BYTES:
        raise VisionError("The image is empty or larger than 8 MB.")
    if not image_kind(data):
        raise VisionError("Use a JPEG, PNG or WebP image.")
    return data


def _installed_name(name: str, installed: list[str]) -> str | None:
    base = name.split(":")[0]
    for n in installed:
        if n == name or (name.endswith(":latest") and n == base):
            return n
    return None


def device() -> dict[str, Any]:
    """9.9: this computer for the shared model-fit rule: memory, the largest NVIDIA GPU's memory, free disk where Ollama
    keeps models (None when a value can't be read)."""
    import local_file_service as lfs
    import system_service as system
    ram = system._ram().get("total_gb")
    vram = max([g.get("vram_gb") or 0 for g in system.detect_gpus()] or [0])
    try:
        disk = round(lfs.free_bytes(system.ollama_models_dir()) / GB, 1)
    except OSError:
        disk = None
    return {"ram_gb": ram or 0, "vram_gb": vram, "disk_free_gb": disk}


# 9.9: the order a recommendation follows (best all-round first); the question decides among installed models (pick)
PREFERENCE = ["qwen2.5vl:3b", "granite3.2-vision:2b", "moondream:1.8b", "gemma3:4b"]
_TEXTUAL = re.compile(r"\b(read|text|written|says?|screenshot|screen|error|message|code|ocr|translate|letters?|words?)\b", re.I)
_TABULAR = re.compile(r"\b(chart|graph|plot|table|diagram|invoice|receipt|bill|form|document|spreadsheet|axis|bars?|columns?|rows?)\b", re.I)


def pick(installed: list[str], question: str, fits: dict[str, bool] | None = None) -> str | None:
    """9.9: which installed image model answers this question: charts, tables and documents go to granite3.2-vision,
    reading text and screenshots to qwen2.5vl, anything else to the best all-round one. Models that don't fit this
    computer are used only when nothing else is installed. Pure (tested)."""
    if not installed:
        return None
    fits = fits or {}
    q = str(question or "")
    want = (["granite3.2-vision:2b", "qwen2.5vl:3b"] if _TABULAR.search(q) else
            ["qwen2.5vl:3b", "granite3.2-vision:2b"] if _TEXTUAL.search(q) else [])
    order = want + [n for n in PREFERENCE if n not in want]
    ranked = [n for n in order if n in installed] + [n for n in installed if n not in order]
    return next((n for n in ranked if fits.get(n, True)), ranked[0])


async def status() -> dict[str, Any]:
    import media_core
    import system_service as system
    st = await system.ollama_status()
    names = [m["name"] for m in st.get("models", [])]
    dev = device()
    models = []
    for m in MODELS:
        inst = _installed_name(m["name"], names) is not None
        dl = round(m["download_bytes"] / GB, 2)
        fit = media_core.model_fit({"name": m["name"], "memory_gb": m["memory_required_gb"], "download_gb": dl, "installed": inst}, dev)
        models.append({**m, "download_gb": dl, "installed": inst, "fit": fit})
    by_name = {m["name"]: m for m in models}
    recommended = media_core.best_fit([{"name": n, "memory_gb": by_name[n]["memory_required_gb"], "download_gb": by_name[n]["download_gb"],
                                        "installed": by_name[n]["installed"]} for n in PREFERENCE], dev)
    return {"reachable": st["reachable"], "models": models, "installed": [m["name"] for m in models if m["installed"]],
            "recommended": recommended, "device": dev, "local_only": True, "max_mb": MAX_BYTES // (1024 * 1024)}


async def ask(image_b64: str, question: str, model: str | None = None) -> dict[str, Any]:
    q = " ".join(str(question or "").split())[:MAX_QUESTION] or "Describe this image."
    data = decode(image_b64)
    st = await status()
    if not st["reachable"]:
        raise RuntimeError("Ollama isn't running on this computer. Start it (AI models & setup), then try again.")
    if not st["installed"]:
        raise LookupError("No image model is installed yet. Choose one under Ask about an image and press Download.")
    fits = {m["name"]: m["fit"]["fits"] for m in st["models"]}
    name = model if model in st["installed"] else pick(st["installed"], q, fits)          # 9.9: chosen by the question
    import ollama_location                                    # 10.4.0-dev.2 (H2): images are only read on this computer
    ollama_location.refuse(name, "Your image")
    body = {"model": name, "stream": False, "options": {"temperature": 0.2, "num_predict": 600},
            "messages": [{"role": "user", "content": q, "images": [base64.b64encode(data).decode("ascii")]}]}
    url = get_settings().ollama_base_url
    try:
        async with httpx.AsyncClient(verify=net_tls.context(), timeout=TIMEOUT_S) as client:
            r = await client.post(f"{url}/api/chat", json=body)
    except httpx.HTTPError as e:
        raise RuntimeError(f"The image model didn't answer ({type(e).__name__}).") from e
    if r.status_code != 200:
        raise RuntimeError(f"The image model returned an error (HTTP {r.status_code}).")
    answer = str(((r.json() or {}).get("message") or {}).get("content") or "").strip()
    if not answer:
        raise RuntimeError("The image model returned an empty answer. Try again or ask differently.")
    return {"answer": answer, "model": name, "stored": False}
