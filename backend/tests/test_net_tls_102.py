"""10.2 (speed): every HTTP client shares one TLS context (net_tls.context()) instead of building its own.

Building a context loads the whole certificate bundle (about 150 ms of CPU each, holding the interpreter lock); start-up
built dozens and stalled simple page requests for about 1.3 s. The shared context must verify exactly as before."""
import re
import ssl
from pathlib import Path

import httpx

import net_tls

BACKEND = Path(__file__).resolve().parents[1]


def test_the_shared_context_verifies_certificates_and_host_names():
    ctx = net_tls.context()
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname is True     # no weaker than httpx's default
    assert ctx.cert_store_stats()["x509_ca"] > 0                                    # the CA bundle is loaded


def test_it_is_built_once():
    assert net_tls.context() is net_tls.context()


def test_a_client_accepts_it():
    with httpx.Client(verify=net_tls.context(), timeout=1) as c:
        assert c is not None


def _client_calls(src: str):
    for m in re.finditer(r"httpx\.(?:Async)?Client\(", src):
        depth, j = 1, m.end()
        while depth:
            depth += src[j] == "("
            depth -= src[j] == ")"
            j += 1
        yield src[m.end():j - 1]


def test_every_backend_http_client_shares_the_context():
    """A client given its own transport builds no context; every other one passes verify=net_tls.context()."""
    missing = []
    for f in sorted(BACKEND.glob("*.py")):
        if f.name == "net_tls.py":
            continue
        for args in _client_calls(f.read_text(encoding="utf-8-sig")):
            if "transport=" not in args and "verify=net_tls.context()" not in args:
                missing.append(f"{f.name}: httpx client({args[:60]}...)")
    assert not missing, missing


def test_the_ollama_chat_and_embedding_clients_share_it():
    """langchain-ollama builds httpx clients inside: a new chat model per answer used to cost about 0.3 s of CPU."""
    assert '"verify": net_tls.context()' in (BACKEND / "agent.py").read_text(encoding="utf-8")
    assert '"verify": net_tls.context()' in (BACKEND / "knowledge.py").read_text(encoding="utf-8")
    import agent
    llm = agent.get_llm()
    assert llm.client_kwargs.get("verify") is net_tls.context()
