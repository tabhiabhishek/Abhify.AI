"""
database.py: SQLite access + schema migrations for Abhify.AI.

One database file (data/abhify.db) holds progress, conversations, memories,
user preferences and document-index metadata. ChromaDB keeps the embeddings.

Migrations
----------
`MIGRATIONS` is an append-only list. Each entry upgrades the schema by one
version inside a transaction; `PRAGMA user_version` records the current
version and `schema_migrations` keeps a history. Before any pending migration
runs, the database is backed up to data/backups/. A failed migration rolls back
and the app refuses to start rather than running on a half-migrated schema.

Never edit a migration that has shipped. Add a new one instead.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Iterator

import local_file_service as lfs
from version import __version__

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------- migrations
MIGRATIONS: list[tuple[str, str]] = [
    # v1: the schema shipped with AI Tech Pulse v1.0.0 (progress events).
    ("v1 progress events", """
        CREATE TABLE IF NOT EXISTS events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT    NOT NULL,
            kind        TEXT    NOT NULL CHECK (kind IN ('mcq', 'interview_view', 'chat')),
            category    TEXT,
            correct     INTEGER,
            item        TEXT,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, kind);
    """),
    # v2: conversations, personal memory, preferences, document index metadata.
    ("v2 conversations, memory, settings, documents", """
        CREATE TABLE conversations (
            id          TEXT PRIMARY KEY,
            title       TEXT NOT NULL DEFAULT 'New conversation',
            created_at  TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE messages (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content         TEXT NOT NULL,
            tools           TEXT,                    -- JSON list of tool names used
            sources         TEXT,                    -- JSON list of cited sources
            created_at      TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX idx_messages_conv ON messages(conversation_id, id);

        CREATE TABLE memories (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            content     TEXT NOT NULL,
            category    TEXT NOT NULL DEFAULT 'general',   -- general | preference | goal | weak_topic | fact
            source      TEXT NOT NULL DEFAULT 'user' CHECK (source IN ('user', 'assistant')),
            pinned      INTEGER NOT NULL DEFAULT 0,        -- pinned memories are always included
            created_at  TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE VIRTUAL TABLE memories_fts USING fts5(content, category, content='memories', content_rowid='id');
        CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts(rowid, content, category) VALUES (new.id, new.content, new.category);
        END;
        CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category) VALUES ('delete', old.id, old.content, old.category);
        END;
        CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category) VALUES ('delete', old.id, old.content, old.category);
            INSERT INTO memories_fts(rowid, content, category) VALUES (new.id, new.content, new.category);
        END;

        CREATE TABLE app_settings (
            key     TEXT PRIMARY KEY,
            value   TEXT NOT NULL                      -- JSON
        );

        CREATE TABLE documents (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            path        TEXT NOT NULL,                 -- original name (uploads) or absolute path (watcher)
            source      TEXT NOT NULL DEFAULT 'upload' CHECK (source IN ('upload', 'watcher')),
            sha256      TEXT NOT NULL,
            size        INTEGER NOT NULL DEFAULT 0,
            chunks      INTEGER NOT NULL DEFAULT 0,
            status      TEXT NOT NULL DEFAULT 'indexed' CHECK (status IN ('pending', 'indexed', 'failed', 'removed')),
            error       TEXT,
            modified_at TEXT,
            indexed_at  TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (source, path)
        );
        CREATE INDEX idx_documents_hash ON documents(sha256);
    """),
    # v3: stemming for memory search ("topics" finds "topic", "goals" finds "goal").
    ("v3 porter stemming for memory search", """
        DROP TRIGGER IF EXISTS memories_ai;
        DROP TRIGGER IF EXISTS memories_ad;
        DROP TRIGGER IF EXISTS memories_au;
        DROP TABLE IF EXISTS memories_fts;
        CREATE VIRTUAL TABLE memories_fts USING fts5(content, category, content='memories', content_rowid='id',
                                                     tokenize='porter unicode61');
        INSERT INTO memories_fts(memories_fts) VALUES ('rebuild');
        CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts(rowid, content, category) VALUES (new.id, new.content, new.category);
        END;
        CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category) VALUES ('delete', old.id, old.content, old.category);
        END;
        CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category) VALUES ('delete', old.id, old.content, old.category);
            INSERT INTO memories_fts(rowid, content, category) VALUES (new.id, new.content, new.category);
        END;
    """),
    # v4: per-file index tracking for the watched knowledge folder (M2).
    # SQLite can't alter a CHECK constraint, so the documents table is rebuilt and rows copied.
    ("v4 knowledge folder index tracking", """
        CREATE TABLE documents_v4 (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            path          TEXT NOT NULL,                 -- display name: file name (upload) or path relative to the folder
            source        TEXT NOT NULL DEFAULT 'upload' CHECK (source IN ('upload', 'watcher')),
            path_key      TEXT NOT NULL,                 -- identity: upload name, or normalised absolute path
            sha256        TEXT NOT NULL DEFAULT '',
            size          INTEGER NOT NULL DEFAULT 0,
            mtime         REAL,
            chunks        INTEGER NOT NULL DEFAULT 0,
            status        TEXT NOT NULL DEFAULT 'pending'
                          CHECK (status IN ('pending', 'indexed', 'failed', 'skipped', 'removed')),
            error         TEXT,
            attempts      INTEGER NOT NULL DEFAULT 0,
            next_retry_at REAL,
            embed_model   TEXT,
            modified_at   TEXT,
            indexed_at    TEXT,
            updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (source, path_key)
        );
        INSERT INTO documents_v4 (id, path, source, path_key, sha256, size, chunks, status, error, modified_at, indexed_at)
            SELECT id, path, source, path, sha256, size, chunks, status, error, modified_at, indexed_at FROM documents;
        DROP TABLE documents;
        ALTER TABLE documents_v4 RENAME TO documents;
        CREATE INDEX idx_documents_hash ON documents(sha256);
        CREATE INDEX idx_documents_status ON documents(source, status);
    """),
    # v5 (2.0.0-dev.6): companion membership. Additive only: no existing table is changed.
    # Each paired phone/device is a member with its own revocable credential (only a SHA-256 hash is
    # stored); invitations are single-use codes (hash only) with an expiry. See membership.py.
    ("v5 companion members and invitations", """
        CREATE TABLE members (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT NOT NULL,
            role          TEXT NOT NULL CHECK (role IN ('owner_device', 'member')),
            token_sha256  TEXT NOT NULL UNIQUE,
            created_at    TEXT NOT NULL DEFAULT (datetime('now')),
            last_seen_at  TEXT,
            expires_at    TEXT,                      -- NULL = no expiry
            revoked_at    TEXT,
            origin        TEXT NOT NULL DEFAULT 'invitation'
                          CHECK (origin IN ('invitation', 'public', 'legacy', 'owner')),
            invitation_id INTEGER
        );
        CREATE TABLE invitations (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            code_sha256   TEXT NOT NULL UNIQUE,
            label         TEXT NOT NULL DEFAULT '',
            role          TEXT NOT NULL CHECK (role IN ('owner_device', 'member')),
            device_days   INTEGER NOT NULL DEFAULT 0,  -- credential lifetime after redemption; 0 = no expiry
            created_at    TEXT NOT NULL DEFAULT (datetime('now')),
            expires_at    TEXT NOT NULL,
            used_at       TEXT,
            member_id     INTEGER REFERENCES members(id),
            revoked_at    TEXT
        );
        CREATE INDEX idx_members_active ON members(revoked_at, role);
    """),
    # v6 (7.0.0-dev.2): per-conversation model choice and the model that actually wrote each answer. Additive only
    # (two nullable columns); migrate() backs the database up before it runs.
    ("v6 conversation model and per-message model", """
        ALTER TABLE conversations ADD COLUMN model TEXT;
        ALTER TABLE messages ADD COLUMN model TEXT;
    """),
    # v7 (7.2.0-dev.1): manual encrypted Data & Sync bookkeeping. Additive only: three new tables, no existing table or
    # row is changed; migrate() backs the database up before it runs. See datasync_local.py / sync_core.py.
    ("v7 data sync bookkeeping", """
        CREATE TABLE sync_map (
            kind      TEXT NOT NULL,                 -- conversation | message | memory
            local_id  TEXT NOT NULL,                 -- this computer's row id
            rid       TEXT NOT NULL UNIQUE,          -- stable record id shared by every device
            PRIMARY KEY (kind, local_id)
        );
        CREATE TABLE sync_meta (
            key    TEXT PRIMARY KEY,
            value  TEXT NOT NULL                     -- JSON
        );
        CREATE TABLE sync_stash (                    -- messages of a conversation removed by sync, restored with it
            conv_rid  TEXT NOT NULL,
            data      TEXT NOT NULL,                 -- JSON list of message records
            at        TEXT NOT NULL DEFAULT (datetime('now'))
        );
    """),
]

SCHEMA_VERSION = len(MIGRATIONS)

DEFAULT_PREFS: dict[str, Any] = {
    "user_name": "",                 # 8.2.1: no default name (it was "Abhi", the assistant's own name, so every new user was called that); a saved name is kept
    "assistant_name": "Abhify",
    "voice_profile": {},             # 7.1.0-dev.2: style, voice, language, speed, pitch, volume for read-aloud (this computer)      # 7.1.0-dev.2: the assistant's personal name (identity.py); the product stays Abhify.AI
    "memory_enabled": True,          # long-term personal memory (injection + save_memory tool)
    "save_history": True,            # store chat conversations
    "history_retention_days": 0,     # 0 = keep forever
    # 5.2 answer style (same choices as the Android app); "auto"/"" add nothing to prompts
    "answer_detail": "auto",         # auto | concise | detailed
    "answer_depth": "auto",          # auto | beginner | intermediate | expert
    "answer_style": "auto",          # auto | direct | steps | examples
    "answer_language": "",           # a language name, or "" = the language the user writes in
    "persona": "assistant",          # 8.9: assistant (default) | friend (warm companion; same text as Android)
    "adaptive_model": False,         # 8.8: pick the best installed model for each question (off by default)
    "adaptive_context": False,
    "earlier_chats_context": True,   # 9.6 dev.2 (owner decision D2): relevant parts of other chats as local context (never online)
    "memory_unused_review_days": 0,  # 9.6 dev.3: suggest reviewing memories never used for N days (0 = off; suggests only)
    "online_fallback": False,        # 8.9: when the local model fails, a connected online provider answers (off by default)       # 8.8: size the context window to the model and free memory (off by default)
}


# --------------------------------------------------------------------------- connections
@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Short-lived connection; commits on success, rolls back on error."""
    conn = sqlite3.connect(lfs.db_path(), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # 10.4.0-dev.2 (P0, deletion means deletion): deleted rows are overwritten with zeros, not left in free pages
    conn.execute("PRAGMA secure_delete = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def scrub_after_delete() -> None:
    """10.4.0-dev.2 (P0): after a delete, older copies of the deleted pages can still sit in the write-ahead log (WAL)
    until it is checkpointed. Checkpoint it into the database (where secure_delete has zeroed the rows) and truncate it.
    Best effort: a busy log is left to SQLite's own checkpoint (the delete itself is already saved)."""
    try:
        conn = sqlite3.connect(lfs.db_path(), timeout=5)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()
    except Exception as e:                                       # noqa: BLE001
        log.info("WAL checkpoint after a delete skipped: %s", type(e).__name__)


def current_version(conn: sqlite3.Connection) -> int:
    v = conn.execute("PRAGMA user_version").fetchone()[0]
    if v == 0:
        # Databases from v1.0.0 have the events table but no user_version.
        has_events = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone()
        return 1 if has_events else 0
    return v


def migrate() -> dict[str, Any]:
    """Bring the database up to SCHEMA_VERSION. Safe to call on every start."""
    lfs.db_path().parent.mkdir(parents=True, exist_ok=True)
    existed = lfs.db_path().exists()
    conn = sqlite3.connect(lfs.db_path(), timeout=15, isolation_level=None)   # manual transactions
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        start = current_version(conn)
        if start > SCHEMA_VERSION:
            raise RuntimeError(f"Database schema v{start} is newer than this app (v{SCHEMA_VERSION}). "
                               "Install the newer Abhify.AI version or restore a backup.")
        backup = None
        if start < SCHEMA_VERSION and existed and start > 0:
            # 10.1 (owner decision): the copy before a database upgrade is encrypted for this Windows account and
            # verified. If it can't be made, the upgrade doesn't run (no unencrypted fallback); the data stays as it is.
            import safety_copy
            try:
                backup = safety_copy.create_database(f"pre-schema-v{SCHEMA_VERSION}", source=conn, schema_version=start)
            except Exception as e:
                raise RuntimeError(f"The database was not upgraded (v{start} to v{SCHEMA_VERSION}) because Abhify.AI "
                                   f"couldn't make an encrypted safety copy of it first ({type(e).__name__}). "
                                   "Nothing was changed.") from e
            log.info("Backed up database before migration (encrypted): %s", backup.name)

        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                            version INTEGER PRIMARY KEY, name TEXT NOT NULL,
                            app_version TEXT NOT NULL, applied_at TEXT NOT NULL DEFAULT (datetime('now')))""")
        for version in range(start + 1, SCHEMA_VERSION + 1):
            name, sql = MIGRATIONS[version - 1]
            try:
                conn.execute("BEGIN")
                for stmt in _split_sql(sql):
                    conn.execute(stmt)
                conn.execute(f"PRAGMA user_version = {version}")
                conn.execute("INSERT OR REPLACE INTO schema_migrations (version, name, app_version) VALUES (?, ?, ?)",
                             (version, name, __version__))
                conn.execute("COMMIT")
                log.info("Applied migration %d: %s", version, name)
            except Exception as e:
                conn.execute("ROLLBACK")
                raise RuntimeError(f"Migration {version} ({name}) failed and was rolled back: {e}. "
                                   f"Backup: {backup}") from e
        if start == 1 and current_version(conn) == SCHEMA_VERSION:
            # Record v1 for databases adopted from v1.0.0
            conn.execute("INSERT OR IGNORE INTO schema_migrations (version, name, app_version, applied_at) "
                         "VALUES (1, ?, '1.0.0', datetime('now'))", (MIGRATIONS[0][0],))
        return {"from": start, "to": SCHEMA_VERSION, "backup": str(backup) if backup else None}
    finally:
        conn.close()


def _split_sql(script: str) -> list[str]:
    """Split a migration script into statements, keeping CREATE TRIGGER ... END; blocks intact."""
    stmts, buf, in_trigger = [], [], False
    for line in script.strip().splitlines():
        s = line.strip()
        if not s:
            continue
        buf.append(line)
        if s.upper().startswith("CREATE TRIGGER"):
            in_trigger = True
        if in_trigger:
            if s.upper() == "END;":
                stmts.append("\n".join(buf)); buf, in_trigger = [], False
        elif s.endswith(";"):
            stmts.append("\n".join(buf)); buf = []
    if buf:
        stmts.append("\n".join(buf))
    return stmts


# --------------------------------------------------------------------------- preferences
def get_prefs() -> dict[str, Any]:
    with connect() as c:
        rows = {r["key"]: json.loads(r["value"]) for r in c.execute("SELECT key, value FROM app_settings")}
    return {**DEFAULT_PREFS, **rows}


def set_prefs(**changes: Any) -> dict[str, Any]:
    unknown = set(changes) - set(DEFAULT_PREFS)
    if unknown:
        raise ValueError(f"Unknown setting(s): {', '.join(sorted(unknown))}")
    with connect() as c:
        for k, v in changes.items():
            c.execute("INSERT INTO app_settings(key, value) VALUES (?, ?) "
                      "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, json.dumps(v)))
    return get_prefs()


# --------------------------------------------------------------------------- progress (v1 API, unchanged behaviour)
def record_event(user_id: str, kind: str, category: str | None, correct: bool | None, item: str | None) -> None:
    with connect() as c:
        c.execute("INSERT INTO events (user_id, kind, category, correct, item) VALUES (?, ?, ?, ?, ?)",
                  (user_id, kind, category, None if correct is None else int(correct), (item or "")[:500]))


def get_summary(user_id: str) -> dict[str, Any]:
    with connect() as c:
        row = c.execute("SELECT COUNT(*) AS total, COALESCE(SUM(correct), 0) AS correct "
                        "FROM events WHERE user_id = ? AND kind = 'mcq'", (user_id,)).fetchone()
        viewed = c.execute("SELECT COUNT(*) FROM events WHERE user_id = ? AND kind = 'interview_view'",
                           (user_id,)).fetchone()[0]
        by_cat = c.execute("SELECT category, COUNT(*) AS total, COALESCE(SUM(correct), 0) AS correct FROM events "
                           "WHERE user_id = ? AND kind = 'mcq' GROUP BY category ORDER BY total DESC",
                           (user_id,)).fetchall()
        days = [r[0] for r in c.execute(
            "SELECT DISTINCT date(created_at) FROM events WHERE user_id = ? ORDER BY 1 DESC", (user_id,))]

    streak, expected = 0, date.today()
    for d in days:
        d = date.fromisoformat(d)
        if d == expected or (streak == 0 and d == expected - timedelta(days=1)):
            streak += 1
            expected = d - timedelta(days=1)
        else:
            break
    total, correct = row["total"], row["correct"]
    weak = [dict(r) for r in by_cat if r["total"] >= 3 and r["correct"] / r["total"] < 0.6]
    return {"mcq_total": total, "mcq_correct": correct, "accuracy": round(100 * correct / total) if total else 0,
            "interview_viewed": viewed, "streak_days": streak, "by_category": [dict(r) for r in by_cat],
            "weak_topics": [w["category"] for w in weak]}


def seen_items(user_id: str, kind: str, limit: int = 30) -> list[str]:
    with connect() as c:
        return [r[0] for r in c.execute(
            "SELECT item FROM events WHERE user_id = ? AND kind = ? AND item != '' ORDER BY id DESC LIMIT ?",
            (user_id, kind, limit))]


# --------------------------------------------------------------------------- documents (index metadata)
DOC_FIELDS = ("path", "sha256", "size", "mtime", "chunks", "status", "error", "attempts", "next_retry_at",
              "embed_model", "modified_at", "indexed_at")


def find_document_by_hash(sha256: str, source: str | None = None) -> dict[str, Any] | None:
    q = "SELECT * FROM documents WHERE sha256 = ? AND status = 'indexed'" + (" AND source = ?" if source else "")
    with connect() as c:
        r = c.execute(q + " LIMIT 1", (sha256, source) if source else (sha256,)).fetchone()
    return dict(r) if r else None


def get_document(source: str, path_key: str) -> dict[str, Any] | None:
    with connect() as c:
        r = c.execute("SELECT * FROM documents WHERE source = ? AND path_key = ?", (source, path_key)).fetchone()
    return dict(r) if r else None


def save_document(source: str, path_key: str, **fields: Any) -> None:
    """Insert or update one document row (only the given fields change on update)."""
    bad = set(fields) - set(DOC_FIELDS)
    if bad:
        raise ValueError(f"Unknown document field(s): {bad}")
    fields.setdefault("path", path_key)
    cols = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    updates = ", ".join(f"{k} = excluded.{k}" for k in fields)
    with connect() as c:
        c.execute(f"INSERT INTO documents (source, path_key, {cols}) VALUES (?, ?, {marks}) "
                  f"ON CONFLICT(source, path_key) DO UPDATE SET {updates}, updated_at = datetime('now')",
                  (source, path_key, *fields.values()))


def upsert_document(path: str, source: str, sha256: str, size: int, chunks: int,
                    status: str = "indexed", error: str | None = None, modified_at: str | None = None) -> None:
    """Backwards-compatible helper used by uploads (path doubles as path_key)."""
    save_document(source, path, path=path, sha256=sha256, size=size, chunks=chunks, status=status, error=error,
                  modified_at=modified_at, indexed_at=datetime.now().isoformat(timespec="seconds"))


def delete_document(source: str, path_key: str) -> bool:
    """Removes one document record (7.2.1: deleting an uploaded document). True if a row was removed."""
    with connect() as c:
        return c.execute("DELETE FROM documents WHERE source = ? AND path_key = ?", (source, path_key)).rowcount > 0


def list_documents(source: str | None = None, status: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
    where, args = ["status != 'removed'"], []
    if source:
        where.append("source = ?"); args.append(source)
    if status:
        where.append("status = ?"); args.append(status)
    with connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT id, path, source, path_key, sha256, size, chunks, status, error, attempts, embed_model, indexed_at, "
            f"updated_at FROM documents WHERE {' AND '.join(where)} ORDER BY updated_at DESC LIMIT ?", (*args, limit))]


def document_counts(source: str | None = None) -> dict[str, int]:
    q = "SELECT status, COUNT(*) FROM documents" + (" WHERE source = ?" if source else "") + " GROUP BY status"
    with connect() as c:
        counts = {r[0]: r[1] for r in c.execute(q, (source,) if source else ())}
    counts["discovered"] = sum(v for k, v in counts.items() if k != "removed")
    return counts


def due_retries(now: float, max_attempts: int) -> list[dict[str, Any]]:
    with connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM documents WHERE source = 'watcher' AND status IN ('failed', 'pending') "
            "AND attempts < ? AND (next_retry_at IS NULL OR next_retry_at <= ?)", (max_attempts, now))]


def reset_failed(doc_id: int | None = None) -> int:
    q = "UPDATE documents SET attempts = 0, next_retry_at = NULL, status = 'pending' WHERE status = 'failed'"
    with connect() as c:
        return c.execute(q + (" AND id = ?" if doc_id else ""), (doc_id,) if doc_id else ()).rowcount
