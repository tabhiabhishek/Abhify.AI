"""
local_file_service.py: where Abhify.AI keeps each installation's local data.

Program files and user data are kept apart. User data lives in an OS-appropriate
per-user folder, never inside the (possibly read-only) installation folder:

    Windows : %LOCALAPPDATA%\\AbhifyAI
    macOS   : ~/Library/Application Support/AbhifyAI
    Linux   : $XDG_DATA_HOME/AbhifyAI  (default ~/.local/share/AbhifyAI)

Override order (highest first):
    1. ABHIFY_DATA_DIR (or legacy DATA_DIR, used by Docker) environment variable
    2. a relocation pointer written by `relocate_data_dir()` at
       <default root>/config/location.json
    3. the OS default above

Layout:
    AbhifyAI/
    ├── config/settings.json        machine config: model profile, feature switches
    ├── data/abhify.db              SQLite: progress, conversations, memories, documents
    ├── data/chroma/                ChromaDB vector store
    ├── data/documents/uploads/     original files added through the app
    ├── data/memory/                reserved for memory exports
    ├── data/backups/               automatic + manual backups (zip / .db)
    ├── logs/
    └── cache/                      restore staging, temp files

Model weights are NOT stored here: Ollama keeps them in its own model folder.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import sqlite3
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from version import APP_ID, __version__

log = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
LEGACY_DATA_DIR = BACKEND_DIR / "data"          # v1.0.0 stored data next to the code

_root_cache: Path | None = None


# --------------------------------------------------------------------------- locations
def default_root() -> Path:
    """OS default per-user data root (no overrides)."""
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif system == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_ID


def _pointer_file() -> Path:
    return default_root() / "config" / "location.json"


def resolve_root() -> Path:
    """Active data root, honouring env override and relocation pointer."""
    env = os.environ.get("ABHIFY_DATA_DIR") or os.environ.get("DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    ptr = _pointer_file()
    if ptr.is_file():
        try:
            target = Path(json.loads(ptr.read_text(encoding="utf-8"))["data_root"])
            if target.is_dir():
                return target
            log.error("Relocated data root %s is missing; falling back to default", target)
        except (ValueError, KeyError, OSError) as e:
            log.error("Ignoring unreadable location.json: %s", e)
    return default_root()


def root() -> Path:
    """Cached active root (changing it requires an app restart)."""
    global _root_cache
    if _root_cache is None:
        _root_cache = resolve_root()
    return _root_cache


def reset_cache() -> None:
    """For tests: forget the cached root so env changes take effect."""
    global _root_cache
    _root_cache = None


def config_dir() -> Path: return root() / "config"
def data_dir() -> Path: return root() / "data"
def db_path() -> Path: return data_dir() / "abhify.db"
def chroma_dir() -> Path: return data_dir() / "chroma"
def documents_dir() -> Path: return data_dir() / "documents"
def uploads_dir() -> Path: return documents_dir() / "uploads"
def memory_dir() -> Path: return data_dir() / "memory"
def backups_dir() -> Path: return data_dir() / "backups"
def logs_dir() -> Path: return root() / "logs"
def cache_dir() -> Path: return root() / "cache"
def settings_path() -> Path: return config_dir() / "settings.json"
def default_knowledge_dir() -> Path: return Path.home() / "Abhify_Knowledge"


def ensure_layout() -> Path:
    """Create the directory layout (idempotent). Returns the root."""
    for d in (config_dir(), data_dir(), chroma_dir(), uploads_dir(), memory_dir(),
              backups_dir(), logs_dir(), cache_dir()):
        d.mkdir(parents=True, exist_ok=True)
    return root()


def is_writable(path: Path) -> bool:
    """True if we can create and delete a file inside `path` (creating it if needed)."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path, prefix=".write-test-", delete=True):
            pass
        return True
    except OSError:
        return False


def free_bytes(path: Path) -> int:
    """Free space on the drive holding `path` (walks up to an existing parent)."""
    p = path
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free


def dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


# --------------------------------------------------------------------------- settings.json
DEFAULT_SETTINGS: dict[str, Any] = {
    "setup_completed": False,
    "model_profile": "balanced",
    "models": {"llm": "qwen2.5", "embed": "nomic-embed-text"},
    "features": {"web_search": True, "voice_whisper": True, "local_tts": False, "folder_watcher": False},
    "knowledge": {
        "folder": None,                 # None = default %USERPROFILE%\Abhify_Knowledge (created on first start)
        "watcher_enabled": False,       # the user turns the watcher on explicitly
        "collection": "knowledge_base", # active Chroma collection (changes only after a validated rebuild)
        "index_embed_model": None,      # embedding model that built the active collection
        "previous_collections": [],     # kept after a rebuild until the user cleans them up
        "max_file_mb": 20,
    },
    "companion": {"enabled": False, "token_sha256": None, "created_at": None,
                  "registration_mode": "invite_only",   # invite_only | public (see membership.py)
                  "lan_access": False},                 # listen on all interfaces (plain Wi-Fi HTTP); off = 127.0.0.1
    "updates": {"manifest_url": None, "check_on_start": False,   # opt-in; nothing is checked by default
                "trusted_keys": {},                # {key_id: base64 Ed25519 PUBLIC key} of the publisher (updates.py)
                "check_interval_hours": 24},
}


def load_settings() -> dict[str, Any]:
    """settings.json merged over defaults (missing keys get defaults)."""
    data: dict[str, Any] = {}
    p = settings_path()
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            log.error("settings.json unreadable (%s); using defaults", e)
    merged = json.loads(json.dumps(DEFAULT_SETTINGS))
    for k, v in data.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k].update(v)
        else:
            merged[k] = v
    return merged


def save_settings(settings: dict[str, Any]) -> None:
    """Atomic write: never leaves a half-written settings.json behind."""
    config_dir().mkdir(parents=True, exist_ok=True)
    tmp = settings_path().with_suffix(".json.tmp")
    tmp.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    os.replace(tmp, settings_path())


def update_settings(**changes: Any) -> dict[str, Any]:
    s = load_settings()
    for k, v in changes.items():
        if isinstance(v, dict) and isinstance(s.get(k), dict):
            s[k].update(v)
        else:
            s[k] = v
    save_settings(s)
    return s


# --------------------------------------------------------------------------- legacy migration (v1 -> v2)
def migrate_legacy_data(legacy: Path | None = None) -> dict[str, Any] | None:
    """Copy v1.0.0 data (backend/data/progress.db + chroma/) into the new data root.

    Copy, never move: the old folder is left untouched so nothing is lost if
    anything goes wrong. Runs only once, and only when the new DB doesn't exist yet.
    """
    legacy = legacy or LEGACY_DATA_DIR
    marker = config_dir() / "migrated_from_v1.json"
    if marker.exists() or db_path().exists():
        return None
    old_db, old_chroma = legacy / "progress.db", legacy / "chroma"
    if not old_db.exists() and not old_chroma.exists():
        return None
    if legacy.resolve() == data_dir().resolve():
        return None

    report: dict[str, Any] = {"from": str(legacy), "to": str(data_dir()), "at": datetime.now().isoformat()}
    if old_db.exists():
        _sqlite_copy(old_db, db_path())
        report["database"] = "copied progress.db -> abhify.db"
    if old_chroma.exists() and not any(chroma_dir().iterdir()):
        shutil.copytree(old_chroma, chroma_dir(), dirs_exist_ok=True)
        report["chroma"] = "copied"
    marker.write_text(json.dumps(report, indent=2), encoding="utf-8")
    log.info("Migrated v1 data: %s", report)
    return report


def _sqlite_copy(src: Path, dst: Path) -> None:
    """Consistent copy of a live SQLite DB using the backup API."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    s, d = sqlite3.connect(src), sqlite3.connect(dst)
    try:
        s.backup(d)
    finally:                       # `with sqlite3.connect()` does NOT close; Windows keeps the file locked
        d.close()
        s.close()


# --------------------------------------------------------------------------- backup / restore
BACKUP_INCLUDE = ("config", "data/abhify.db", "data/chroma", "data/documents", "data/memory",
                  # JSON files of later features (no database change): AI tasks, projects, career practice
                  "data/tasks.json", "data/projects.json", "data/career_mcq.json", "data/study.json",
                  "data/calendar.json", "data/focus.json",          # 7.4: calendar and Focus Mode
                  "data/goals.json", "data/habits.json",            # 7.5: goals and habits
                  "data/jobs.json",                                 # 7.6: saved jobs
                  "data/notebooks.json",                            # 7.7: research notebooks
                  "data/actions.json",                              # 7.8: Abhi actions switches and activity log (no content)
                  "data/priorities.json",                           # 8.3: today's top 3 priorities
                  "data/routines.json",                             # 8.6: routines (saved AI tasks on a schedule)
                  # 10.0 dev.1 (9.9.1 data safety): items the 10.0 audit found missing from backups
                  "data/reminders.json",                            # reminders
                  "data/workflows.json", "data/agent_runs.json",    # 9.7: agent workflows and their run history
                  "data/transcripts",                               # 9.9: saved transcripts (text and times only)
                  "data/voice_vocab.json")                          # 10.3: Personal Vocabulary (stays on this computer)

# 10.0 dev.1: the data inventory. Everything the app writes into data/ is either backed up (BACKUP_INCLUDE) or listed
# here with the reason it is left out; tests/test_data_inventory_100.py fails when a writer is in neither list.
BACKUP_EXCLUDED = {
    "data/backups": "the backups themselves",
    "data/voices": "downloaded natural voices: download them again in Settings → Voice",
    "data/model_speed.json": "measured model speeds: measured again as you use the models",
    "data/graph_corrections.json": "Knowledge Graph corrections hold only item ids and your notes; kept out of backups by design (9.2)",
    "data/voice-bench": "voice benchmark recordings (people reading fixed test sentences): kept out of backup files so recordings "
                        "are not copied around; delete them in Settings → Voice (10.3)",
}


def create_backup(label: str = "manual", dest_dir: Path | None = None, schema_version: int | None = None,
                  exclude: tuple[str, ...] = (), strip_pairing: bool = False,
                  extra_manifest: dict[str, Any] | None = None) -> Path:
    """Zip the user's data (DBs copied consistently). Excludes backups/, logs/, cache/.

    10.4 (Personal Recovery Kit), all off by default so every other backup is unchanged: `exclude` leaves out items of
    BACKUP_INCLUDE (the kit leaves out data/chroma, rebuilt after a restore); `strip_pairing` removes the phone pairing
    hashes from the COPY (never from the live data), so phones pair again after a restore; `extra_manifest` adds fields
    to backup-manifest.json under "recovery_kit"."""
    dest_dir = dest_dir or backups_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out, n = dest_dir / f"abhify-backup-{label}-{stamp}.zip", 2
    while out.exists():                                     # 10.1: two backups in one second never overwrite each other
        out, n = dest_dir / f"abhify-backup-{label}-{stamp}-{n}.zip", n + 1
    with tempfile.TemporaryDirectory(dir=cache_dir()) as tmp:
        tmp_root = Path(tmp)
        for rel in BACKUP_INCLUDE:
            src = root() / rel
            if rel in exclude or not src.exists():
                continue
            dst = tmp_root / rel
            if src.is_file() and src.suffix in (".db", ".sqlite3"):
                _sqlite_copy(src, dst)
            elif src.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            else:
                shutil.copytree(src, dst, ignore=_ignore_sqlite_journals, dirs_exist_ok=True)
                for db in src.rglob("*.sqlite3"):           # re-copy live sqlite files consistently
                    _sqlite_copy(db, dst / db.relative_to(src))
        if strip_pairing:
            _strip_pairing(tmp_root)
        manifest = {"app": APP_ID, "app_version": __version__, "schema_version": schema_version,
                    "created": datetime.now().isoformat(), "label": label}
        if extra_manifest:
            manifest["recovery_kit"] = extra_manifest
        (tmp_root / "backup-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in tmp_root.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(tmp_root).as_posix())
    log.info("Backup written: %s", out)
    return out


def _strip_pairing(copy_root: Path) -> None:
    """10.4 Recovery Kit (D10): remove phone pairings from a backup COPY. Companion access is switched off in the copied
    settings, and every paired device and invitation in the copied database loses its hash and is marked revoked; the
    copy is then vacuumed (with secure_delete) so the old hashes don't stay in free pages. The live data is not touched."""
    import sqlite3
    sp = copy_root / "config" / "settings.json"
    if sp.is_file():
        try:
            s = json.loads(sp.read_text(encoding="utf-8"))
        except ValueError:
            s = None
        if isinstance(s, dict):
            comp = s.get("companion") if isinstance(s.get("companion"), dict) else {}
            s["companion"] = {**comp, "enabled": False, "token_sha256": None, "created_at": None, "lan_access": False}
            sp.write_text(json.dumps(s, indent=2), encoding="utf-8")
    dbp = copy_root / "data" / "abhify.db"
    if not dbp.is_file():
        return
    con = sqlite3.connect(dbp)
    try:
        con.execute("PRAGMA secure_delete = ON")
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "members" in tables:
            con.execute("UPDATE members SET token_sha256 = 'removed-' || id, "
                        "revoked_at = COALESCE(revoked_at, datetime('now'))")
        if "invitations" in tables:
            con.execute("UPDATE invitations SET code_sha256 = 'removed-' || id, "
                        "revoked_at = COALESCE(revoked_at, datetime('now'))")
        if "member_tokens" in tables:
            con.execute("UPDATE member_tokens SET prev_token_sha256 = NULL, prev_token_until = NULL, "
                        "stop_reason = COALESCE(stop_reason, 'revoked')")
        con.commit()
        con.execute("VACUUM")
    finally:
        con.close()


def _ignore_sqlite_journals(_dir: str, names: list[str]) -> list[str]:
    return [n for n in names if n.endswith(("-wal", "-shm", "-journal"))]


SAFETY_LABELS = ("pre-upgrade", "pre-schema", "pre-restore")


def backup_kind(name: str) -> dict[str, Any]:
    """10.1: encrypted (.abz, .abx) or not; and whether the app made it on its own as a safety copy (before an update, a
    database upgrade or a restore). Safety copies stay on this computer, next to the data they copy. Since 10.1 (owner
    decision) they are encrypted with a key protected by the Windows account (safety_copy.py); copies made by earlier
    versions are plain and are listed as such (never changed or deleted on their own)."""
    encrypted = name.endswith((".abz", ".abx"))
    safety = any(f"-{s}" in name for s in SAFETY_LABELS)
    return {"encrypted": encrypted, "kind": "safety copy" if safety else "backup"}


def list_backups() -> list[dict[str, Any]]:
    out = []
    for f in sorted(backups_dir().glob("abhify-*"), key=lambda p: p.stat().st_mtime, reverse=True):
        if f.name.endswith(".part"):                         # 10.1: an unfinished encrypted backup is never listed
            continue
        out.append({"name": f.name, "size": f.stat().st_size,
                    "created": datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds"), **backup_kind(f.name)})
    return out


def validate_backup(zip_path: Path, max_schema: int) -> dict[str, Any]:
    """Check a backup zip is ours, safe to extract, and not from a newer schema."""
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        for n in names:                                     # zip-slip protection
            p = PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts or ":" in n:
                raise ValueError(f"Unsafe path in backup: {n}")
            if not (n == "backup-manifest.json" or n.startswith(("config/", "data/"))):
                raise ValueError(f"Unexpected file in backup: {n}")
        try:
            manifest = json.loads(z.read("backup-manifest.json"))
        except KeyError:
            raise ValueError("Not an Abhify.AI backup (manifest missing)")
    if manifest.get("app") != APP_ID:
        raise ValueError("Not an Abhify.AI backup")
    sv = manifest.get("schema_version")
    if isinstance(sv, int) and sv > max_schema:
        raise ValueError(f"Backup schema v{sv} is newer than this app supports (v{max_schema}). Update the app first.")
    return manifest


def stage_restore(zip_path: Path, max_schema: int) -> dict[str, Any]:
    """Extract a validated backup into cache/restore-staging. Applied on next start."""
    manifest = validate_backup(zip_path, max_schema)
    staging = cache_dir() / "restore-staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(staging)
    (cache_dir() / "restore-pending.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


RESTORE_NOT_APPLIED = ("The restore was not applied: Abhify.AI couldn't make an encrypted safety copy of your current data "
                       "first, so nothing was changed. Choose the backup again to retry.")


def _restore_items(scope: str) -> list[str]:
    """What a restore replaces: everything a full backup holds, or (a database-only safety copy) the database alone.
    The database's -wal/-shm files belong to it and move with it."""
    items = ["data/abhify.db"] if scope == "database" else list(BACKUP_INCLUDE)
    if "data/abhify.db" in items:
        items += ["data/abhify.db-wal", "data/abhify.db-shm"]
    return items


def apply_pending_restore() -> dict[str, Any] | None:
    """Run at startup BEFORE databases are opened.

    10.1 (owner decision): first an encrypted safety copy of the current data is made and verified
    (backups/abhify-backup-pre-restore-<time>.abz, opened only by this Windows account). If that fails, the restore is
    cancelled and nothing changes: there is no unencrypted fallback. Then the staged backup is moved into place; the
    previous plain files are removed only after everything is in place (on a failure they are put back).
    """
    import safety_copy
    pending = cache_dir() / "restore-pending.json"
    staging = cache_dir() / "restore-staging"
    if not pending.exists() or not staging.exists():
        return None
    manifest = json.loads(pending.read_text(encoding="utf-8"))
    scope = "database" if manifest.get("scope") == "database" else "full"
    items = _restore_items(scope)
    copy = None
    no_copy_needed = False
    if any((root() / rel).exists() for rel in items):
        try:
            copy = safety_copy.create_full("pre-restore") if scope == "full" else safety_copy.create_database("pre-restore")
        except Exception as e:                                   # never apply a restore without the encrypted copy
            # 10.4 Recovery Kit (§13 #4, B2): on a brand-new install the Windows account key may not be usable yet. Only
            # for a Recovery Kit restore, and only when the current data is the empty first-start state (checked by
            # content), there is nothing to keep, so the restore goes ahead without a copy and says so.
            if manifest.get("recovery_kit") and scope == "full" and is_first_start_state():
                log.warning("No safety copy was needed: this install holds no data yet (%s)", type(e).__name__)
                no_copy_needed = True
            else:
                log.error("Restore not applied: the encrypted safety copy failed (%s)", type(e).__name__)
                shutil.rmtree(staging, ignore_errors=True)
                pending.unlink(missing_ok=True)
                return {"applied": False, "error": RESTORE_NOT_APPLIED, "restored": None, "previous_data": None}
    old = cache_dir() / f"restore-previous-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    old.mkdir(parents=True)
    moved_out: list[str] = []
    moved_in: list[str] = []
    try:
        for rel in items:
            cur = root() / rel
            if cur.exists():
                (old / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(cur), str(old / rel))
                moved_out.append(rel)
        for rel in items:
            new = staging / rel
            if new.exists():
                (root() / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(new), str(root() / rel))
                moved_in.append(rel)
    except Exception:
        for rel in moved_in:                                     # put everything back as it was
            shutil.move(str(root() / rel), str(staging / rel))
        for rel in moved_out:
            shutil.move(str(old / rel), str(root() / rel))
        raise
    shutil.rmtree(old, ignore_errors=True)                       # the encrypted, verified copy holds the previous data
    shutil.rmtree(staging, ignore_errors=True)
    pending.unlink()
    ensure_layout()
    log.warning("Restored backup from %s; previous data kept in the encrypted safety copy %s", manifest.get("created"),
                copy.name if copy else "(there was none)")
    out = {"applied": True, "restored": manifest, "scope": scope, "previous_data": str(copy) if copy else None,
           "safety_copy": copy.name if copy else None}
    if no_copy_needed:
        out["safety_copy_note"] = "No safety copy was made: this installation held no data yet."
    kit = manifest.get("recovery_kit")
    if isinstance(kit, dict) and kit.get("key_id"):              # 10.4: the restored settings predate this kit's Key ID:
        try:                                                     # remember it (the identifier only, never the key)
            rk_now = load_settings().get("recovery_kit")
            update_settings(recovery_kit={**(rk_now if isinstance(rk_now, dict) else {}), "key_id": str(kit["key_id"])})
        except Exception as e:                                   # noqa: BLE001 - never undoes an applied restore
            log.warning("The kit's Key ID couldn't be remembered after the restore: %s", type(e).__name__)
    if manifest.get("recovery_kit"):                             # 10.4: the search indexes are rebuilt from the restored data
        (cache_dir() / "recovery-kit-reindex.json").write_text(json.dumps({"restored": manifest.get("created")}),
                                                               encoding="utf-8")
    return out


def is_first_start_state() -> bool:
    """10.4 (B2): True only when this installation holds no user content: no documents, memory files or transcripts, no
    JSON store with any list item, and no row in any database table except migration bookkeeping and full-text-search
    internals. Anything unreadable counts as content (conservative)."""
    import sqlite3
    try:
        for rel in BACKUP_INCLUDE:
            p = root() / rel
            if rel in ("config", "data/abhify.db", "data/chroma") or not p.exists():
                continue
            if p.is_dir():
                if any(f.is_file() for f in p.rglob("*")):
                    return False
            elif p.suffix == ".json":
                if _has_items(json.loads(p.read_text(encoding="utf-8") or "null")):
                    return False
            else:
                return False
        dbp = db_path()
        if dbp.exists():
            con = sqlite3.connect(f"file:{dbp.as_posix()}?mode=ro", uri=True)
            try:
                rows = con.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'").fetchall()
                virtual = [n for n, sql in rows if (sql or "").upper().startswith("CREATE VIRTUAL TABLE")]
                for name, _sql in rows:
                    if name.startswith("sqlite_") or name == "schema_migrations" or name in virtual \
                            or any(name.startswith(v + "_") for v in virtual):
                        continue
                    if con.execute(f'SELECT 1 FROM "{name}" LIMIT 1').fetchone():   # names come from sqlite_master
                        return False
            finally:
                con.close()
        return True
    except Exception:                                            # unreadable: assume there is data to keep
        return False


def _has_items(v: Any) -> bool:
    if isinstance(v, list):
        return len(v) > 0
    if isinstance(v, dict):
        return any(_has_items(x) for x in v.values())
    return False


# --------------------------------------------------------------------------- relocation
def relocate_data_dir(new_root: Path) -> dict[str, Any]:
    """Copy all user data to `new_root` and point the app at it (restart required).

    The old data stays where it is; delete it manually once you've confirmed the
    new location works. Not available when ABHIFY_DATA_DIR / DATA_DIR is set.
    """
    if os.environ.get("ABHIFY_DATA_DIR") or os.environ.get("DATA_DIR"):
        raise ValueError("Data location is fixed by the ABHIFY_DATA_DIR/DATA_DIR environment variable")
    new_root = new_root.expanduser()
    if not new_root.is_absolute():
        raise ValueError("Please choose an absolute folder path")
    new_root = new_root.resolve()
    cur = root().resolve()
    if new_root == cur or cur in new_root.parents:
        raise ValueError("The new location must be outside the current data folder")
    if new_root.exists() and any(new_root.iterdir()):
        raise ValueError("The target folder must be empty or not exist yet")
    if not is_writable(new_root):
        raise ValueError("The target folder is not writable")
    need = dir_size(cur)
    if free_bytes(new_root) < need * 1.1 + 50 * 1024 * 1024:
        raise ValueError(f"Not enough free space: need about {need / 1e9:.2f} GB")

    for rel in BACKUP_INCLUDE:
        src = cur / rel
        if not src.exists():
            continue
        dst = new_root / rel
        if src.is_file() and src.suffix == ".db":
            _sqlite_copy(src, dst)
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        else:
            shutil.copytree(src, dst, ignore=_ignore_sqlite_journals)
            for db in src.rglob("*.sqlite3"):
                _sqlite_copy(db, dst / db.relative_to(src))
    keys = cur / "secrets" / "safety-copies"                  # 10.1: so safety copies stay readable after a move
    if keys.is_dir():                                         # (the key files open only for this Windows account)
        shutil.copytree(keys, new_root / "secrets" / "safety-copies")
    copied = dir_size(new_root)
    if copied < need * 0.5:                                   # sanity check (journals excluded)
        raise ValueError("Copy verification failed; the old location is still in use")

    _pointer_file().parent.mkdir(parents=True, exist_ok=True)
    tmp = _pointer_file().with_suffix(".tmp")
    tmp.write_text(json.dumps({"data_root": str(new_root), "moved_at": time.time(), "previous": str(cur)}), encoding="utf-8")
    os.replace(tmp, _pointer_file())
    return {"new_root": str(new_root), "previous_root": str(cur), "bytes_copied": copied, "restart_required": True}


# --------------------------------------------------------------------------- knowledge folder policy
def knowledge_folder() -> Path:
    configured = load_settings()["knowledge"].get("folder")
    return Path(configured) if configured else default_knowledge_dir()


def validate_knowledge_folder(path: Path) -> Path:
    """A folder the user may choose to watch. Refuses broad or sensitive locations so the
    watcher can never be pointed at a whole drive, the system, or Abhify.AI's own data."""
    path = Path(path).expanduser()
    if not path.is_absolute():
        raise ValueError("Please choose an absolute folder path")
    path = path.resolve()
    home = Path.home().resolve()
    if path == Path(path.anchor):
        raise ValueError("A whole drive can't be watched. Choose a specific folder.")
    if path == home:
        raise ValueError("Your entire user folder can't be watched. Choose a subfolder such as Documents/Notes.")
    forbidden = [root(), Path(os.environ.get("SystemRoot", r"C:\Windows")),
                 Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
                 Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
                 Path(os.environ.get("ProgramData", r"C:\ProgramData")),
                 home / "AppData", home / ".ollama", BACKEND_DIR.parent]
    for f in forbidden:
        try:
            f = f.resolve()
        except OSError:
            continue
        if path == f or f in path.parents:
            raise ValueError(f"This location can't be watched ({f}).")
    if root().resolve().is_relative_to(path):
        raise ValueError("The knowledge folder can't contain Abhify.AI's data folder.")
    if path.exists() and not path.is_dir():
        raise ValueError("That path is a file, not a folder")
    return path
