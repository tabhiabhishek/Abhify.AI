"""
lan_tls.py: the certificate for HTTPS on the local network (10.1, owner's choice: "HTTPS with this PC's own certificate").

When the owner allows local-network access, Abhify.AI serves the network ONLY over HTTPS, with a certificate this PC makes
for itself. Plain HTTP stays on 127.0.0.1 for the desktop window and the launcher; that traffic never leaves the computer.

  * ECDSA P-256 key, valid 2 years (made with `cryptography`, already part of the app).
  * Subject alternative names: this PC's LAN addresses, its name and localhost.
  * Stored in <root>/secrets/companion-tls/ (never in a backup). Made again when the addresses change, when it is within
    30 days of its end, or when the owner asks for a new one.
  * Its SHA-256 fingerprint, shown as "AB12 CD34 ..." on the PC, is what the phone user compares with the certificate
    details in the browser the first time ("not private" warning).

Browsers don't fully trust a certificate a PC makes for itself, so installing the page as an app and the microphone may
be refused on the phone; chat and everything else works. Tailscale Serve stays the no-warning option.
"""
from __future__ import annotations

import hashlib
import ipaddress
import logging
import os
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import local_file_service as lfs

log = logging.getLogger(__name__)

DEFAULT_PORT = 8443
VALID_DAYS = 730
RENEW_BEFORE_DAYS = 30


def tls_dir() -> Path:
    return lfs.root() / "secrets" / "companion-tls"


def paths() -> tuple[Path, Path]:
    d = tls_dir()
    return d / "cert.pem", d / "key.pem"


def fingerprint_of(pem: bytes) -> str:
    """SHA-256 of the certificate (DER), in groups of four: 'AB12 CD34 ...'."""
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    der = x509.load_pem_x509_certificate(pem).public_bytes(Encoding.DER)
    h = hashlib.sha256(der).hexdigest().upper()
    return " ".join(h[i:i + 4] for i in range(0, len(h), 4))


def _wanted(addresses: list[str], hostname: str) -> tuple[set[str], set[str]]:
    ips = {"127.0.0.1", *[a for a in addresses if a]}
    names = {"localhost", *[n for n in {hostname, hostname.lower()} if n]}
    return ips, names


def _current(cert_path: Path):
    from cryptography import x509
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        ips = {str(i) for i in san.get_values_for_type(x509.IPAddress)}
        names = set(san.get_values_for_type(x509.DNSName))
        return cert, ips, names
    except Exception:                                   # missing, unreadable or not ours: make a new one
        return None, set(), set()


def make(addresses: list[str], hostname: str | None = None, now: datetime | None = None) -> dict:
    """A new key and certificate for these addresses (replaces the old pair; the old fingerprint stops matching)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    hostname = hostname or socket.gethostname()
    now = now or datetime.now(timezone.utc)
    ips, names = _wanted(addresses, hostname)
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Abhify.AI on {hostname}"[:64]),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Abhify.AI (this computer)")])
    san = [x509.DNSName(n) for n in sorted(names)] + [x509.IPAddress(ipaddress.ip_address(i)) for i in sorted(ips)]
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=VALID_DAYS))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    cert_path, key_path = paths()
    cert_path.parent.mkdir(parents=True, exist_ok=True)
    key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    tmp_key, tmp_cert = key_path.with_suffix(".part"), cert_path.with_suffix(".part")
    tmp_key.write_bytes(key_pem)
    try:
        os.chmod(tmp_key, 0o600)
    except OSError:
        pass
    tmp_cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    os.replace(tmp_key, key_path)
    os.replace(tmp_cert, cert_path)
    fp = fingerprint_of(cert_path.read_bytes())
    log.info("Local-network certificate made (fingerprint %s)", fp)
    return {"cert": str(cert_path), "key": str(key_path), "fingerprint": fp, "made": True,
            "valid_until": cert.not_valid_after_utc.isoformat()}


def ensure(addresses: list[str], hostname: str | None = None, now: datetime | None = None) -> dict:
    """The certificate to use: the existing one when it still covers these addresses and has 30+ days left, else a new one."""
    hostname = hostname or socket.gethostname()
    now = now or datetime.now(timezone.utc)
    cert_path, key_path = paths()
    cert, ips, names = _current(cert_path) if cert_path.exists() and key_path.exists() else (None, set(), set())
    want_ips, want_names = _wanted(addresses, hostname)
    if cert is not None and want_ips <= ips and want_names <= names and cert.not_valid_after_utc - now > timedelta(days=RENEW_BEFORE_DAYS):
        return {"cert": str(cert_path), "key": str(key_path), "fingerprint": fingerprint_of(cert_path.read_bytes()), "made": False,
                "valid_until": cert.not_valid_after_utc.isoformat()}
    return make(addresses, hostname, now)


def info() -> dict | None:
    """For the owner's screen: the current fingerprint and end date, or None when there is no certificate yet."""
    cert_path, _ = paths()
    cert, _, _ = _current(cert_path) if cert_path.exists() else (None, None, None)
    if cert is None:
        return None
    return {"fingerprint": fingerprint_of(cert_path.read_bytes()), "valid_until": cert.not_valid_after_utc.isoformat()}
