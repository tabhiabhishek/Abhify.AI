"""10.1 (owner decision 2026-12-28): the copies the Windows app makes on its own are encrypted.

Safety copies are made before an update (the installer runs `launcher --backup pre-upgrade`), before a database
upgrade (`database.migrate`), before a full restore is applied (`local_file_service.apply_pending_restore`) and before a
category restore (`datasync_service`). They run unattended, so they can't ask for a passphrase. They are encrypted with a
random 256-bit key that Windows protects for the signed-in Windows user (DPAPI, as API keys and sync secrets already are;
no new dependency), stored in <data root>/secrets/safety-copies/<key id>.key, which backups never include.

  * The file is the usual encrypted backup (`backup_crypto`, `.abz`, AES-256-GCM in chunks), with "kdf": "windows-user"
    and the key id in its header instead of a passphrase. It is read back, decrypted in full and compared before it counts.
  * Only this Windows account on this PC can open it: no passphrase is needed to restore it here.
  * If anything fails (DPAPI, disk, verification), nothing unencrypted is kept and the caller stops: there is never a
    silent fallback to a plain copy.
  * A key file is never overwritten or deleted, so every safety copy made earlier stays readable.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import local_file_service as lfs

log = logging.getLogger("abhify.safety_copy")

_ENTROPY = b"abhify-safety-copies-v1"
KEY_ID = re.compile(r"[0-9a-f]{16}")


class SafetyCopyError(ValueError):
    """The safety copy couldn't be made or opened; never includes a key."""


# --------------------------------------------------------------------------- Windows DPAPI (current user)
def _dpapi(data: bytes, protect: bool) -> bytes:
    if sys.platform != "win32":
        raise SafetyCopyError("Encrypted safety copies need Windows (the key is protected by your Windows account).")
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(b: bytes):
        buf = ctypes.create_string_buffer(b, len(b))
        return Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    src, _k1 = blob(data)
    ent, _k2 = blob(_ENTROPY)
    out = Blob()
    ok = (crypt32.CryptProtectData(ctypes.byref(src), "Abhify.AI safety copies", ctypes.byref(ent), None, None, 0x01, ctypes.byref(out))
          if protect else crypt32.CryptUnprotectData(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0x01, ctypes.byref(out)))
    if not ok:
        raise SafetyCopyError("Windows couldn't " + ("protect" if protect else "unlock") + " the safety-copy key for this account.")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _protect(b: bytes) -> bytes:
    return _dpapi(b, True)


def _unprotect(b: bytes) -> bytes:
    return _dpapi(b, False)


# --------------------------------------------------------------------------- keys
def key_dir() -> Path:
    return lfs.root() / "secrets" / "safety-copies"


def _pointer() -> Path:
    return key_dir() / "current.txt"


def _read_key(kid: str) -> bytes:
    if not KEY_ID.fullmatch(kid or ""):
        raise SafetyCopyError("The safety copy's key id is not valid.")
    try:
        blob = (key_dir() / f"{kid}.key").read_bytes()
    except OSError:
        raise SafetyCopyError("This safety copy's key isn't on this PC. Safety copies open only on the PC and Windows "
                              "account that made them.")
    key = _unprotect(blob)
    if len(key) != 32:
        raise SafetyCopyError("The safety-copy key is damaged.")
    return key


def _new_key() -> tuple[str, bytes]:
    key_dir().mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    blob = _protect(key)
    if _unprotect(blob) != key:                                  # Windows must give the same key back before it is used
        raise SafetyCopyError("Windows didn't return the safety-copy key correctly.")
    while True:
        kid = secrets.token_hex(8)
        try:
            with open(key_dir() / f"{kid}.key", "xb") as f:      # never overwrites an existing key file
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            break
        except FileExistsError:
            continue
    fd, tmp = tempfile.mkstemp(dir=key_dir(), prefix=".pointer-")
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(kid)
    os.replace(tmp, _pointer())
    log.info("Made a new safety-copy key")
    return kid, key


def current_key() -> tuple[str, bytes]:
    """The key new safety copies use: the current one if Windows can unlock it here, otherwise a new one. Old key files
    are kept, so copies made with them still open."""
    try:
        kid = _pointer().read_text(encoding="ascii").strip()
        return kid, _read_key(kid)
    except (OSError, SafetyCopyError):
        return _new_key()


def key_for(kid: str) -> bytes:
    """The key of an existing safety copy (for restore); raises SafetyCopyError when it can't be unlocked here."""
    return _read_key(kid)


# --------------------------------------------------------------------------- making copies
def _schema_version(path: Path) -> int | None:
    if not path.exists():
        return None
    con = sqlite3.connect(path)
    try:
        return con.execute("PRAGMA user_version").fetchone()[0]
    finally:
        con.close()


def _seal(plain_zip: Path, stem: str, meta: dict[str, Any], dest_dir: Path | None) -> Path:
    import backup_crypto
    from version import __version__
    dest_dir = dest_dir or lfs.backups_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(plain_zip) as z:
        bad = z.testzip()
        if bad:
            raise SafetyCopyError(f"The safety copy couldn't be made: {bad} didn't copy correctly.")
    out = backup_crypto.unique_path(dest_dir, stem, backup_crypto.EXT)
    backup_crypto.seal(plain_zip, out, {"app_version": __version__, **meta}, windows_key=current_key())
    return out


def create_full(label: str, schema_version: int | None = None, dest_dir: Path | None = None) -> Path:
    """An encrypted copy of everything a full backup holds (before an update or a full restore). Returns its path."""
    if schema_version is None:
        schema_version = _schema_version(lfs.db_path())
    with tempfile.TemporaryDirectory(dir=lfs.cache_dir()) as tmp:
        plain = lfs.create_backup(label, dest_dir=Path(tmp), schema_version=schema_version)
        manifest = json.loads(zipfile.ZipFile(plain).read("backup-manifest.json"))
        out = _seal(plain, f"abhify-backup-{label}-{datetime.now():%Y%m%d-%H%M%S}",
                    {"schema_version": schema_version, "created": manifest.get("created"), "label": label}, dest_dir)
    log.info("Encrypted safety copy written: %s", out.name)
    return out


def create_database(stem_label: str, source: sqlite3.Connection | None = None, schema_version: int | None = None,
                    dest_dir: Path | None = None) -> Path:
    """An encrypted copy of the database only (before a database upgrade or a category restore). It restores the
    database alone: documents and other files are left as they are ("scope": "database" in its manifest)."""
    from version import APP_ID, __version__
    created = datetime.now().isoformat()
    with tempfile.TemporaryDirectory(dir=lfs.cache_dir()) as tmp:
        root = Path(tmp) / "content"
        (root / "data").mkdir(parents=True)
        dst = sqlite3.connect(root / "data" / "abhify.db")
        try:
            if source is not None:
                source.backup(dst)
            else:
                src = sqlite3.connect(lfs.db_path())
                try:
                    src.backup(dst)
                finally:
                    src.close()
            if schema_version is None:
                schema_version = dst.execute("PRAGMA user_version").fetchone()[0]
        finally:
            dst.close()
        manifest = {"app": APP_ID, "app_version": __version__, "schema_version": schema_version, "created": created,
                    "label": stem_label, "scope": "database"}
        (root / "backup-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        plain = Path(tmp) / "copy.zip"
        with zipfile.ZipFile(plain, "w", zipfile.ZIP_DEFLATED) as z:
            for f in root.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(root).as_posix())
        out = _seal(plain, f"abhify-{stem_label}-{datetime.now():%Y%m%d-%H%M%S}",
                    {"schema_version": schema_version, "created": created, "label": stem_label, "scope": "database"}, dest_dir)
    log.info("Encrypted safety copy of the database written: %s", out.name)
    return out


def open_to_zip(path: Path, out_zip: Path) -> dict[str, Any]:
    """Decrypt a safety copy made on this PC into a plain zip (restore only). Raises backup_crypto.BackupError."""
    import backup_crypto
    return backup_crypto.decrypt_to(path, "", out_zip)
