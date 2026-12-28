"""
web_headers.py: security headers on everything the Windows app serves (10.1, D1; owner: Security and Recovery).

  * Content-Security-Policy: scripts only from this app (plus the exact inline start-up scripts of index.html, allowed by
    their SHA-256, computed when the app starts so an edit can never silently break or widen it); no plugins; no framing;
    forms and the base URL only to this app. Styles allow inline (the pages set styles from code). Pictures may come from
    https: (news pictures) and data:/blob:.
  * X-Content-Type-Options, Referrer-Policy (no referrer leaves the app), X-Frame-Options, Permissions-Policy (no camera
    or location; the microphone only for this app).

The standalone Web app gets the same policy as a <meta> tag in its own copy (STANDALONE_EXTRA adds what the in-browser AI
needs). A <meta> CSP can't set frame-ancestors; the Web release README says which headers to set on the host.
"""
from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

_INLINE = re.compile(r"<script>(.*?)</script>", re.S)


def inline_script_hashes(index_html: str) -> list[str]:
    """'sha256-…' for each inline <script> (no src) in the page, exactly as the browser hashes it."""
    return [f"'sha256-{base64.b64encode(hashlib.sha256(m.encode('utf-8')).digest()).decode()}'" for m in _INLINE.findall(index_html)]


def policy(hashes: list[str], extra: dict[str, list[str]] | None = None, meta: bool = False) -> str:
    d = {
        "default-src": ["'self'"],
        "script-src": ["'self'", *hashes],
        "style-src": ["'self'", "'unsafe-inline'"],
        "img-src": ["'self'", "data:", "blob:", "https:"],
        "connect-src": ["'self'"],
        "font-src": ["'self'", "data:"],
        "media-src": ["'self'", "blob:", "data:"],
        "worker-src": ["'self'", "blob:"],
        "manifest-src": ["'self'"],
        "object-src": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'"],
    }
    if not meta:
        d["frame-ancestors"] = ["'none'"]                    # not allowed in a <meta> CSP
    for k, v in (extra or {}).items():
        d[k] = [*d.get(k, []), *[x for x in v if x not in d.get(k, [])]]
    return "; ".join(f"{k} {' '.join(v)}" for k, v in d.items())


# The standalone Web app runs the AI in the browser: WebAssembly, and model files from these hosts (see ondevice.js).
STANDALONE_EXTRA = {
    "script-src": ["'wasm-unsafe-eval'"],
    "connect-src": ["https://huggingface.co", "https://*.huggingface.co", "https://*.hf.co", "https://raw.githubusercontent.com"],
}

STATIC_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
}


def headers_for(frontend_dir: Path) -> dict[str, str]:
    index = frontend_dir / "index.html"
    hashes = inline_script_hashes(index.read_text(encoding="utf-8")) if index.exists() else []
    return {"Content-Security-Policy": policy(hashes), **STATIC_HEADERS}


def meta_tag(index_html: str) -> str:
    """The <meta> CSP for the standalone Web copy (its own inline scripts hashed, plus the in-browser AI's needs)."""
    return f'<meta http-equiv="Content-Security-Policy" content="{policy(inline_script_hashes(index_html), STANDALONE_EXTRA, meta=True)}">'
