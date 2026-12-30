"""10.2 (speed): one TLS context for every HTTP client the app creates.

httpx builds a new SSL context for every client and loads the whole certificate bundle into it: about 150 ms of CPU on
this PC, holding Python's interpreter lock, so other requests stall meanwhile (measured 2026-12-29: ten clients
1,457 ms; ten clients sharing one context 2 ms). Start-up creates dozens (status checks, the news feeds, the Ollama
chat and embedding clients), which held simple page requests such as /preferences for about 1.3 s.

context() is exactly httpx's own default (certificate verification on, the same CA bundle, the SSL_CERT_FILE /
SSL_CERT_DIR environment honoured), built once and shared. An SSL context is safe to share between clients and
threads. Nothing about what is sent, where, or how it is verified changes.
"""
from __future__ import annotations

import threading
from typing import Any

import httpx

_lock = threading.Lock()
_ctx: Any = None


def context() -> Any:
    """The shared default context, for httpx's verify= argument (True on an httpx without create_ssl_context:
    the library's own default, as before)."""
    global _ctx
    if _ctx is None:
        with _lock:
            if _ctx is None:
                make = getattr(httpx, "create_ssl_context", None)
                _ctx = make() if make else True
    return _ctx
