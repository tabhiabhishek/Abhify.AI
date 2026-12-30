"""10.4.0-dev.3: the Personal Recovery Kit (Windows).

A folder the user keeps on a drive they choose, which restores this app's data on any Windows PC (also after a Windows
reinstall) with only the user's Recovery Key (or own passphrase). Design: docs/ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md.

    AbhifyAI_Personal_Recovery_windows_<yyyy-mm-dd_hhmm>/
      AbhifyAI_Encrypted_Backup.abk     the existing encrypted full backup (.abz format, backup_crypto), unchanged (D1)
      AbhifyAI_Backup_Manifest.json     plain: what the kit is, file hashes; no personal content, no counts
      AbhifyAI_Recovery_Guide.txt       plain instructions; never a key, passphrase, token or personal content
      AbhifyAI_Integrity_Report.txt     written after the kit was read back from the destination and fully decrypted

Rules kept here:
- No second encryption system: the .abk is backup_crypto.seal() output, PBKDF2-HMAC-SHA256 600,000 rounds, AES-256-GCM.
- The Recovery Key is vault_crypto.new_recovery_key() with its default source (os.urandom, 160 random bits), always
  normalised to its canonical form before it is used (R2). A passphrase needs at least 12 characters (R8).
- The key or passphrase is never stored, logged, written into a file, put in an error, or sent anywhere: this module
  makes no network call. Only a Key ID (a hash of the 160-bit key, R3) is stored, and never for a passphrase.
- The plain manifest is also stored inside the encrypted backup ("recovery_kit" in backup-manifest.json, R1); after
  decryption the two are compared field by field, so an edited manifest is reported as changed.
- Created in <name>.part and renamed only after verification from the destination; an existing kit is never touched.
- A restore goes through the existing, tested path (stage_restore -> encrypted safety copy -> apply_pending_restore).
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import secrets
import shutil
import sqlite3
import string
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import backup_crypto
import local_file_service as lfs
import vault_crypto
from version import APP_NAME, __version__

log = logging.getLogger("abhify.recovery_kit")

KIT_FORMAT, KIT_VERSION = "abhify-recovery-kit", 1
PLATFORM, CONTAINER = "windows", "abz-v1"
ABK = "AbhifyAI_Encrypted_Backup.abk"
MANIFEST = "AbhifyAI_Backup_Manifest.json"
GUIDE = "AbhifyAI_Recovery_Guide.txt"
REPORT = "AbhifyAI_Integrity_Report.txt"
FOLDER_PREFIX = "AbhifyAI_Personal_Recovery_"
MIN_KIT_PASSPHRASE = 12                     # R8 (the ordinary backup minimum of 10 is unchanged)
KEY_ID_DOMAIN = "abhify-recovery-key-id|"
EXCLUDE = ("data/chroma",)                  # D5: rebuilt from the restored data

CATEGORIES_INCLUDED = [
    "Settings and preferences", "Conversations and messages", "Memories", "Documents and the Knowledge list",
    "Projects", "Study courses, reviews and practice", "Career practice and saved jobs", "Calendar, reminders and Focus",
    "Goals, habits and today's priorities", "Research notebooks", "AI tasks, routines, workflows and their history",
    "Saved transcripts", "Personal Vocabulary",
]
CATEGORIES_EXCLUDED = [
    {"name": "Online AI provider keys", "why": "never stored in a kit; enter them again after a restore"},
    {"name": "Phone pairings", "why": "removed from the kit; pair your phone again after a restore"},
    {"name": "Google Drive sign-in", "why": "a sign-in belongs to one PC; sign in again if you use it"},
    {"name": "AI models", "why": "large downloads; download them again"},
    {"name": "Search index", "why": "rebuilt from your restored data"},
    {"name": "Downloaded natural voices", "why": "download them again in Settings > Voice"},
    {"name": "Logs, caches and other backups", "why": "not your data; made again as you use the app"},
]
MANIFEST_FIELDS = ("kit_format", "kit_version", "backup_id", "created", "app", "app_version", "platform", "data_schema",
                   "container", "cipher", "kdf", "kdf_rounds", "secret", "key_id", "categories_included",
                   "categories_excluded")


class KitError(ValueError):
    """A problem the user can act on. `code`: destination, key-typo, key-short, key-wrong, key-other, key-change,
    missing, changed, platform, newer, format, expired, confirm, exists."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------- the secret
def key_id(canonical: str) -> str:
    """R3: the first 8 hex characters of SHA-256("abhify-recovery-key-id|" + canonical key), upper case. Safe to show
    and store only because the key has 160 random bits; never computed for a passphrase."""
    return hashlib.sha256((KEY_ID_DOMAIN + canonical).encode("ascii")).hexdigest()[:8].upper()


def new_key() -> dict[str, str]:
    """A new Recovery Key from the operating system's secure random source (vault_crypto's default, never a test
    source). Returned once to the screen that shows it; never stored or logged."""
    canonical = vault_crypto.new_recovery_key()
    return {"key": vault_crypto.display_recovery_key(canonical), "key_id": key_id(canonical)}


def secret_from(kind: str, value: str | None) -> tuple[str, str | None]:
    """(the text that goes into PBKDF2, Key ID or None). R2: a Recovery Key is always its canonical form."""
    if kind == "recovery-key":
        try:
            canonical = vault_crypto.normalize_recovery_key(value or "")
        except vault_crypto.RecoveryKeyTypo as e:
            raise KitError(str(e), "key-typo") from None
        return canonical, key_id(canonical)
    if kind == "passphrase":
        p = value or ""
        if len(p) < MIN_KIT_PASSPHRASE:
            raise KitError(f"Choose a passphrase of at least {MIN_KIT_PASSPHRASE} characters. A Recovery Key is the "
                           "stronger choice.", "key-short")
        return p, None
    raise KitError("Choose a Recovery Key or your own passphrase.", "format")


def _guess_secret(value: str | None) -> tuple[str, str | None]:
    """For a kit without its manifest: text that looks like a Recovery Key is used as one (typos reported); anything
    else is used as a passphrase."""
    s = "".join(ch for ch in (value or "").upper() if ch not in " -_\t")
    if len(s) == 36 and all(ch in vault_crypto.ALPHABET + "OIL" for ch in s):
        return secret_from("recovery-key", value)
    return (value or ""), None


def remembered() -> dict[str, Any]:
    s = lfs.load_settings().get("recovery_kit")
    return s if isinstance(s, dict) else {}


# --------------------------------------------------------------------------- destination (R7)
def _forbidden_roots() -> list[Path]:
    out = [lfs.root(), Path(__file__).resolve().parent.parent]          # the app's data and its own folder
    for var in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData"):
        v = os.environ.get(var)
        if v:
            out.append(Path(v))
    return [p.resolve() for p in out if str(p)]


def _inside(p: Path, root: Path) -> bool:
    try:
        p.relative_to(root)
        return True
    except ValueError:
        return False


def check_destination(path: str | None) -> Path:
    """A folder the user picked: it must exist, be absolute, and not be (inside) the app's data, the app's own folder,
    Windows, Program Files or ProgramData. The kit only ever creates a new folder inside it."""
    if not path or not str(path).strip():
        raise KitError("Choose a drive or folder for the kit.", "destination")
    p = Path(str(path).strip()).expanduser()
    if not p.is_absolute():
        raise KitError("Choose a full folder path (for example E:\\).", "destination")
    if not p.is_dir():
        raise KitError("That folder doesn't exist. Choose another drive or folder.", "destination")
    p = p.resolve()
    for root in _forbidden_roots():
        if _inside(p, root):
            raise KitError("That folder belongs to Abhify.AI or to Windows. Choose a USB drive, an external disk or "
                           "a folder of your own.", "destination")
    return p


DRIVE_TYPES = {2: "removable", 3: "fixed", 4: "network", 6: "ram"}


def list_drives() -> list[dict[str, Any]]:
    """The drives of this PC (removable first), from the Windows API (no extra library). [] when not on Windows."""
    if os.name != "nt":
        return []
    k32 = ctypes.windll.kernel32
    mask, out = k32.GetLogicalDrives(), []
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i):
            continue
        root = f"{letter}:\\"
        kind = DRIVE_TYPES.get(k32.GetDriveTypeW(ctypes.c_wchar_p(root)))
        if not kind:                                            # unknown, no root, CD/DVD
            continue
        label = ctypes.create_unicode_buffer(261)
        ok = k32.GetVolumeInformationW(ctypes.c_wchar_p(root), label, 261, None, None, None, None, 0)
        if not ok:                                              # e.g. an empty card reader
            continue
        try:
            free = shutil.disk_usage(root).free
        except OSError:
            free = None
        out.append({"path": root, "type": kind, "label": label.value, "free": free})
    order = {"removable": 0, "fixed": 1, "network": 2, "ram": 3}
    return sorted(out, key=lambda d: (order.get(d["type"], 9), d["path"]))


def browse(path: str | None) -> dict[str, Any]:
    """The folders inside `path` (no files are listed), or the drives when no path is given."""
    if not path:
        return {"path": None, "parent": None, "folders": [], "drives": list_drives()}
    p = Path(path).expanduser()
    if not p.is_absolute() or not p.is_dir():
        raise KitError("That folder doesn't exist.", "destination")
    p = p.resolve()
    try:
        names = sorted((c.name for c in p.iterdir() if c.is_dir() and not c.name.startswith(("$", "."))),
                       key=str.lower)[:500]
    except OSError:
        raise KitError("That folder can't be opened.", "destination") from None
    parent = str(p.parent) if p.parent != p else None
    allowed = True
    try:
        check_destination(str(p))
    except KitError:
        allowed = False
    return {"path": str(p), "parent": parent, "folders": names, "allowed": allowed}


# --------------------------------------------------------------------------- files
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _file_entry(path: Path) -> dict[str, Any]:
    return {"name": path.name, "bytes": path.stat().st_size, "sha256": _sha256(path)}


def _unique_folder(dest: Path, stamp: datetime) -> Path:
    base = f"{FOLDER_PREFIX}{PLATFORM}_{stamp:%Y-%m-%d_%H%M}"
    p, n = dest / base, 2
    while p.exists() or p.with_name(p.name + ".part").exists():          # never overwrite or reuse a kit
        p, n = dest / f"{base}_{n}", n + 1
    return p


def _inner(m: dict[str, Any]) -> dict[str, Any]:
    return {k: m.get(k) for k in MANIFEST_FIELDS if k in m}


def _db_check(zip_path: Path) -> str:
    """PRAGMA integrity_check on the database inside a plain backup zip ("ok", or "none" when there is none)."""
    with zipfile.ZipFile(zip_path) as z:
        if "data/abhify.db" not in z.namelist():
            return "none"
        with tempfile.TemporaryDirectory(dir=lfs.cache_dir()) as tmp:
            dbp = Path(tmp) / "check.db"
            dbp.write_bytes(z.read("data/abhify.db"))
            con = sqlite3.connect(dbp)
            try:
                return str(con.execute("PRAGMA integrity_check").fetchone()[0])
            finally:
                con.close()


def _open_and_compare(folder: Path, abk: Path, kdf_input: str, outer: dict[str, Any] | None,
                      expected_plain: str | None = None) -> dict[str, Any]:
    """Decrypt the whole .abk into the app's own cache (never next to the kit), check every chunk, the plain SHA-256,
    the zip, the inner/outer manifest and the database; the plain copy is removed in every case."""
    fd, name = tempfile.mkstemp(prefix="recovery-kit-check-", suffix=".zip", dir=lfs.cache_dir())
    os.close(fd)
    work = Path(name)
    try:
        try:
            with open(abk, "rb") as src, open(work, "wb") as dst:
                header, sha = backup_crypto.decrypt_stream(src, kdf_input, dst)
        except backup_crypto.BackupError as e:
            if e.code == "passphrase":
                raise KitError("The Recovery Key or passphrase is wrong, or the backup was changed.", "key-wrong") from None
            raise KitError(f"The backup file was changed or damaged ({e}).", "changed") from None
        if expected_plain and sha != expected_plain:
            raise KitError("The backup didn't match after it was written.", "changed")
        try:
            with zipfile.ZipFile(work) as z:
                if z.testzip():
                    raise KitError("The backup inside the kit is damaged.", "changed")
                inner_all = json.loads(z.read("backup-manifest.json"))
        except (zipfile.BadZipFile, KeyError, ValueError):
            raise KitError("The backup inside the kit is damaged.", "changed") from None
        inner = inner_all.get("recovery_kit") if isinstance(inner_all, dict) else None
        match = None
        if outer is not None and inner is not None:
            match = _inner(outer) == _inner(inner)
            if not match:
                raise KitError("The kit's manifest was changed: it doesn't match the copy sealed inside the backup. "
                               "Nothing was restored.", "changed")
        dbc = _db_check(work)
        if dbc not in ("ok", "none"):
            raise KitError("The database inside the kit failed its integrity check.", "changed")
        return {"header": header, "sha256_plain": sha, "inner": inner, "manifest_match": match, "db_check": dbc,
                "zip_manifest": inner_all}
    finally:
        work.unlink(missing_ok=True)


# --------------------------------------------------------------------------- create
def create(dest: str, kind: str, secret: str, schema_version: int, replace_key: bool = False) -> dict[str, Any]:
    """Make a new kit folder inside `dest`. With a Recovery Key that differs from the one this PC remembers (by Key
    ID), `replace_key` must say the user chose a new key (it is never replaced silently)."""
    folder_dest = check_destination(dest)
    kdf_input, kid = secret_from(kind, secret)
    known = remembered().get("key_id")
    if kid and known and kid != known and not replace_key:
        raise KitError(f"This Recovery Key (Key ID {kid}) isn't the one of your last kit (Key ID {known}). Choose "
                       "\"Create a new Recovery Key\" to use a new one; older kits still need their own key.", "key-change")
    now = datetime.now().astimezone()
    final = _unique_folder(folder_dest, now)
    part = final.with_name(final.name + ".part")
    inner = {"kit_format": KIT_FORMAT, "kit_version": KIT_VERSION, "backup_id": "rk-" + secrets.token_hex(8),
             "created": now.isoformat(timespec="seconds"), "app": APP_NAME, "app_version": __version__,
             "platform": PLATFORM, "data_schema": schema_version, "container": CONTAINER, "cipher": "AES-256-GCM",
             "kdf": "PBKDF2-HMAC-SHA256", "kdf_rounds": backup_crypto.ROUNDS,
             "secret": "recovery-key" if kid else "passphrase", **({"key_id": kid} if kid else {}),
             "categories_included": CATEGORIES_INCLUDED, "categories_excluded": CATEGORIES_EXCLUDED}
    try:
        part.mkdir()
    except OSError:
        raise KitError("The kit couldn't be written there (the drive may be read-only or full).", "destination") from None
    try:
        with tempfile.TemporaryDirectory(dir=lfs.cache_dir()) as tmp:
            plain = lfs.create_backup("recovery-kit", dest_dir=Path(tmp), schema_version=schema_version,
                                      exclude=EXCLUDE, strip_pairing=True, extra_manifest=inner)
            with zipfile.ZipFile(plain) as z:
                bad = z.testzip()
            if bad:
                raise KitError("The kit couldn't be made: a file didn't copy correctly.", "changed")
            lfs.validate_backup(plain, schema_version)
            db_before = _db_check(plain)
            if db_before not in ("ok", "none"):
                raise KitError("Your database failed its integrity check, so no kit was made.", "changed")
            sha_plain = backup_crypto.seal(plain, part / ABK, {"app_version": __version__, "schema_version": schema_version,
                                                                "created": inner["created"], "label": "recovery-kit"},
                                           passphrase=kdf_input)
        (part / GUIDE).write_text(guide_text(inner), encoding="utf-8", newline="\r\n")
        outer = {**inner, "files": [_file_entry(part / ABK), _file_entry(part / GUIDE)]}
        (part / MANIFEST).write_text(json.dumps(outer, indent=2), encoding="utf-8")
        # read back from the destination: hashes, every chunk, the plain SHA-256, the manifests, the database (§13 #7)
        hashes = _check_hashes(part, outer)
        if not hashes["ok"]:
            raise KitError("The kit didn't read back correctly from the drive.", "changed")
        checked = _open_and_compare(part, part / ABK, kdf_input, outer, expected_plain=sha_plain)
        (part / REPORT).write_text(report_text(outer, checked, db_before, "Created and verified"), encoding="utf-8",
                                   newline="\r\n")
        os.replace(part, final)
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)                      # never a complete-looking kit after a failure
        raise
    size = sum(f.stat().st_size for f in final.iterdir() if f.is_file())
    last = {"created": inner["created"], "folder": str(final), "bytes": size, "backup_id": inner["backup_id"],
            "secret": inner["secret"], "verified_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    rk = {**remembered(), "last": last}
    if kid:
        rk["key_id"] = kid                                           # an identifier only, never the key
    lfs.update_settings(recovery_kit=rk)
    log.info("Personal Recovery Kit written (%d bytes)", size)
    return {"folder": str(final), "name": final.name, "bytes": size, "backup_id": inner["backup_id"],
            "key_id": kid, "verified": True, "files": [ABK, MANIFEST, GUIDE, REPORT]}


# --------------------------------------------------------------------------- read, check
def _locate(path: str | None) -> tuple[Path, Path]:
    """(kit folder, .abk file) from a folder or a .abk/.abz path the user chose."""
    if not path or not str(path).strip():
        raise KitError("Choose the kit folder or its .abk file.", "missing")
    p = Path(str(path).strip()).expanduser()
    if p.is_dir():
        if p.name.endswith(".part"):
            raise KitError("This kit was never finished (its creation stopped). Use another kit.", "format")
        return p, p / ABK
    if p.is_file():
        return p.parent, p
    raise KitError("That folder or file doesn't exist.", "missing")


def _read_manifest(folder: Path) -> dict[str, Any] | None:
    mp = folder / MANIFEST
    if not mp.is_file():
        return None
    try:
        m = json.loads(mp.read_text(encoding="utf-8"))
    except (ValueError, OSError, UnicodeDecodeError):
        raise KitError("The kit's manifest is damaged.", "changed") from None
    if not isinstance(m, dict) or m.get("kit_format") != KIT_FORMAT:
        raise KitError("This isn't an Abhify.AI Personal Recovery Kit.", "format")
    return m


def _check_hashes(folder: Path, m: dict[str, Any] | None) -> dict[str, Any]:
    files, ok = [], True
    for f in (m or {}).get("files") or []:
        name = f.get("name") if isinstance(f, dict) else None
        if name not in (ABK, GUIDE):                                     # only the kit's own names, never a path
            ok = False
            files.append({"name": str(name), "status": "unexpected"})
            continue
        p = folder / name
        if not p.is_file():
            files.append({"name": name, "status": "missing"})
            ok = ok and name != ABK
            continue
        good = p.stat().st_size == f.get("bytes") and _sha256(p) == f.get("sha256")
        ok = ok and good
        files.append({"name": name, "status": "ok" if good else "changed"})
    return {"ok": ok, "files": files}


def _check_compat(m: dict[str, Any] | None, header: dict[str, Any], max_schema: int) -> None:
    if m is not None:
        if m.get("platform") != PLATFORM:
            where = {"android": "Android", "web": "the Web app"}.get(str(m.get("platform")), str(m.get("platform")))
            raise KitError(f"This kit was made for {where}. Restore it in Abhify.AI on {where}.", "platform")
        kv = m.get("kit_version")
        if not isinstance(kv, int) or kv > KIT_VERSION:
            raise KitError("This kit was made by a newer version of Abhify.AI. Update the app first.", "newer")
        ds = m.get("data_schema")
        if isinstance(ds, int) and ds > max_schema:
            raise KitError("This kit was made by a newer version of Abhify.AI. Update the app first.", "newer")
    hs = header.get("schema_version")
    if isinstance(hs, int) and hs > max_schema:
        raise KitError("This kit was made by a newer version of Abhify.AI. Update the app first.", "newer")


def _header(abk: Path) -> dict[str, Any]:
    if not abk.is_file():
        raise KitError(f"The encrypted backup ({ABK}) is missing from this folder.", "missing")
    try:
        return backup_crypto.read_header(abk)
    except backup_crypto.BackupError as e:
        if e.code == "newer":
            raise KitError(str(e), "newer") from None
        if e.code == "damaged" or abk.name == ABK:                       # the kit's own file: it was changed
            raise KitError("The encrypted backup in this kit was changed or damaged. Nothing was restored.",
                           "changed") from None
        raise KitError(str(e), "format") from None


def info(path: str) -> dict[str, Any]:
    """What a kit is, from its plain files only (no key needed, nothing decrypted)."""
    folder, abk = _locate(path)
    m = _read_manifest(folder)
    header = _header(abk)
    present = {n: (folder / n).is_file() for n in (ABK, MANIFEST, GUIDE, REPORT)}
    out = {"folder": str(folder), "present": present, "manifest": m is not None,
           "bytes": abk.stat().st_size, "header_app_version": header.get("app_version")}
    if m:
        out.update({k: m.get(k) for k in ("backup_id", "created", "app_version", "platform", "data_schema", "secret",
                                          "key_id", "categories_included", "categories_excluded", "cipher", "kdf",
                                          "kdf_rounds")})
    return out


def verify(path: str, kind: str | None = None, secret: str | None = None, max_schema: int = 10 ** 6) -> dict[str, Any]:
    """Without a key: the files are there and their SHA-256 match the manifest, and the header is valid. With the key:
    also the full decryption (every chunk), the inner/outer manifest match and the database check. A dated section is
    added to the integrity report when the folder is writable."""
    folder, abk = _locate(path)
    m = _read_manifest(folder)
    hashes = _check_hashes(folder, m)
    result: dict[str, Any] = {"folder": str(folder), "manifest": m is not None, "files": hashes["files"],
                              "hashes_ok": hashes["ok"], "decrypted": False}
    if hashes["ok"]:
        _check_compat(m, _header(abk), max_schema)
    else:
        result.update(ok=False, message="A file in the kit was changed, damaged or is missing. Don't rely on this kit.")
        _append_report(folder, result)
        return result
    if secret:
        kdf_input, kid = _unlock_secret(m, kind, secret)
        checked = _open_and_compare(folder, abk, kdf_input, m)
        result.update(decrypted=True, manifest_match=checked["manifest_match"], db_check=checked["db_check"])
    result["ok"] = True
    result["message"] = ("The kit is complete and opens with your key." if result["decrypted"]
                         else "The kit's files are complete and unchanged. Enter the key to check that it opens.")
    _append_report(folder, result)
    last = remembered().get("last") or {}
    if m and last.get("backup_id") == m.get("backup_id"):
        lfs.update_settings(recovery_kit={**remembered(), "last": {
            **last, "verified_at": datetime.now().astimezone().isoformat(timespec="seconds")}})
    return result


def _unlock_secret(m: dict[str, Any] | None, kind: str | None, secret: str) -> tuple[str, str | None]:
    if m is not None:
        kind = m.get("secret") if m.get("secret") in ("recovery-key", "passphrase") else kind
    if kind == "recovery-key":
        kdf_input, kid = secret_from("recovery-key", secret)
    elif kind == "passphrase":
        kdf_input, kid = (secret or ""), None                         # a kit opens with what it was made with
    else:
        kdf_input, kid = _guess_secret(secret)
    want = (m or {}).get("key_id")
    if kid and want and kid != want:
        raise KitError(f"This Recovery Key (Key ID {kid}) belongs to a different kit. This kit needs the key with "
                       f"Key ID {want}.", "key-other")
    return kdf_input, kid


def _append_report(folder: Path, result: dict[str, Any]) -> None:
    lines = ["", f"--- Checked {datetime.now().astimezone():%Y-%m-%d %H:%M %z} by Abhify.AI {__version__} ---"]
    for f in result.get("files", []):
        lines.append(f"  {f['name']}: {f['status']}")
    lines.append(f"  Decrypted with the key: {'yes, every part opened' if result.get('decrypted') else 'not checked'}")
    if result.get("decrypted"):
        lines.append(f"  Manifest matches the sealed copy: {'yes' if result.get('manifest_match') else 'not available'}")
        lines.append(f"  Database integrity check: {result.get('db_check')}")
    lines.append(f"  Result: {'OK' if result.get('ok') else 'PROBLEM: ' + str(result.get('message'))}")
    try:
        with open(folder / REPORT, "a", encoding="utf-8", newline="\r\n") as f:
            f.write("\n".join(lines) + "\n")
        result["report_updated"] = True
    except OSError:
        result["report_updated"] = False                               # a read-only drive: shown on screen only


# --------------------------------------------------------------------------- restore
def preview(path: str, kind: str | None, secret: str, max_schema: int) -> dict[str, Any]:
    """Validate without the key, unlock, compare the manifests, and say what the kit holds. Nothing changes: the
    decrypted copy waits in the app's own cache under a one-time token (backup_crypto.preview)."""
    folder, abk = _locate(path)
    m = _read_manifest(folder)
    if m is not None and m.get("platform") == PLATFORM and not abk.is_file():
        raise KitError(f"The encrypted backup ({ABK}) is missing from this folder.", "missing")
    hashes = _check_hashes(folder, m)
    header = _header(abk)
    _check_compat(m, header, max_schema)
    if not hashes["ok"]:
        bad = ", ".join(f["name"] for f in hashes["files"] if f["status"] != "ok")
        raise KitError(f"A file in the kit was changed or damaged ({bad}). Nothing was restored.", "changed")
    kdf_input, _kid = _unlock_secret(m, kind, secret)
    try:
        pv = backup_crypto.preview(abk, kdf_input, max_schema)
    except backup_crypto.BackupError as e:
        if e.code == "passphrase":
            raise KitError("The Recovery Key or passphrase is wrong, or the backup was changed.", "key-wrong") from None
        code = {"newer": "newer", "damaged": "changed"}.get(e.code, "format")
        raise KitError(str(e), code) from None
    token = pv["token"]
    try:
        zp = backup_crypto.peek_preview(token)
        with zipfile.ZipFile(zp) as z:
            inner_all = json.loads(z.read("backup-manifest.json"))
        inner = inner_all.get("recovery_kit")
        if inner is not None and inner.get("platform") != PLATFORM:
            raise KitError("This kit was made for another platform.", "platform")
        if m is not None and inner is not None and _inner(m) != _inner(inner):
            raise KitError("The kit's manifest was changed: it doesn't match the copy sealed inside the backup. "
                           "Nothing was restored.", "changed")
        if m is not None and inner is None:
            raise KitError("The kit's manifest doesn't belong to this backup. Nothing was restored.", "changed")
        dbc = _db_check(zp)
        if dbc not in ("ok", "none"):
            raise KitError("The database inside the kit failed its integrity check. Nothing was restored.", "changed")
    except BaseException:
        backup_crypto.cancel_preview(token)
        raise
    notes = []
    if m is None:
        notes.append("The kit's manifest is missing; the backup itself was checked by its encryption.")
    if not (folder / GUIDE).is_file():
        notes.append("The Recovery Guide is missing from the folder (it holds instructions only).")
    counts = {k: pv.get(k) for k in ("conversations", "messages", "memories", "documents", "files", "bytes")}
    return {"token": token, "expires_in": pv["expires_in"], "kit": inner is not None,
            "created": (inner or {}).get("created") or pv.get("created"),
            "app_version": (inner or {}).get("app_version") or pv.get("app_version"),
            "backup_id": (inner or {}).get("backup_id"), "counts": counts, "db_check": dbc,
            "manifest_match": True if (m is not None and inner is not None) else None,
            "categories_included": (inner or {}).get("categories_included") or CATEGORIES_INCLUDED,
            "will_not_return": [c["name"] + ": " + c["why"] for c in ((inner or {}).get("categories_excluded")
                                                                       or CATEGORIES_EXCLUDED)],
            "replaces": "A restore replaces all of this app's data on this PC with the kit's. Your current data is first "
                        "saved as an encrypted safety copy, and nothing changes until you restart Abhify.AI.",
            "notes": notes}


def cancel(token: str) -> bool:
    return backup_crypto.cancel_preview(token)


def restore(token: str, confirm: bool, max_schema: int) -> dict[str, Any]:
    """Stage the previewed kit through the existing restore path (applied at the next start, after an encrypted safety
    copy of the current data). The kit itself is never changed."""
    if not confirm:
        raise KitError("Confirm the restore first. Nothing was changed.", "confirm")
    try:
        p = backup_crypto.take_preview(token)
    except backup_crypto.BackupError:
        raise KitError("That preview has expired. Choose the kit again.", "expired") from None
    zp = Path(p["zip"])
    try:
        manifest = lfs.stage_restore(zp, max_schema)
    except (ValueError, OSError) as e:
        raise KitError(f"The kit couldn't be prepared for restore: {e}", "format") from None
    finally:
        zp.unlink(missing_ok=True)
    return {"staged": True, "restart_required": True, "created": manifest.get("created"),
            "note": "Restart Abhify.AI to finish the restore. Your current data is first saved as an encrypted safety "
                    "copy. After the restart: enter your online provider keys again, pair your phone again, and "
                    "download your AI models if they are missing. Search rebuilds from your restored data."}


# --------------------------------------------------------------------------- the two text files
def guide_text(m: dict[str, Any]) -> str:
    """The Recovery Guide: instructions and the kit's identifiers. Never a key, passphrase, token or personal content."""
    key_line = (f"Key ID of the Recovery Key that opens it: {m['key_id']} (printed next to your key)"
                if m.get("key_id") else "It opens with the passphrase you chose (there is no Key ID for a passphrase).")
    secret_word = "Recovery Key" if m.get("key_id") else "passphrase"
    inc = "\n".join(f"  - {c}" for c in m.get("categories_included", []))
    exc = "\n".join(f"  - {c['name']}: {c['why']}" for c in m.get("categories_excluded", []))
    return f"""ABHIFY.AI PERSONAL RECOVERY KIT - RECOVERY GUIDE
==================================================

This file holds instructions only. It contains no key, no passphrase, no password,
no API key, no token and none of your personal content. It is safe to read.

1. WHAT THIS FOLDER IS
----------------------
This folder is a complete, encrypted backup of your Abhify.AI data from one Windows PC.
To restore it you need three things:
  1. this folder (keep all four files together);
  2. your {secret_word}, which you keep somewhere else (paper, a password manager);
  3. Abhify.AI for Windows, version {m.get('app_version')} or newer.

2. BACKUP DETAILS
-----------------
App version:            {m.get('app_version')}
Platform:               Windows
Kit format version:     {m.get('kit_version')}  (data version {m.get('data_schema')})
Created:                {m.get('created')}
Backup ID:              {m.get('backup_id')}
{key_line}

Included:
{inc}

Not included (and why):
{exc}

3. HOW IT IS PROTECTED
----------------------
{ABK} is encrypted with AES-256-GCM. The key that locks it is made from your {secret_word}
(PBKDF2-HMAC-SHA256, {m.get('kdf_rounds')} rounds) and is never stored anywhere: not in this folder,
not in the app, not online. Every part of the file carries an authentication tag, so any
change is detected. Without your {secret_word} nobody can open it - including you.

4. HOW TO RESTORE
-----------------
  1. Install Abhify.AI for Windows (version {m.get('app_version')} or newer) and open it.
  2. Open Settings > Privacy & Security > Personal Recovery Kit > Restore.
  3. Choose this folder (or the file {ABK}).
  4. Type your {secret_word}. The app checks it, opens the backup in its own private
     folder, and shows what the kit holds. Nothing changes yet.
  5. Read the summary and confirm. Your current data is first saved as an encrypted safety
     copy; then restart Abhify.AI to finish.
This folder is never changed or deleted by a restore.

5. AFTER THE RESTORE
--------------------
  - Enter your online AI provider keys again (Settings > AI providers), if you used any.
  - Pair your phone again (Settings > System & data > Companion access).
  - Sign in to Google Drive again, if you used it.
  - Download your AI models again if they are missing (Settings > Models).
  - Search rebuilds from your restored data; if it doesn't, use Settings > Search > Rebuild.

6. COMPATIBILITY
----------------
  - Windows only. An Android or Web kit restores only on Android or in the Web app.
  - Abhify.AI {m.get('app_version')} or newer. An older version can't open a newer kit.

7. WARNINGS
-----------
  - If you lose your {secret_word}, this backup can never be opened. There is no reset,
    no back door and no online recovery.
  - Keep your {secret_word} and this folder apart. Anyone who has both can read your data.
  - Never send your {secret_word} to anyone, including anyone who says they are "support".

8. TROUBLESHOOTING
------------------
  - "The key is wrong": check each group of the key. The app catches most typos itself.
    "Belongs to a different kit" means the Key ID doesn't match: find the key printed with
    the Key ID shown above.
  - "Changed or damaged": a file in this folder is not the one the app wrote. Use another
    copy of the kit if you have one.
  - To check a file by hand, compare its SHA-256 with {MANIFEST}:
      PowerShell:  Get-FileHash "{ABK}" -Algorithm SHA256
      Command:     certutil -hashfile "{ABK}" SHA256
  - {REPORT} records every check made on this kit.
"""


def report_text(m: dict[str, Any], checked: dict[str, Any], db_before: str, what: str) -> str:
    files = "\n".join(f"  {f['name']}: {f['bytes']} bytes, SHA-256 {f['sha256']}" for f in m.get("files", []))
    return f"""ABHIFY.AI PERSONAL RECOVERY KIT - INTEGRITY REPORT
===================================================
{what} on {datetime.now().astimezone():%Y-%m-%d %H:%M %z} by Abhify.AI {__version__} (Windows).
Backup ID: {m.get('backup_id')}

Files:
{files}

Checks made after the kit was written to this folder and read back from it:
  Every encrypted part opened and its authentication tag matched: yes
  The decrypted content matched what was encrypted (SHA-256): yes, {checked.get('sha256_plain')}
  The manifest matches the copy sealed inside the backup: {'yes' if checked.get('manifest_match') else 'not available'}
  Database integrity check before encryption: {db_before}
  Database integrity check after decryption: {checked.get('db_check')}

This report holds no key, passphrase or personal content.
"""


# --------------------------------------------------------------------------- status
def status() -> dict[str, Any]:
    r = remembered()
    return {"key_id": r.get("key_id"), "last": r.get("last"), "min_passphrase": MIN_KIT_PASSPHRASE,
            "reindex": REINDEX}


REINDEX: dict[str, Any] = {"status": None}


def reindex_after_restore(rebuild_knowledge) -> dict[str, Any]:
    """After a kit restore (marker written by apply_pending_restore): the search index was left out of the kit (D5),
    so the Knowledge index is rebuilt from the restored documents. Semantic search rebuilds itself at the next search.
    Needs the embedding model; if it is missing, Settings shows how to rebuild later. The marker is removed either way."""
    marker = lfs.cache_dir() / "recovery-kit-reindex.json"
    if not marker.exists():
        return REINDEX
    REINDEX.update(status="running")
    try:
        rebuild_knowledge()
        REINDEX.update(status="done")
    except Exception as e:                                             # noqa: BLE001 - never blocks the app
        REINDEX.update(status="later", error=type(e).__name__)
        log.warning("Search rebuild after the kit restore will need Settings > Rebuild (%s)", type(e).__name__)
    finally:
        marker.unlink(missing_ok=True)
    return REINDEX
