"""10.1 (owner-approved, security and recovery): the encrypted full backup of the Windows app (`.abz`).

It holds exactly what the plain backup zip holds (local_file_service.BACKUP_INCLUDE: the database, documents, memories,
Study, projects, the search index ...), encrypted with the owner's passphrase:

  key      PBKDF2-HMAC-SHA256, 600,000 rounds (a file's round count must be between 100,000 and 5,000,000)
  cipher   AES-256-GCM in 4 MiB chunks, so a large backup never has to fit in memory
  nonce    a random 8-byte prefix + the chunk number (4 bytes)
  bound    each chunk's associated data is SHA-256(header) + chunk number + "last chunk" flag, so chunks can't be
           reordered, dropped, cut off or swapped in from another file, and the header can't be changed

File layout: b"ABHIFY-ABZ1\\n", one line of JSON header (no personal content: format, version, app and schema version,
time, key settings), then the chunks as [4-byte length][ciphertext + 16-byte tag].

A backup is reported as saved only after the written file was read back, decrypted in full and its SHA-256 matched the
plain zip's (verify()). It is written as <name>.part and renamed only then; an existing file is never overwritten.
No passphrase, key or file content is ever logged.

Safety copies (10.1, owner decision): the copies the app makes on its own use the same format with "kdf": "windows-user"
and a "key_id" instead of a passphrase; the key is protected by the Windows account (see safety_copy.py).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import struct
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"ABHIFY-ABZ1\n"
FORMAT, VERSION = "abhify-full-backup", 1
ROUNDS, MIN_ROUNDS, MAX_ROUNDS = 600_000, 100_000, 5_000_000
CHUNK = 4 * 1024 * 1024
MIN_PASSPHRASE = 10                                  # as the encrypted .abx backup (vault_crypto.MIN_BACKUP_PASSPHRASE)
EXT = ".abz"
MAX_HEADER = 4096
KDF_WINDOWS = "windows-user"                         # safety copies: key protected by the Windows account


class BackupError(ValueError):
    """A backup problem the user can act on; `code` is one of passphrase, format, newer, damaged, verify."""

    def __init__(self, message: str, code: str = "format"):
        super().__init__(message)
        self.code = code


def check_passphrase(passphrase: str | None) -> str:
    p = passphrase or ""
    if len(p) < MIN_PASSPHRASE:
        raise BackupError(f"Choose a passphrase of at least {MIN_PASSPHRASE} characters. Nothing was saved.", "passphrase")
    return p


def _key(passphrase: str, salt: bytes, rounds: int) -> bytes:
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=rounds).derive(passphrase.encode("utf-8"))


def _aad(header_hash: bytes, index: int, last: bool) -> bytes:
    return header_hash + struct.pack(">Q", index) + (b"\x01" if last else b"\x00")


def unique_path(folder: Path, stem: str, ext: str) -> Path:
    """folder/stem+ext, or stem-2+ext, stem-3+ext ... : an existing file is never overwritten."""
    p, n = folder / f"{stem}{ext}", 2
    while p.exists() or p.with_name(p.name + ".part").exists():
        p, n = folder / f"{stem}-{n}{ext}", n + 1
    return p


def encrypt_stream(src: BinaryIO, dst: BinaryIO, passphrase: str, meta: dict[str, Any], rounds: int = ROUNDS,
                   windows_key: tuple[str, bytes] | None = None) -> str:
    """Encrypt src into dst; returns the SHA-256 (hex) of the plain bytes. With windows_key=(key id, key) the file is a
    safety copy: no passphrase, the key id in the header (safety_copy.py)."""
    salt, prefix = secrets.token_bytes(16), secrets.token_bytes(8)
    kept = {k: meta[k] for k in ("app_version", "schema_version", "created", "label", "scope") if k in meta}
    if windows_key:
        kid, raw = windows_key
        header = {"format": FORMAT, "v": VERSION, **kept, "kdf": KDF_WINDOWS, "key_id": kid,
                  "nonce_prefix": base64.b64encode(prefix).decode(), "chunk": CHUNK, "cipher": "AES-256-GCM"}
    else:
        kept.pop("scope", None)
        raw = None
        header = {"format": FORMAT, "v": VERSION, **kept,
                  "kdf": "PBKDF2-HMAC-SHA256", "rounds": rounds, "salt": base64.b64encode(salt).decode(),
                  "nonce_prefix": base64.b64encode(prefix).decode(), "chunk": CHUNK, "cipher": "AES-256-GCM"}
    hline = json.dumps(header, separators=(",", ":")).encode("utf-8") + b"\n"
    hhash = hashlib.sha256(hline).digest()
    aes = AESGCM(raw if raw is not None else _key(passphrase, salt, rounds))
    dst.write(MAGIC + hline)
    digest, index = hashlib.sha256(), 0
    block = src.read(CHUNK)
    while True:
        nxt = src.read(CHUNK) if block else b""
        last = not nxt
        digest.update(block)
        ct = aes.encrypt(prefix + struct.pack(">I", index), block, _aad(hhash, index, last))
        dst.write(struct.pack(">I", len(ct)) + ct)
        index += 1
        if last:
            break
        block = nxt
    return digest.hexdigest()


def read_header(path: Path) -> dict[str, Any]:
    """The header of a .abz file (no passphrase needed); raises BackupError when it isn't one."""
    with open(path, "rb") as f:
        return _header(f)[0]


def _header(f: BinaryIO) -> tuple[dict[str, Any], bytes]:
    if f.read(len(MAGIC)) != MAGIC:
        raise BackupError("This isn't an encrypted Abhify.AI backup (.abz).", "format")
    hline = f.readline(MAX_HEADER)
    try:
        h = json.loads(hline)
    except ValueError:
        raise BackupError("The backup's header is damaged.", "damaged")
    if h.get("format") != FORMAT:
        raise BackupError("This isn't an encrypted Abhify.AI backup (.abz).", "format")
    if not isinstance(h.get("v"), int) or h["v"] > VERSION:
        raise BackupError("This backup was made by a newer version of Abhify.AI. Update the app first.", "newer")
    if h.get("kdf") == KDF_WINDOWS:
        if not isinstance(h.get("key_id"), str) or not re.fullmatch(r"[0-9a-f]{16}", h["key_id"]):
            raise BackupError("The safety copy's header is damaged.", "damaged")
    else:
        rounds = h.get("rounds")
        if not isinstance(rounds, int) or not MIN_ROUNDS <= rounds <= MAX_ROUNDS:
            raise BackupError("The backup's key settings are outside the safe range, so it was not opened.", "damaged")
    if h.get("chunk") != CHUNK:
        raise BackupError("The backup's header is damaged.", "damaged")
    return h, hline


def decrypt_stream(src: BinaryIO, passphrase: str, dst: BinaryIO | None = None) -> tuple[dict[str, Any], str]:
    """Decrypt a whole .abz stream (into dst when given); returns (header, SHA-256 of the plain bytes).
    Raises BackupError(code="passphrase") for a wrong passphrase, "damaged" for a changed or cut-off file."""
    h, hline = _header(src)
    windows = h.get("kdf") == KDF_WINDOWS
    try:
        prefix = base64.b64decode(h["nonce_prefix"])
        salt = b"" if windows else base64.b64decode(h["salt"])
    except (KeyError, ValueError):
        raise BackupError("The backup's header is damaged.", "damaged")
    if len(prefix) != 8 or (not windows and len(salt) != 16):
        raise BackupError("The backup's header is damaged.", "damaged")
    if windows:
        import safety_copy
        try:
            aes = AESGCM(safety_copy.key_for(h["key_id"]))
        except safety_copy.SafetyCopyError as e:
            raise BackupError(str(e), "account")
    else:
        aes = AESGCM(_key(passphrase, salt, h["rounds"]))
    hhash = hashlib.sha256(hline).digest()
    digest, index = hashlib.sha256(), 0
    while True:
        raw = src.read(4)
        if len(raw) != 4:
            raise BackupError("The backup file is incomplete (it was cut off).", "damaged")
        (n,) = struct.unpack(">I", raw)
        if n < 16 or n > CHUNK + 16:
            raise BackupError("The backup file is damaged.", "damaged")
        ct = src.read(n)
        if len(ct) != n:
            raise BackupError("The backup file is incomplete (it was cut off).", "damaged")
        nonce = prefix + struct.pack(">I", index)
        plain, last = None, False
        for flag in (False, True):
            try:
                plain, last = aes.decrypt(nonce, ct, _aad(hhash, index, flag)), flag
                break
            except InvalidTag:
                continue
        if plain is None:
            if index == 0 and not windows:
                raise BackupError("The passphrase is wrong, or the file was changed.", "passphrase")
            raise BackupError("The backup file was changed or damaged.", "damaged")
        digest.update(plain)
        if dst is not None:
            dst.write(plain)
        index += 1
        if last:
            break
    if src.read(1):
        raise BackupError("The backup file has extra data after its end, so it was not used.", "damaged")
    return h, digest.hexdigest()


def verify(path: Path, passphrase: str, expected_sha256: str) -> dict[str, Any]:
    """Read the written file back and decrypt all of it; the plain bytes must hash to what was encrypted."""
    with open(path, "rb") as f:
        h, sha = decrypt_stream(f, passphrase)
    if sha != expected_sha256:
        raise BackupError("The backup didn't match after it was written, so it was not kept.", "verify")
    return h


def create(passphrase: str, label: str = "manual", schema_version: int | None = None, dest_dir: Path | None = None) -> dict[str, Any]:
    """The encrypted full backup: the plain zip is made in the cache, checked, encrypted to <name>.part, read back and
    verified, then renamed to <name>.abz. The plain zip is removed in every case."""
    import local_file_service as lfs
    from version import __version__
    passphrase = check_passphrase(passphrase)
    dest_dir = dest_dir or lfs.backups_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=lfs.cache_dir()) as tmp:
        plain = lfs.create_backup(label, dest_dir=Path(tmp), schema_version=schema_version)
        with zipfile.ZipFile(plain) as z:                      # the zip itself is sound before it is encrypted
            bad = z.testzip()
            if bad:
                raise BackupError(f"The backup couldn't be made: {bad} didn't copy correctly.", "verify")
        manifest = lfs.validate_backup(plain, schema_version if schema_version is not None else 10 ** 6)
        out = unique_path(dest_dir, f"abhify-backup-{label}-{datetime.now():%Y%m%d-%H%M%S}", EXT)
        sha = seal(plain, out, {"app_version": __version__, "schema_version": schema_version,
                                "created": manifest.get("created"), "label": label}, passphrase=passphrase)
    return {"file": out.name, "size": out.stat().st_size, "encrypted": True, "verified": True, "sha256_plain": sha}


def seal(plain: Path, out: Path, meta: dict[str, Any], passphrase: str = "", windows_key: tuple[str, bytes] | None = None) -> str:
    """Encrypt the plain zip to <out>.part, read it back and decrypt all of it, and only then rename it to <out>.
    On any failure the .part file is removed and nothing is left behind. Returns the SHA-256 of the plain bytes."""
    part = out.with_name(out.name + ".part")
    try:
        with open(plain, "rb") as src, open(part, "wb") as dst:
            sha = encrypt_stream(src, dst, passphrase, meta, windows_key=windows_key)
            dst.flush()
            os.fsync(dst.fileno())
        verify(part, passphrase, sha)
        os.replace(part, out)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return sha


def is_encrypted(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


# --------------------------------------------------------------------------- restore preview (nothing changes until applied)
PREVIEW_TTL = 15 * 60
PREVIEW_PREFIX = "restore-preview-"
_PREVIEWS: dict[str, dict[str, Any]] = {}


def peek_preview(token: str) -> Path:
    """10.4 (Recovery Kit): the previewed plain zip, read in place (the preview stays usable). BackupError when unknown."""
    import time
    _expire_previews(time.time())
    p = _PREVIEWS.get(token or "")
    if not p:
        raise BackupError("That preview has expired. Choose the backup again.", "expired")
    return Path(p["zip"])


def cancel_preview(token: str) -> bool:
    """10.4 (R6): the user cancelled: the decrypted copy is deleted now instead of after PREVIEW_TTL."""
    p = _PREVIEWS.pop(token or "", None)
    if p:
        Path(p["zip"]).unlink(missing_ok=True)
    return bool(p)


def cleanup_stale_previews() -> int:
    """10.4 (R6): at start, decrypted preview copies left by a stop mid-preview are deleted (no preview survives a
    restart: the tokens lived in memory). Only this app's own cache folder, only files with the preview prefix."""
    import local_file_service as lfs
    n = 0
    for f in lfs.cache_dir().glob(f"{PREVIEW_PREFIX}*.zip"):
        if str(f) not in {p["zip"] for p in _PREVIEWS.values()}:
            f.unlink(missing_ok=True)
            n += 1
    return n


def _summary(zip_path: Path) -> dict[str, Any]:
    """What a backup holds, read from the plain zip: counts only, never content."""
    import sqlite3
    out: dict[str, Any] = {"files": 0, "bytes": 0, "documents": 0, "conversations": None, "messages": None, "memories": None}
    with zipfile.ZipFile(zip_path) as z:
        for i in z.infolist():
            if i.is_dir():
                continue
            out["files"] += 1
            out["bytes"] += i.file_size
            if i.filename.startswith("data/documents/"):
                out["documents"] += 1
        if "data/abhify.db" in z.namelist():
            with tempfile.TemporaryDirectory() as tmp:
                dbp = Path(tmp) / "abhify.db"
                dbp.write_bytes(z.read("data/abhify.db"))
                con = sqlite3.connect(dbp)
                try:
                    for key, table in (("conversations", "conversations"), ("messages", "messages"), ("memories", "memories")):
                        try:
                            out[key] = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]   # fixed table names
                        except sqlite3.Error:
                            out[key] = None
                finally:
                    con.close()
    return out


def _expire_previews(now: float) -> None:
    for token, p in list(_PREVIEWS.items()):
        if p["expires"] < now:
            Path(p["zip"]).unlink(missing_ok=True)
            _PREVIEWS.pop(token, None)


def preview(upload: Path, passphrase: str | None, max_schema: int) -> dict[str, Any]:
    """Check a backup file (.abz with its passphrase, or a plain .zip from earlier versions) and say what it holds.
    Nothing is changed; the checked plain zip waits in the cache for PREVIEW_TTL seconds under a one-time token."""
    import time
    import local_file_service as lfs
    now = time.time()
    _expire_previews(now)
    for token in list(_PREVIEWS):                                   # one preview at a time: an older one is dropped
        Path(_PREVIEWS.pop(token)["zip"]).unlink(missing_ok=True)
    fd, name = tempfile.mkstemp(prefix=PREVIEW_PREFIX, suffix=".zip", dir=lfs.cache_dir())   # 10.4 (R6): found at start
    os.close(fd)
    work = Path(name)
    try:
        encrypted = is_encrypted(upload)
        header = None
        if encrypted:
            header = decrypt_to(upload, passphrase or "", work)
        else:
            if not zipfile.is_zipfile(upload):
                raise BackupError("This isn't an Abhify.AI backup (.abz or .zip).", "format")
            work.write_bytes(upload.read_bytes())
        with zipfile.ZipFile(work) as z:
            if z.testzip():
                raise BackupError("The backup file is damaged.", "damaged")
        try:
            manifest = lfs.validate_backup(work, max_schema)
        except ValueError as e:
            raise BackupError(str(e), "newer" if "newer" in str(e) else "format")
        token = secrets.token_urlsafe(18)
        info = {"encrypted": encrypted, "app_version": manifest.get("app_version"), "schema_version": manifest.get("schema_version"),
                "created": manifest.get("created"), "label": manifest.get("label"), "scope": manifest.get("scope") or "full",
                "protection": ("windows" if header and header.get("kdf") == KDF_WINDOWS else "passphrase" if encrypted else "none"),
                **_summary(work)}
        if header:
            info["header_app_version"] = header.get("app_version")
        _PREVIEWS[token] = {"zip": str(work), "expires": now + PREVIEW_TTL, "info": info}
        return {"token": token, "expires_in": PREVIEW_TTL, **info}
    except BaseException:
        work.unlink(missing_ok=True)
        raise


def take_preview(token: str) -> dict[str, Any]:
    """The previewed backup for restore (one use). Raises BackupError when the token is unknown or expired."""
    import time
    _expire_previews(time.time())
    p = _PREVIEWS.pop(token or "", None)
    if not p:
        raise BackupError("That preview has expired. Choose the backup file again.", "expired")
    return p


def decrypt_to(path: Path, passphrase: str, out_zip: Path) -> dict[str, Any]:
    """Decrypt a .abz into a plain zip (for restore); the zip is then checked like any backup."""
    try:
        with open(path, "rb") as src, open(out_zip, "wb") as dst:
            h, _sha = decrypt_stream(src, passphrase or "", dst)
    except BaseException:
        out_zip.unlink(missing_ok=True)
        raise
    return h
