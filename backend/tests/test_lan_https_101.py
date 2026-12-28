"""10.1 (owner's choice: "HTTPS with this PC's own certificate", C1-C2): the local network is served only over HTTPS with a
certificate this PC makes; plain HTTP stays on 127.0.0.1; pairing uses one-time 15-minute codes, never a key in a link."""
import ipaddress
import socket
import ssl
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import companion
import database as db
import lan_tls
import local_file_service as lfs
import membership as ms
from tests.test_membership_api import join, on, pc, phone   # noqa: F401

ROOT = Path(__file__).resolve().parents[2]


def test_the_certificate_names_this_pc_and_its_key_stays_in_secrets(data_root):
    from cryptography import x509
    out = lan_tls.make(["192.168.1.20", "10.0.0.5"], "MYPC")
    cert = x509.load_pem_x509_certificate(Path(out["cert"]).read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert {str(i) for i in san.get_values_for_type(x509.IPAddress)} == {"127.0.0.1", "192.168.1.20", "10.0.0.5"}
    assert {"localhost", "MYPC", "mypc"} <= set(san.get_values_for_type(x509.DNSName))
    assert cert.public_key().curve.name == "secp256r1"
    assert timedelta(days=729) < cert.not_valid_after_utc - cert.not_valid_before_utc < timedelta(days=731)
    key = Path(out["key"])
    assert key.parent == lfs.root() / "secrets" / "companion-tls" and "data" not in key.relative_to(lfs.root()).parts
    fp = out["fingerprint"]
    assert len(fp.split()) == 16 and all(len(g) == 4 for g in fp.split()) and fp == lan_tls.info()["fingerprint"]
    assert not list(key.parent.glob("*.part"))


def test_the_certificate_is_reused_and_made_again_only_when_needed(data_root):
    a = lan_tls.ensure(["192.168.1.20"], "MYPC")
    assert a["made"] and not lan_tls.ensure(["192.168.1.20"], "MYPC")["made"]               # same addresses: kept
    b = lan_tls.ensure(["192.168.1.77"], "MYPC")                                             # the PC got a new address
    assert b["made"] and b["fingerprint"] != a["fingerprint"]
    late = datetime.now(timezone.utc) + timedelta(days=720)                                  # under 30 days left
    assert lan_tls.ensure(["192.168.1.77"], "MYPC", now=late)["made"]


def test_the_backup_never_contains_the_certificate_key(data_root):
    lan_tls.make(["192.168.1.20"], "MYPC")
    import zipfile
    names = zipfile.ZipFile(lfs.create_backup("t")).namelist()
    assert not [n for n in names if "companion-tls" in n or n.endswith("key.pem")]


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_the_network_server_speaks_tls_and_refuses_plain_http(data_root):
    """A real uvicorn server with the certificate, as the launcher starts it: TLS works, a plain-HTTP request gets no answer."""
    import uvicorn
    import main
    tls = lan_tls.make(["127.0.0.1"], "MYPC")
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, ssl_keyfile=tls["key"],
                                           ssl_certfile=tls["cert"], log_level="warning", access_log=False))
    t = threading.Thread(target=server.run, daemon=True); t.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        ctx = ssl.create_default_context(cafile=tls["cert"])           # the phone, after trusting this certificate
        with socket.create_connection(("127.0.0.1", port), timeout=10) as raw, ctx.wrap_socket(raw, server_hostname="localhost") as s:
            s.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
            body = b""
            while chunk := s.recv(65536):
                body += chunk
            assert body.startswith(b"HTTP/1.1 200") and b'"status"' in body
            seen = s.getpeercert(binary_form=True)
        import hashlib
        assert hashlib.sha256(seen).hexdigest().upper() == tls["fingerprint"].replace(" ", "")     # what the phone compares
        with socket.create_connection(("127.0.0.1", port), timeout=5) as plain:                       # plain HTTP: no page
            plain.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n")
            try:
                got = plain.recv(65536)
            except (ConnectionResetError, socket.timeout):
                got = b""
            assert b"200 OK" not in got and b'"status"' not in got
    finally:
        server.should_exit = True
        t.join(10)


def test_the_launcher_never_serves_plain_http_on_the_network():
    src = (ROOT / "desktop" / "launcher.pyw").read_text(encoding="utf-8")
    start = src.split("def start_lan_https(")[1].split("\ndef ")[0]
    assert 'host="0.0.0.0"' in start and "ssl_keyfile=tls[\"key\"]" in start and "ssl_certfile=tls[\"cert\"]" in start
    assert "return None" in start.split("lan_tls.ensure(")[1].split("pref =")[0]                 # no certificate: not served
    bind = src.split("def bind_host()")[1].split("\ndef ")[0]
    assert '"0.0.0.0"' not in bind


def test_local_network_addresses_are_https_with_the_fingerprint(on, monkeypatch):
    monkeypatch.setenv("ABHIFY_LAN_PORT", "8443")
    monkeypatch.setattr(companion, "lan_addresses", lambda: ["192.168.1.20"])
    lfs.update_settings(companion={"lan_access": True})
    lan_tls.make(["192.168.1.20"], "MYPC")
    a = on.get("/companion/admin").json()
    assert a["lan_urls"] == ["https://192.168.1.20:8443"] and a["listening_on_lan"]
    assert a["lan_certificate"]["fingerprint"] and "pair again once" in a["repair_note"]
    assert "key.pem" not in str(a) and "BEGIN" not in str(a)
    assert phone().get("/companion").json().get("lan_certificate") is None                      # remote callers: nothing


def test_https_to_this_computer_is_still_local(on):
    """https://127.0.0.1:8443 from the PC itself counts as this computer (the loopback rules are unchanged)."""
    import main
    from fastapi.testclient import TestClient
    c = TestClient(main.app, base_url="https://127.0.0.1:8443")
    assert c.get("/companion/admin").status_code == 200


# ------------------------------------------------------------------ C2: one-time pairing codes
def test_turning_on_gives_a_one_time_code_not_a_key(pc):
    r = pc.post("/companion/enable").json()
    assert "token" not in r and r["pair_code"] and r["pair_expires_at"]
    until = datetime.strptime(r["pair_expires_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    assert timedelta(minutes=14) < until - datetime.now(timezone.utc) <= timedelta(minutes=15)
    dev = join(r["pair_code"]).json()
    assert dev["role"] == "owner_device" and dev["token"]
    assert join(r["pair_code"], ip="192.168.1.43").status_code == 400                         # single use


def test_a_pairing_code_expires_after_15_minutes(on):
    code = on.post("/companion/pair").json()["pair_code"]
    with db.connect() as c:
        c.execute("UPDATE invitations SET expires_at = datetime('now', '-1 seconds') WHERE code_sha256 = ?", (ms._hash(code),))
    assert join(code).status_code == 400


def test_pair_a_device_is_this_computer_only_and_needs_companion_on(pc):
    assert pc.post("/companion/pair").status_code == 409
    pc.post("/companion/enable")
    assert phone().post("/companion/pair").status_code in (401, 403)
    assert pc.post("/companion/pair").status_code == 200


def test_old_pairing_links_still_work(on):
    """A key from an old #pair= link (or pasted in Settings) keeps working; nothing breaks for devices already paired."""
    tok = ms.issue_owner_device("Old link")["token"]
    assert phone().get("/memory", headers={"Authorization": f"Bearer {tok}"}).status_code == 200


def test_the_page_pairs_with_codes():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    on_flow = app.split("const r = await api('/companion/enable', { method: 'POST' });")[1].split("} catch")[0]
    assert "#pair=" not in on_flow and "r.token" not in on_flow and "pairCodeHtml(r)" in on_flow
    assert "/#invite=${r.pair_code}" in app
    assert "readPairingLink" in app                                                            # old links still read


def test_certificate_and_repair_guidance_never_says_just_accept():
    """10.1 owner decision: re-pairing over HTTPS with clear steps; the fingerprint is checked, never blindly accepted;
    the microphone and install limits are documented."""
    root = Path(__file__).resolve().parents[2]
    doc = (root / "docs" / "MOBILE_INSTALLATION.md").read_text(encoding="utf-8")
    assert "Never accept a certificate warning without checking it" in doc and "Only if they match exactly" in doc
    assert "or the browser doesn't let you see the fingerprint, don't continue" in doc
    assert "Re-pairing a phone that used the old `http://` address" in doc and "Tailscale-paired phones (Option 2) keep working" in doc
    assert "**Microphone:**" in doc and "**Install app (PWA):**" in doc
    app = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "Continue only if they match exactly; if they differ, or you can't see the fingerprint, don't continue." in app
