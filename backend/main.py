"""
main.py: Abhify.AI FastAPI backend.

Learning features
  GET  /health                    status for the PWA's online badge (app version, Ollama, models, internet)
  POST /chat                      agent chat (documents, memory, web); history stored in SQLite
  GET  /news                      live AI/ML news summarized by the local LLM (needs internet)
  POST /generate-question         AI-generated interview questions
  POST /generate-mcq              AI-generated multiple-choice questions
  POST /transcribe                Faster-Whisper transcription
  GET  /providers                 7.1: cloud AI providers (Gemini, Groq, OpenRouter, custom): state, masked key, models
  PUT  /providers/{id}/key        7.1: test and save a key (DPAPI-encrypted); POST /providers/{id}/test; PUT/DELETE /providers/{id}
  GET  /voice/status              7.1: local speech engine status (model installed, download size/progress)
  POST /voice/model/download      7.1: download the speech model, only with confirm (this computer only)
  PUT  /voice/model               8.13: choose the speech model (base, small, medium); downloads only on request
  POST /voice                     audio -> transcription -> agent answer
  POST /knowledge/upload          add a PDF / .txt / .md to the knowledge base (de-duplicated)
  GET  /knowledge                 documents in the knowledge base
  GET  /progress/{user_id}        progress summary;   POST /progress  record an event

Personal memory & history
  GET/POST /memory                list / add memories      PATCH/DELETE /memory/{id}
  GET/PUT  /preferences           user name, memory on/off, history retention
  GET  /conversations             list   GET/DELETE /conversations/{id}

Setup & system (all local machine only; companion.REMOTE_ROUTES lists what a paired phone may use)
  GET  /system/diagnostics        hardware, Ollama, storage, versions, recommended profile
  GET  /setup/profiles            model profiles + disk check per profile
  POST /setup/profile             choose a profile (changes settings.json)
  POST /setup/models/pull         download a model (needs confirm=true and enough disk)
  GET  /setup/models/pull         download progress
  POST /setup/test                quick local inference test
  POST /setup/complete            mark first-run setup as done
  GET  /setup/plan                automatic setup plan (components, sizes, disk); downloads nothing
  POST /setup/auto  GET /setup/auto  POST /setup/auto/pause|cancel   automatic setup job (setup_manager.py)
  GET  /backup                    list backups;  POST /backup  create one
  GET  /backup/export             download a fresh backup zip
  POST /backup/restore            upload a backup zip; applied on next start
  POST /system/data-location      move user data to another folder (restart required)
  GET  /system/update-check       update check (signed manifest; same as POST /updates/check)
  GET  /updates  POST /updates/check|download|install  POST /updates/models/check|apply|remove-backup
                                  update manager (updates.py); install and model updates need confirm=true
  POST /system/shutdown           stop the app (desktop launcher only)
  POST /system/presence           8.13: a window is open/visible/hidden/closed (keeps the model ready / frees memory)
  GET  /privacy/firewall           9.0: AI Privacy Firewall status, destinations and recent decisions (no content)
  POST /router/check               9.0: would Auto routing send this online? (target, reason, privacy decision, usage)
  GET  /models/discover[/files]    9.0: read-only Hugging Face GGUF search + a repository's files with fit estimates
  POST /privacy/firewall/selftest  9.0: synthetic privacy checks on this computer
  GET  /knowledge/upload/jobs[/id] 8.13: progress of uploads indexed in the background (POST /knowledge/upload?background=true)

Live information (Real-Time Intelligence Engine, realtime.py; all local machine only)
  GET  /realtime/status           connector states (news, web, weather, fx, projects, tasks, system) and settings; never keys
  PUT  /realtime/settings         enabled, news, web_provider (ddgs|brave|tavily|none), weather, fx, place,
                                  web_timeout, web_results, search_consent, ddgs_backend
  POST /realtime/lookup           {q, refresh}: the same `live` structure /chat returns, without calling the model

Knowledge folder (M2)
  GET  /knowledge/status          watcher + index status     GET /knowledge/files  per-file status
  local only: PUT /knowledge/folder, POST /knowledge/watcher/{start,stop,pause,resume},
              POST /knowledge/rescan, /knowledge/retry, /knowledge/rebuild, /knowledge/rebuild/cleanup

Companion access (Mode B) and membership (dev.6, see membership.py)
  GET  /companion                 pairing status (open)      POST /companion/enable|disable (local only)
  POST /companion/redeem          phone redeems a single-use invitation (open, rate-limited)
  POST /companion/register        self-registration as a member, only in public mode (open, rate-limited)
  local only: GET /companion/admin, GET/POST /companion/invitations, POST /companion/invitations/{id}/revoke,
              GET /companion/members, POST /companion/members/{id}/revoke,
              POST /companion/registration-mode, POST /companion/lan-access

The PWA in ../frontend is served at "/".
Run:  uvicorn main:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import asyncio
import httpx
import logging
import tempfile
import re
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

import companion
import database as db
import document_indexer
import generators
import knowledge
import chart_files
import integrations
import running
import transcripts
import video_scenes
import local_file_service as lfs
import log_redaction
import membership
import memory_service as mem
import model_switch
import career_mcq
import news_center
import projects
import task_runner
import workflow_runner
import setup_manager
import updates
import system_service as system
from agent import run_agent
from config import get_settings
from generators import GenerationError
from folder_watcher import watcher
from version import APP_NAME, __version__

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log_redaction.install()                     # no tokens / secret query values in any log (F3)
log = logging.getLogger("abhify")
settings = get_settings()
STARTUP: dict = {}


# --------------------------------------------------------------------------- startup
def prepare_storage() -> dict:
    """Order matters: layout -> pending restore -> v1 data adoption -> schema migrations."""
    info: dict = {"data_root": str(lfs.ensure_layout())}
    info["restore"] = lfs.apply_pending_restore()
    info["legacy_migration"] = lfs.migrate_legacy_data()
    info["schema"] = db.migrate()
    info["legacy_companion_token_migrated"] = membership.migrate_legacy_token()   # dev.5 -> dev.6
    info["devices_adopted_for_key_expiry"] = membership.ensure_tables()          # 10.1: additive side table, no schema change
    info["purged_conversations"] = mem.purge_expired_history()
    try:                                            # 10.4 (R6): decrypted restore previews left by a stop mid-preview
        import backup_crypto
        info["stale_previews_removed"] = backup_crypto.cleanup_stale_previews()
    except Exception as e:                          # noqa: BLE001 - housekeeping never blocks the start
        log.warning("preview cleanup skipped: %s", type(e).__name__)
    _add_file_log()
    return info


def _add_file_log() -> None:
    from logging.handlers import RotatingFileHandler
    root_logger = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        return
    h = RotatingFileHandler(lfs.logs_dir() / "abhify.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root_logger.addHandler(h)
    log_redaction.install(h)


SHUTDOWN_HOOK: dict = {}       # the desktop launcher registers a callable here


@asynccontextmanager
async def lifespan(_: FastAPI):
    log_redaction.install()                 # again: uvicorn may have added handlers after import
    STARTUP.update(prepare_storage())
    try:
        knowledge.purge_trash()                     # 7.2.1: deleted uploads are kept 7 days, then removed
    except Exception as e:                          # noqa: BLE001 - never blocks startup
        log.warning("trash purge skipped: %s", type(e).__name__)
    try:
        import realtime
        realtime.ensure_consent_initialized()       # 9.3 B.1: a new install asks before searching; an upgrade keeps its behaviour
    except Exception as e:                          # noqa: BLE001 - never blocks startup (missing = today's behaviour)
        log.warning("search consent init skipped: %s", type(e).__name__)
    try:
        import consent
        consent.ensure_initialized()                # 7.3 M1: first start migrates the 7.2.1 settings (existing vs new install)
    except Exception as e:                          # noqa: BLE001 - never blocks startup (requests then deny or mirror 7.2.1)
        log.warning("consent init skipped: %s", type(e).__name__)
    # 10.4.0-dev.2 (P0): before anything opens Chroma (searches, the Knowledge watcher), so an old index that kept text
    # can be dropped and its files removed; a one-time cost at the first start after the upgrade. Never blocks start-up.
    await asyncio.to_thread(_semantic_index_cleanup, 1, 0.0, True)
    try:
        import integrity
        rep = await asyncio.to_thread(integrity.check)          # 9.6 dev.4: read-only report (System page); never repairs
        if not rep["ok"]:
            log.warning("integrity check: %d problem(s): %s", rep["problems"], ", ".join(i["name"] for i in rep["items"] if not i["ok"]))
    except Exception as e:                          # noqa: BLE001 - never blocks startup
        log.warning("integrity check skipped: %s", type(e).__name__)
    log.info("%s %s ready: data=%s schema=v%s models=%s", APP_NAME, __version__, STARTUP["data_root"],
             STARTUP["schema"]["to"], system.active_models())
    try:                                            # 10.2 (P5): server start-up time, process start -> ready (Performance Center)
        import time as _time
        import psutil
        STARTUP["ready_seconds"] = round(_time.time() - psutil.Process().create_time(), 2)
    except Exception:                               # noqa: BLE001 - only shown when known
        STARTUP["ready_seconds"] = None
    semantic_cleanup = asyncio.create_task(asyncio.to_thread(_semantic_index_cleanup))   # 10.4.0-dev.2 (P0): prune, in the background
    if lfs.load_settings()["knowledge"].get("watcher_enabled"):
        try:
            await asyncio.to_thread(_start_watcher)
        except Exception as e:                    # a bad folder setting must never stop the app
            log.warning("Knowledge watcher not started: %s", e)
    if (lfs.cache_dir() / "recovery-kit-reindex.json").exists():   # 10.4: a kit restore was applied at this start
        asyncio.get_running_loop().run_in_executor(None, _reindex_after_kit_restore)
    STARTUP["update_result"] = updates.record_startup()       # did an update we started finish?
    stop_updates = asyncio.Event()
    update_task = asyncio.create_task(updates.periodic(stop_updates))   # only checks if the owner enabled it
    import providers
    provider_check = asyncio.create_task(providers.check_all_on_start())  # 7.1: saved cloud providers only (model lists)
    import memory_saver
    stop_saver = asyncio.Event()
    saver_task = asyncio.create_task(memory_saver.watch(stop_saver))     # 8.13: free the models when no window is open
    try:
        import chat_files
        import wake_vosk
        wake_vosk.cleanup_at_start()                                  # 8.11: a Vosk removal that waited for a restart
        chat_files.purge()                                            # 8.11: chat files older than 24 hours
    except Exception:  # noqa: BLE001 - housekeeping never blocks the start
        log.info("8.11 start-up cleanup skipped")
    yield
    semantic_cleanup.cancel()
    provider_check.cancel()
    stop_saver.set(); saver_task.cancel()
    import wakeword
    wakeword.ENGINE.shutdown()                                      # 7.1.0-dev.2: the microphone is released when the app exits
    stop_updates.set(); update_task.cancel()
    watcher.stop()                 # clean shutdown of the observer + worker threads


def _semantic_index_cleanup(attempts: int = 3, wait_s: float = 20.0, purge_only: bool = False) -> None:
    """10.4.0-dev.2 (P0, deletion means deletion). At start (purge_only): an index made before 10.4.0-dev.2 kept the text
    of chats and memories, so it is dropped, its files removed and Chroma's file compacted (resumed after an interrupted
    start). Then, in the background: whatever was deleted or is no longer permitted leaves the index. A busy file is tried
    again a little later; the purge marker makes the next start finish it otherwise. Logs never contain any text."""
    import time as _time
    import semantic_search
    for n in range(attempts):
        try:
            if purge_only:
                semantic_search.purge_legacy()
            else:
                semantic_search.prune()
            return
        except Exception as e:                      # noqa: BLE001 - never blocks anything; tried again
            log.warning("semantic index cleanup %d/%d skipped: %s", n + 1, attempts, type(e).__name__)
            _time.sleep(wait_s)


def _prune_semantic_index() -> None:
    """10.4.0-dev.2 (P0): a permission or the memory switch was turned off: what may no longer be searched leaves the
    local semantic index now, not at the next search."""
    try:
        import semantic_search
        semantic_search.prune()
    except Exception as e:                          # noqa: BLE001 - the change itself is saved; start-up prunes again
        log.warning("semantic index prune skipped: %s", type(e).__name__)


def _reindex_after_kit_restore() -> None:
    """10.4 (D5): the kit leaves the search index out, so the Knowledge index is rebuilt from the restored documents
    (as Settings > Rebuild does, with the watcher paused). Semantic search rebuilds itself at the next search."""
    import recovery_kit

    def rebuild():
        if knowledge.REBUILD.get("status") == "running":
            raise RuntimeError("a rebuild is already running")
        was_running = watcher.running
        watcher.pause()
        try:
            r = knowledge.rebuild_index()
        finally:
            if was_running:
                watcher.resume()
                watcher.request_rescan()
        if r.get("status") == "failed":
            raise RuntimeError("rebuild failed")
    recovery_kit.reindex_after_restore(rebuild)


def _start_watcher() -> dict:
    folder = lfs.validate_knowledge_folder(lfs.knowledge_folder())
    return watcher.start(folder)


app = FastAPI(title=f"{APP_NAME} API", version=__version__, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


def local_only(request: Request) -> None:
    """Admin and system endpoints (they change data on disk, download GBs, or reveal paths, hardware and
    settings) are for the local machine only. Requests relayed by a tunnel/proxy (they arrive on
    127.0.0.1 with forwarding headers) count as remote."""
    if settings.allow_remote_admin or companion.is_local_request(request):
        return
    raise HTTPException(403, companion.LOCAL_ONLY_MESSAGE)


@app.middleware("http")
async def companion_guard(request: Request, call_next):
    """Mode B (phone -> this PC): remote API calls need companion access enabled AND a valid token.
    Static PWA files are always served so the app shell can load and explain what's missing."""
    cross = companion.cross_site_reason(request, settings.cors_origin_list)   # 7.1: CSRF / cross-origin guard
    if cross:
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": cross}, status_code=403)
    denied = companion.check(request, settings.allow_remote_admin)
    if denied:
        from fastapi.responses import JSONResponse
        wait = getattr(request.state, "retry_after", None)              # 10.1: per-device limits
        return JSONResponse({"detail": denied[1]}, status_code=denied[0], headers={"Retry-After": str(wait)} if wait else None)
    return await call_next(request)


_SEC_HEADERS: dict[str, str] = {}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """10.1 (D1): CSP and the other security headers on every response (pages, files, API answers and refusals).
    Registered after companion_guard, so it wraps it and also covers the guard's own refusals."""
    response = await call_next(request)
    if not _SEC_HEADERS:
        import web_headers
        _SEC_HEADERS.update(web_headers.headers_for(Path(__file__).resolve().parent.parent / "frontend"))
    for k, v in _SEC_HEADERS.items():
        response.headers.setdefault(k, v)
    return response


def _unavailable(e: Exception) -> HTTPException:
    """503 tells the PWA to fall back to cached / offline data. Paths are redacted (they contain the
    Windows user name) because these errors also reach paired phones."""
    log.warning("Upstream unavailable: %s", type(e).__name__)
    return HTTPException(status_code=503, detail=friendly_upstream(e))


def _model_failure(model: str | None, e: Exception) -> dict:
    """9.6 dev.4 (D4): the error for the chat, plus the model that worked last time when this one failed to load
    ({"message", "use_model"?}). Records the failure (model name and time) only when it was the model's own fault."""
    msg = str(_unavailable(e).detail)
    try:
        import model_health
        used = model or system.active_models()["llm"]
        if model_health.record_failure(used, e):
            good = model_health.offer(used)
            if good:
                return {"message": msg + model_health.offer_text(used), "use_model": good}
    except Exception:                                            # noqa: BLE001 - the original error is what matters
        log.info("model health not updated", exc_info=True)
    return {"message": msg}


def _fallback_model(model: str | None, failure: dict) -> str | None:
    """10.0 dev.5 (approved plan 2.6): the fallback chain. When a LOCAL model failed to load and another local model worked
    last time (model_health's offer), that model answers this one message; otherwise None (the error is shown, as before).
    Online models never stand in, and a model never stands in for itself."""
    fb = failure.get("use_model")
    if not fb or str(fb).startswith("@") or str(model or "").startswith("@") or fb == (model or system.active_models()["llm"]):
        return None
    return fb


def _fallback_notice(model: str | None, fb: str) -> str:
    return (f"{model or system.active_models()['llm']} couldn't load, so {fb} (the model that worked last time on this computer) "
            "answered this message. The conversation keeps its model; choose another one in the model picker if this happens again.")


def friendly_upstream(e: Exception) -> str:
    """8.13: Ollama's raw errors ("All connection attempts failed", "dial tcp 127.0.0.1:4146 … connectex") as a sentence that
    says what to do. Anything else keeps its own (redacted) message. Pure (tested)."""
    raw = str(e) or type(e).__name__
    low = raw.lower()
    if "all connection attempts failed" in low or type(e).__name__ in ("ConnectError", "ConnectTimeout") or "connection refused" in low:
        return "Ollama isn't reachable. Start Ollama (or restart Abhify.AI) and try again."
    if "dial tcp" in low or "connectex" in low or "/tokenize" in low or "llama runner" in low or "runner process" in low:
        return ("Ollama's model process stopped while working (it may have run out of memory). Try again; for a very large file, "
                "split it into smaller files, or choose a smaller model.")
    if type(e).__name__ in ("ReadTimeout", "TimeoutException") or "timed out" in low:
        return "Ollama took too long to answer. Try again, or choose a smaller model."
    return companion.redact_text(raw)


def _public_docs(request: Request, docs: list[dict]) -> list[dict]:
    """Document rows for a remote (paired phone) caller: no absolute paths, no path-bearing errors."""
    if not companion.is_remote(request):
        return docs
    return [{**{k: v for k, v in d.items() if k != "path_key"}, "error": companion.redact_text(d.get("error"))}
            for d in docs]


# --------------------------------------------------------------------------- schemas
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    thread_id: str | None = Field(None, max_length=64, description="Conversation id; omit to start a new one")
    model: str | None = Field(None, max_length=200, description="Installed Ollama chat model for this turn; omit for the default")
    local_only: bool = Field(False, description="9.0: the owner declined online routing for this message")
    online_ok: bool = Field(False, description="9.0: the owner approved sending this message online (Ask before sending online)")
    search_ok: bool = Field(False, description="9.3 B.1: the owner confirmed online lookups for this message (Search: Ask every time)")
    search_local: bool = Field(False, description="9.3 B.1: the owner chose to answer this message without online lookups")
    project_id: str | None = Field(None, max_length=40, description="Project whose context (instructions, documents) this chat uses")
    focus: str = Field("auto", pattern="^(auto|general|coding|learning|career|research|quick|deep|planning|creative)$",
                       description="Answer focus / interaction mode; auto detects coding, learning, career or research per message (same rules "
                                   "as Android). A chosen mode (quick, deep, planning, creative, ...) also sets the history window, context "
                                   "rules and sampling options; it never changes the model")
    regenerate: bool = Field(False, description="Answer the thread's last question again; the new answer replaces the previous one in history")
    refresh_live: bool = Field(False, description="Fetch live information again instead of using the live cache (Refresh on an answer)")
    files: list[str] = Field(default_factory=list, max_length=5, description="8.11: ids of files attached in Chat (POST /chat/files); read by local models only")
    media_kind: Literal["transcript", "image"] | None = Field(None, description="10.4.0-dev.2 (H3): the message contains text from one of your "
                                                                             "transcripts or images (Ask in chat): private, never sent online")


class DefaultModelRequest(BaseModel):
    model: str = Field(..., min_length=1, max_length=200)


class QuestionRequest(BaseModel):
    category: str = "all"
    difficulty: Literal["easy", "medium", "hard"] | None = None
    count: int = Field(3, ge=1, le=10)
    user_id: str | None = None
    exclude: list[str] = Field(default_factory=list)


class MCQRequest(BaseModel):
    category: str = "all"
    count: int = Field(5, ge=1, le=10)
    user_id: str | None = None
    exclude: list[str] = Field(default_factory=list)


class ProgressEvent(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=64)
    kind: Literal["mcq", "interview_view", "chat"]
    category: str | None = None
    correct: bool | None = None
    item: str | None = None


class MemoryIn(BaseModel):
    content: str = Field(..., min_length=1, max_length=500)
    category: str = "general"
    pinned: bool = False


class MemoryPatch(BaseModel):
    content: str | None = Field(None, min_length=1, max_length=500)
    category: str | None = None
    pinned: bool | None = None
    purpose: str | None = Field(None, max_length=200)          # 7.3.3: why it is kept
    keep_days: int | None = Field(None, ge=0, le=36500)         # 7.3.3: None = unchanged, 0 = keep forever, N = N days


class MemoryKeepIn(BaseModel):
    key: str = Field(..., min_length=3, max_length=200)          # 9.6 dev.3: a review finding the user chose to keep


class PrefsIn(BaseModel):
    user_name: str | None = Field(None, max_length=40)
    assistant_name: str | None = Field(None, max_length=64)        # 7.1.0-dev.2: validated by identity.validate

    voice_profile: dict | None = None                              # 7.1.0-dev.2: read-aloud voice profile (validated below)

    @field_validator("voice_profile")
    @classmethod
    def _voice_profile(cls, v):
        if v is None:
            return v
        allowed = {"style": str, "voiceURI": str, "lang": str, "rate": (int, float), "pitch": (int, float), "volume": (int, float)}
        out = {}
        for k, val in v.items():
            if k not in allowed or not isinstance(val, allowed[k]) or (isinstance(val, str) and len(val) > 200):
                raise ValueError(f"Invalid voice setting: {k}")
            out[k] = val if isinstance(val, str) else max(0.0, min(2.0, float(val)))
        return out

    @field_validator("assistant_name")
    @classmethod
    def _assistant_name(cls, v):
        if v is None:
            return v
        import identity
        return identity.validate(v)
    memory_enabled: bool | None = None
    save_history: bool | None = None
    history_retention_days: int | None = Field(None, ge=0, le=3650)
    answer_detail: Literal["auto", "concise", "detailed"] | None = None
    answer_depth: Literal["auto", "beginner", "intermediate", "expert"] | None = None
    answer_style: Literal["auto", "direct", "steps", "examples"] | None = None
    # letters, spaces and hyphens only, so the field can't carry instructions into the prompt
    answer_language: str | None = Field(None, max_length=30, pattern=r"^(?:|[^\W\d_][^\W\d_ -]*(?:[ -][^\W\d_]+)*)$")
    persona: Literal["assistant", "friend"] | None = None          # 8.9 Friend mode
    adaptive_model: bool | None = None                             # 8.8 (off by default)
    adaptive_context: bool | None = None                           # 8.8 (off by default)
    online_fallback: bool | None = None                            # 8.9 (off by default)
    earlier_chats_context: bool | None = None                      # 9.6 dev.2 (D2, on by default)
    memory_unused_review_days: int | None = Field(None, ge=0, le=3650)   # 9.6 dev.3: 0 = off


class ProfileIn(BaseModel):
    profile: Literal["minimal", "balanced", "quality"]


class PullIn(BaseModel):
    model: str = Field(..., min_length=1, max_length=200, pattern=r"^[A-Za-z0-9._:\-/]+$")
    confirm: bool = False


class LocationIn(BaseModel):
    path: str = Field(..., min_length=3, max_length=400)


class FolderIn(BaseModel):
    path: str = Field(..., min_length=3, max_length=400)


class ConfirmIn(BaseModel):
    confirm: bool = False


# --------------------------------------------------------------------------- health
@app.get("/ping")
def ping():
    """Instant liveness + identity check (no Ollama or network probes). Used by the desktop launcher."""
    return {"app": APP_NAME, "version": __version__}


@app.get("/health")
async def health(request: Request):
    st = await system.ollama_status()
    names = [m["name"] for m in st["models"]]
    models = system.active_models()
    return companion.health_view({
        "app": APP_NAME, "version": __version__, "schema_version": db.SCHEMA_VERSION,
        "status": "ok" if st["reachable"] else "degraded",
        "ollama": st["reachable"],
        "llm_model": models["llm"], "llm_ready": system.model_installed(models["llm"], names),
        "embed_model": models["embed"], "embed_ready": system.model_installed(models["embed"], names),
        "internet": await asyncio.to_thread(system.internet_available),
        "setup_completed": lfs.load_settings().get("setup_completed", False),
        "knowledge_chunks": await asyncio.to_thread(knowledge.count) if st["reachable"] else None,
    }, request)


# --------------------------------------------------------------------------- chat
async def _chat_model(req: "ChatRequest") -> tuple[str | None, str | None]:
    """7.0: the model for this turn, one source of truth: the model sent with the message (the page's picker), else the
    model stored for the conversation, else None (= the global default). (model, notice). Never substitutes another model:
    an explicit choice that isn't installed is an error; a stored one that was removed falls back to the default, said so."""
    import providers
    if req.model and providers.is_cloud(req.model.strip()):                 # 7.1: a cloud model the owner picked
        try:
            return providers.resolve(req.model.strip()), None
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    if req.model:
        try:
            return await system.resolve_chat_model(req.model.strip()), None
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except ConnectionError as e:
            raise _unavailable(e)
    stored = mem.conversation_model(req.thread_id)
    if stored and providers.is_cloud(stored):
        try:
            return providers.resolve(stored), None
        except ValueError as e:
            mem.set_conversation_model(req.thread_id, None)
            return None, f"{e} The default local model answered instead (nothing was sent to the cloud)."
    if not stored:
        import intelligence                                                 # 7.1: opt-in Auto router (off by default)
        routed, why = (None, None) if req.local_only or getattr(req, "media_kind", None) else providers.route(req.message, intelligence.detect(req.message, req.focus))
        if routed and providers.router_settings().get("ask") and not req.online_ok:
            routed = None                                                     # 9.0: never sent online without the owner's OK
        if routed and not req.online_ok and _research_turn(req.message, req.focus):
            routed = None                         # 9.3 B.1: research (web results) is written on this computer unless you said OK
        if routed:
            return routed, f"Auto routing: {providers.label(routed)} answered this {why}."
        return None, None
    try:
        return await system.resolve_chat_model(stored), None
    except ValueError:
        mem.set_conversation_model(req.thread_id, None)
        return None, f"This conversation's model {stored} is no longer installed, so the default model answered."
    except ConnectionError as e:
        raise _unavailable(e)


def _research_turn(message: str, focus: str = "auto") -> bool:
    """9.3 B.1: would this message look things up online (web, news, weather, rates)? Then Auto routing / online fallback never
    move its answer to a cloud model without the owner's OK: research is written by the local model by default."""
    import realtime
    try:
        return any(c in realtime.EXTERNAL for c in realtime.resolve(message, focus or "auto"))
    except Exception:                                                     # noqa: BLE001 - when unsure: treat as research
        return True


def _search_answer(req: "ChatRequest") -> str | None:
    if getattr(req, "media_kind", None):                                        # 10.4.0-dev.2 (H3): transcript / image text is never searched online
        return "media"
    return "ok" if req.search_ok else "declined" if req.search_local else None


def _route_command(done: dict | None, req: "ChatRequest") -> tuple[dict | None, "ChatRequest", dict | None]:
    """8.11: "use Groq for this question: …" (answered once by that model) and "switch to Groq and explain …" (switched, then
    answered): the chat continues with the rest of the message on the model the runtime confirmed. Returns (done, req, route)."""
    if not done or not (done.get("once") or done.get("then")):
        return done, req, None
    route = {"once": bool(done.get("once")), "label": done.get("label"), "command": done.get("model_command")}
    model = done.get("once") or (done.get("model_command") or {}).get("model")
    return None, req.model_copy(update={"message": done.get("message") or done["then"], "model": model, "thread_id": done["conversation_id"]}), route


def _chat_files(req: "ChatRequest", model: str | None) -> list[str]:
    """8.11: the attached files this turn may read. Attached files stay on this computer: with an online model the chat stops
    and says so (nothing is sent)."""
    import chat_files
    ids = chat_files.claim(req.files, req.thread_id)
    if req.files and not ids:
        raise HTTPException(status_code=400, detail="The attached files are no longer available (they are kept for 24 hours). Attach them again.")
    if ids and (model or "").startswith("@"):
        raise HTTPException(status_code=400, detail="Attached files are read only by the model on this computer and are never sent online. "
                                                    "Switch this chat to a local model (say 'switch to my local model'), or remove the files.")
    return ids


def _remember_model(cid: str | None, req: "ChatRequest", model: str | None) -> None:
    """The model picked in the chat is remembered for that conversation (switching conversations restores it)."""
    if cid and req.model and model:
        mem.set_conversation_model(cid, model)


@app.post("/chat")
async def chat(req: ChatRequest, request: Request):
    guest = companion.role_of(request) == "member"           # members never touch the owner's data
    import realtime
    realtime.CONSENT.set(_search_answer(req))                 # 9.3 B.1: this message's answer to "Ask every time"
    route = None                                              # 8.11: set by a one-question / switch-then-answer command
    if not guest:                                             # 7.0: "switch the model to …" is done by the app, not the model
        done = await model_switch.handle(req.message.strip(), req.thread_id, req.model, save=db.get_prefs().get("save_history", True))
        done, req, route = _route_command(done, req)              # 8.11: one-question / switch-then-answer
        if done:
            return {**done, "thread_id": done["conversation_id"]}
        import identity
        who = identity.handle(req.message.strip(), req.thread_id, save=db.get_prefs().get("save_history", True))
        if who:                                               # 7.1.0-dev.2: identity questions answered by the app
            return {**who, "thread_id": who["conversation_id"]}
    model, notice = (None, None) if guest else await _chat_model(req)     # dev.8 / 7.0: checked, never swapped
    import chat_files
    file_ids = [] if guest else _chat_files(req, model)                 # 8.11: files attached in Chat
    chat_files.FILES_TURN.set(file_ids)
    import agent as _agent
    _agent.MEDIA_TURN.set(req.media_kind)                               # 10.4.0-dev.2 (H3): private media text stays local
    if not (model or "").startswith("@"):                              # 7.1: cloud models don't occupy Ollama
        await system.note_chat_model(model or system.active_models()["llm"])   # release the previous chat model
    extra = {**({"project_id": req.project_id} if req.project_id and not guest else {}),
             **({"focus": req.focus} if req.focus != "auto" and not guest else {}),         # default: the call is unchanged
             **({"regenerate": True} if req.regenerate and req.thread_id and not guest else {}),
             **({"refresh_live": True} if req.refresh_live else {})}                                # default: the call is unchanged
    try:
        result = await (run_agent(req.message.strip(), None, guest=True, **({"refresh_live": True} if req.refresh_live else {})) if guest
                        else run_agent(req.message.strip(), req.thread_id, model=model, **extra) if model
                        else run_agent(req.message.strip(), req.thread_id, **extra))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        import insights
        insights.note_provider_failure("chat", e)                 # 5.6: a count only (no content)
        if not guest:                                             # 9.6 dev.4 (D4): name the model that worked last time
            f = _model_failure(model, e)
            fb = _fallback_model(model, f)                        # 10.0 dev.5: the fallback chain: the last good local model answers once
            if fb:
                try:
                    result = await run_agent(req.message.strip(), req.thread_id, model=fb, **extra)
                except Exception:                                 # noqa: BLE001 - the original error is the one to show
                    raise HTTPException(status_code=503, detail=f["message"])
                return {**result, "thread_id": result["conversation_id"], "model_notice": _fallback_notice(model, fb)}
            if f.get("use_model"):
                raise HTTPException(status_code=503, detail=f["message"])
        raise _unavailable(e)
    if file_ids:
        chat_files.bind(file_ids, result["conversation_id"])
    if not guest and not (route and route["once"]):              # 8.11: a one-question model is never remembered
        _remember_model(result["conversation_id"], req, model)
    if route and route["once"]:
        notice = f"{route['label']} answered this question only; the conversation keeps its model."
    return {**result, "thread_id": result["conversation_id"], **({"model_notice": notice} if notice else {}),
            **({"model_switch": route["command"]} if route and route.get("command") else {})}


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest, request: Request):
    """The same chat as /chat, streamed as newline-delimited JSON: {"type":"token","text"} … then {"type":"done", …}.
    The answer appears while it is written instead of after it. Errors arrive as {"type":"error","message"}."""
    if companion.role_of(request) == "member":
        raise HTTPException(status_code=403, detail="Guests use /chat.")
    import json as _json
    done = await model_switch.handle(req.message.strip(), req.thread_id, req.model, save=db.get_prefs().get("save_history", True))
    done, req, route = _route_command(done, req)              # 8.11: one-question / switch-then-answer
    if done:                                                  # 7.0: a model command, carried out by the app (no model call)
        async def command_events():
            yield _json.dumps({"type": "model_command", **(done["model_command"] or {})}, ensure_ascii=False) + "\n"
            yield _json.dumps({"type": "token", "text": done["answer"]}, ensure_ascii=False) + "\n"
            yield _json.dumps({"type": "done", **done, "thread_id": done["conversation_id"]}, ensure_ascii=False) + "\n"
        return StreamingResponse(command_events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    import identity
    who = identity.handle(req.message.strip(), req.thread_id, save=db.get_prefs().get("save_history", True))
    if who:                                                   # 7.1.0-dev.2: "what is your name?" answered by the app
        async def identity_events():
            yield _json.dumps({"type": "token", "text": who["answer"]}, ensure_ascii=False) + "\n"
            yield _json.dumps({"type": "done", **who, "thread_id": who["conversation_id"]}, ensure_ascii=False) + "\n"
        return StreamingResponse(identity_events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    model, notice = await _chat_model(req)
    import chat_files
    file_ids = _chat_files(req, model)                        # 8.11: files attached in Chat
    if req.project_id and not projects.get(req.project_id):
        raise HTTPException(status_code=400, detail="That project doesn't exist any more.")
    if not (model or "").startswith("@"):                              # 7.1: cloud models don't occupy Ollama
        await system.note_chat_model(model or system.active_models()["llm"])
    from agent import stream_agent

    import realtime
    search_answer = _search_answer(req)

    async def events():
        realtime.CONSENT.set(search_answer)                    # 9.3 B.1: this message's answer to "Ask every time"
        import agent as _agent
        _agent.MEDIA_TURN.set(req.media_kind)                  # 10.4.0-dev.2 (H3): private media text stays local
        if route and route.get("command"):                     # 8.11: "switch to Groq and …": the page follows the switch first
            yield _json.dumps({"type": "model_command", **route["command"]}, ensure_ascii=False) + "\n"
        chat_files.FILES_TURN.set(file_ids)
        started = False                                        # 10.0 dev.5: a fallback only before any text was shown
        try:
            async for ev in stream_agent(req.message.strip(), req.thread_id, model=model, project_id=req.project_id,
                                         **({"focus": req.focus} if req.focus != "auto" else {}),    # default: the call is unchanged
                                         **({"regenerate": True} if req.regenerate and req.thread_id else {}),
                                         **({"refresh_live": True} if req.refresh_live else {})):
                if ev["type"] == "done":
                    ev["thread_id"] = ev["conversation_id"]
                    if file_ids:
                        chat_files.bind(file_ids, ev["conversation_id"])
                    if not (route and route["once"]):              # 8.11: a one-question model is never remembered
                        _remember_model(ev["conversation_id"], req, model)
                    if route and route["once"]:
                        ev["model_notice"] = f"{route['label']} answered this question only; the conversation keeps its model."
                    elif notice:
                        ev["model_notice"] = notice
                if ev["type"] == "token":
                    started = True
                yield _json.dumps(ev, ensure_ascii=False) + "\n"
        except Exception as e:                                              # noqa: BLE001 - reported to the page, not hidden
            log.warning("Streamed chat failed: %s", type(e).__name__)
            import insights
            insights.note_provider_failure("chat_stream", e)            # 5.6: a count only (no content)
            f = _model_failure(model, e)
            fb = None if started else _fallback_model(model, f)        # 10.0 dev.5: the fallback chain (the conversation keeps its model)
            if fb:
                try:
                    async for ev in stream_agent(req.message.strip(), req.thread_id, model=fb, project_id=req.project_id,
                                                 **({"focus": req.focus} if req.focus != "auto" else {}),
                                                 **({"refresh_live": True} if req.refresh_live else {})):
                        if ev["type"] == "done":
                            ev["thread_id"] = ev["conversation_id"]
                            ev["model_notice"] = _fallback_notice(model, fb)
                            if file_ids:
                                chat_files.bind(file_ids, ev["conversation_id"])
                        yield _json.dumps(ev, ensure_ascii=False) + "\n"
                    return
                except Exception:                                     # noqa: BLE001 - the original error is the one to show
                    pass
            yield _json.dumps({"type": "error", **f}) + "\n"     # 9.6 dev.4: + the model that worked last time
    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


class WarmIn(BaseModel):
    model: str | None = Field(None, max_length=200)
    whisper: bool = False


@app.post("/chat/warm")
async def chat_warm(req: WarmIn, request: Request):
    """Called when the microphone starts: loads the chat model that will answer (the chosen one, never another) and, for
    Private voice mode, Whisper, while the user is still speaking. Generates nothing and changes no setting."""
    if companion.role_of(request) == "member":
        return {"warmed": False}
    model = req.model
    if model:
        try:
            model = await system.resolve_chat_model(model.strip())
        except (ValueError, ConnectionError):
            return {"warmed": False}
    model = model or system.active_models()["llm"]
    await system.note_chat_model(model)                                    # the one-chat-model rule still holds
    tasks = [system.preload_model(model)]
    if req.whisper:
        from transcribe import _load
        tasks.append(asyncio.to_thread(_load))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return {"warmed": not isinstance(results[0], Exception), "model": model}


# --------------------------------------------------------------------------- live information (Real-Time Intelligence Engine)
class RealtimeSettingsIn(BaseModel):
    enabled: bool | None = None
    news: bool | None = None
    web_provider: Literal["ddgs", "brave", "tavily", "none"] | None = None
    search_consent: Literal["local_only", "ask", "auto"] | None = None          # 9.3 B.1
    ddgs_backend: Literal["auto", "duckduckgo"] | None = None                   # 9.3 B.1
    weather: bool | None = None
    fx: bool | None = None
    place: str | None = Field(None, max_length=80)
    # 9.3 Phase B: web search time limit and number of results
    web_timeout: int | None = Field(None, ge=0, le=20)        # 0 = the default
    web_results: int | None = Field(None, ge=1, le=10)


class SearchCheckIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    focus: str = Field("auto", max_length=20)


class RealtimeLookupIn(BaseModel):
    q: str = Field(..., min_length=1, max_length=1000)
    refresh: bool = False
    focus: str = Field("auto", pattern="^(auto|general|coding|learning|career|research|quick|deep|planning|creative)$")


@app.get("/realtime/status", dependencies=[Depends(local_only)])
async def realtime_status():
    """Each live connector's state (ready / off / needs_key / offline / error) and why, and the settings. Never a key."""
    import realtime
    return await realtime.status()


@app.put("/realtime/settings", dependencies=[Depends(local_only)])
async def realtime_settings(req: RealtimeSettingsIn):
    import realtime
    try:
        realtime.save_settings(req.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return await realtime.status()


@app.post("/search/check", dependencies=[Depends(local_only)])
async def search_check(req: SearchCheckIn):
    """9.3 B.1: what this message WOULD look up online (services and exact words), the search setting, and whether the Privacy
    Firewall keeps it local. Looks nothing up. The page asks the owner first when the setting is "Ask every time"."""
    import realtime
    return realtime.plan_check(req.message, req.focus)


@app.post("/realtime/lookup", dependencies=[Depends(local_only)])
async def realtime_lookup(req: RealtimeLookupIn):
    """What a chat question would retrieve (resolve + connectors), without calling the model: {needed, state, sources, notes}."""
    import realtime
    return realtime.public(await realtime.lookup(req.q.strip(), req.focus, refresh=req.refresh))


# --------------------------------------------------------------------------- performance (dev.8)
@app.get("/system/performance", dependencies=[Depends(local_only)])
async def system_performance():
    """One real sample: CPU, RAM, NVIDIA GPU/VRAM, models loaded in Ollama, speed of the last answer."""
    return await system.performance()


# --------------------------------------------------------------------------- chat models (dev.8)
@app.get("/models", dependencies=[Depends(local_only)])
async def list_chat_models(fresh: bool = False):
    """Chat models installed in Ollama and the default for new chats (for the chat's model picker); 7.1: plus the selected
    model of each connected cloud provider ("cloud": [...], ids "@provider:model")."""
    import providers
    if fresh:
        system.invalidate_models()
    return {**(await system.chat_models_fast()), "cloud": providers.cloud_models()}   # 8.13: from memory, refreshed behind


# --------------------------------------------------------------------------- 7.1: cloud AI providers (this computer only)
class ProviderKeyIn(BaseModel):
    key: str = Field(..., max_length=512)


class ProviderUpdateIn(BaseModel):
    enabled: bool | None = None
    model: str | None = Field(None, max_length=200)
    allow_charged: bool | None = None
    consent: bool | None = None


class CustomProviderIn(BaseModel):
    base_url: str = Field(..., max_length=300)
    name: str | None = Field(None, max_length=40)
    key: str | None = Field(None, max_length=512)


class RouterIn(BaseModel):
    auto: bool | None = None
    coding: str | None = Field(None, max_length=250)
    complex: str | None = Field(None, max_length=250)
    ask: bool | None = None                                        # 9.0 Hybrid router
    daily_limit: int | None = Field(None, ge=0, le=10000)
    or_search: bool | None = None
    or_search_cost_ok: bool | None = None
    failover: bool | None = None


class RouterCheckIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    focus: str = "auto"
    thread_id: str | None = Field(None, max_length=64)


def _provider_call(fn):
    import providers
    try:
        return fn()
    except (providers.ProviderError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/providers", dependencies=[Depends(local_only)])
async def providers_status():
    """Cloud providers: state, masked key, models, router and the privacy rules. Keys are never returned."""
    import providers
    return providers.all_status()


@app.put("/providers/custom/endpoint", dependencies=[Depends(local_only)])
async def providers_custom(req: CustomProviderIn):
    """A custom OpenAI-compatible endpoint (https, or a server on this computer); tested before it is saved."""
    import providers
    try:
        return await providers.set_custom(req.base_url, req.name, req.key)
    except (providers.ProviderError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.put("/providers/router", dependencies=[Depends(local_only)])
async def providers_router(req: RouterIn):
    import providers
    return _provider_call(lambda: providers.save_router(req.auto, req.coding, req.complex, req.ask, req.daily_limit, req.or_search, req.or_search_cost_ok, req.failover))


@app.get("/models/discover", dependencies=[Depends(local_only)])
async def models_discover(q: str):
    """9.0 Model Hub: read-only search of Hugging Face's public GGUF models (community; not verified by Abhify). Downloads
    nothing. The search words pass the AI Privacy Firewall."""
    import model_discovery
    import privacy_firewall as pf
    try:
        return {"results": await model_discovery.search(q), "trust": "community: not verified by Abhify"}
    except pf.PrivacyBlocked as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except httpx.HTTPError as e:
        raise HTTPException(503, f"Hugging Face couldn't be reached ({type(e).__name__}).")


@app.get("/models/discover/files", dependencies=[Depends(local_only)])
async def models_discover_files(repo: str):
    """9.0 Model Hub: a repository's GGUF files with size, SHA-256 and whether each fits this computer (estimate)."""
    import model_discovery
    import privacy_firewall as pf
    try:
        return {"repo": repo, "files": await model_discovery.files(repo, await system.diagnostics())}
    except pf.PrivacyBlocked as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except httpx.HTTPError as e:
        raise HTTPException(503, f"Hugging Face couldn't be reached ({type(e).__name__}).")


@app.post("/router/check", dependencies=[Depends(local_only)])
def router_check(req: RouterCheckIn):
    """9.0: would Auto routing send this message online? Then the page asks first ("Ask before sending online"). Returns the
    target, the reason, the privacy decision and today's usage; sends nothing."""
    import intelligence
    import privacy_firewall as pf
    import providers
    if req.thread_id and mem.conversation_model(req.thread_id):
        return {"route": None}
    target, why = providers.route(req.message, intelligence.detect(req.message, req.focus))
    r = providers.router_settings()
    d = pf.decide([pf.ContextItem("user_message", req.message)], pf.private_terms())
    return {"route": target, "why": why, "label": providers.label(target) if target else None, "ask": r["ask"],
            "privacy": d.to_dict(), "usage": pf.usage(), "sent": "only this message (no earlier messages, memories or documents)"}


@app.put("/providers/{pid}/key", dependencies=[Depends(local_only)])
async def providers_key(pid: str, req: ProviderKeyIn):
    """Tests the key with the provider (its model list: free) and saves it, encrypted, only if it works."""
    import providers
    try:
        return await providers.save_key(pid, req.key)
    except providers.ProviderError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/providers/{pid}/test", dependencies=[Depends(local_only)])
async def providers_test(pid: str):
    import providers
    try:
        return await providers.test(pid)
    except providers.ProviderError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.put("/providers/{pid}", dependencies=[Depends(local_only)])
async def providers_update(pid: str, req: ProviderUpdateIn):
    import providers
    return _provider_call(lambda: providers.update(pid, req.enabled, req.model, req.allow_charged, req.consent))


@app.delete("/providers/{pid}", dependencies=[Depends(local_only)])
async def providers_remove(pid: str):
    """Deletes the provider's key and settings."""
    import providers
    _provider_call(lambda: providers.remove(pid))
    return providers.all_status()


@app.put("/models/default", dependencies=[Depends(local_only)])
async def set_default_model(req: DefaultModelRequest):
    try:
        return await system.set_default_chat_model(req.model.strip())
    except PermissionError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ConnectionError as e:
        raise _unavailable(e)


# --------------------------------------------------------------------------- content
@app.get("/news")
async def news(limit: int = 8, refresh: bool = False):
    try:
        items = await generators.get_news(limit=min(max(limit, 1), 15), refresh=refresh)
    except GenerationError as e:
        raise _unavailable(e)
    return {"items": items, "generated": True, "updated_at": generators.news_cache_time()}


# --------------------------------------------------------------------------- AI Task Runner (dev.8)
class WorkflowCreate(BaseModel):              # 9.7 Agent Workspace
    request: str = Field(..., min_length=3, max_length=2000)
    agent: str | None = Field(None, max_length=40)
    source_text: str = Field("", max_length=20_000)
    source_label: str = Field("", max_length=120)
    model: str | None = Field(None, max_length=200)
    use_ai_plan: bool = True


class WorkflowApproveIn(BaseModel):
    approved: bool


class TaskCreate(BaseModel):
    template: Literal["summary", "study", "quiz", "news", "custom"]
    request: str = Field("", max_length=1000)
    source: dict
    model: str | None = Field(None, max_length=200)
    options: dict | None = None                 # quiz: {"count": 3|5|10, "difficulty": "mixed"|"easy"|"hard"}
    project_id: str | None = Field(None, max_length=40)


class TaskSave(BaseModel):
    step: str = Field(..., max_length=30)
    confirm: bool = False


@app.get("/tasks/templates", dependencies=[Depends(local_only)])
def task_templates():
    return {"templates": [{"id": k, "title": v["title"], "sources": v["sources"], "steps": [t for _, t, _ in v["steps"]]}
                          for k, v in task_runner.TEMPLATES.items()]}


@app.get("/tasks/sources", dependencies=[Depends(local_only)])
async def task_sources():
    docs = await asyncio.to_thread(knowledge.list_sources)
    cats = [{"id": c["id"], "label": c["label"]} for c in news_center.catalog()["categories"]]
    prj = [{"id": p["id"], "name": p["name"], "documents": len(p["documents"])} for p in projects.list_projects(include_archived=False)]
    return {"documents": docs, "news_categories": cats, "projects": prj}


# --------------------------------------------------------------------------- career MCQ practice (career milestone)
class CareerMcqIn(BaseModel):
    mode: Literal["document", "topic", "mixed"] = "topic"
    topic: str = Field("", max_length=120)
    document: str | None = Field(None, max_length=300)
    level: str = Field("junior", max_length=20)
    difficulty: str = Field("medium", max_length=10)
    count: int = 3
    model: str | None = Field(None, max_length=200)
    avoid: list[str] = Field(default_factory=list, max_length=40)


class CareerAnswerIn(BaseModel):
    key: str = Field(..., max_length=40)
    topic: str = Field("", max_length=80)
    difficulty: str = Field("medium", max_length=10)
    scope: str = Field("", max_length=120)
    correct: bool


@app.post("/career/mcq", dependencies=[Depends(local_only)])
async def career_mcq_batch(req: CareerMcqIn):
    """One validated batch of personalised MCQs (resume/document, topic or both). Ask again for more: nothing repeats.
    10.4.0-dev.2: like Study, written by a model on this computer (a résumé is personal): an online model choice uses the
    local default instead (it used to fail with "not installed")."""
    model = await _study_model(req.model)
    try:
        return await career_mcq.generate(req.mode, req.topic, req.document, req.level, req.difficulty, req.count, model, [a[:200] for a in req.avoid])
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise _unavailable(e)


@app.post("/career/mcq/answer", dependencies=[Depends(local_only)])
def career_mcq_answer(req: CareerAnswerIn):
    return career_mcq.record_answer(req.key, req.topic, req.difficulty, req.scope, req.correct)


@app.get("/career/mcq/stats", dependencies=[Depends(local_only)])
def career_mcq_stats(scope: str | None = None):
    return career_mcq.stats(scope)


# --------------------------------------------------------------------------- Study 7.2: courses, unlimited MCQs, prep plan, STAR, readiness
import study  # noqa: E402


async def _study_model(name: str | None) -> str | None:
    """Study uses local Ollama models only: a cloud chat model choice falls back to the local default (nothing is sent online).
    10.4.0-dev.2 (H2): so does an Ollama cloud model or an Ollama on another computer."""
    import ollama_location
    import providers
    if not name or providers.is_cloud(name) or not ollama_location.on_this_pc(name):
        return None
    try:
        return await system.resolve_chat_model(name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except ConnectionError as e:
        raise _unavailable(e)


def _study_err(e: Exception) -> HTTPException:
    if isinstance(e, (study.StudyError, ValueError)):
        msg = str(e)
        return HTTPException(503 if "isn't available" in msg else 400, msg)
    return _unavailable(e)


class StudyCourseIn(BaseModel):
    track: str | None = Field(None, max_length=20)
    topic: str | None = Field(None, max_length=120)
    model: str | None = Field(None, max_length=200)


class StudyLessonIn(BaseModel):
    course_id: str = Field(..., max_length=40)
    lesson_id: str = Field(..., max_length=40)
    refresh: bool = False
    model: str | None = Field(None, max_length=200)


class StudyDoneIn(BaseModel):
    course_id: str = Field(..., max_length=40)
    lesson_id: str = Field(..., max_length=40)
    done: bool = True


class StudyMcqIn(BaseModel):
    course_id: str = Field(..., max_length=40)
    round: int = Field(0, ge=0, le=100000)
    level: str = Field("junior", max_length=20)
    difficulty: str = Field("medium", max_length=10)
    count: int = 5
    model: str | None = Field(None, max_length=200)
    avoid: list[str] = Field(default_factory=list, max_length=60)
    module_id: str | None = Field(None, max_length=40)
    weak: bool = False


class StudyAnswerIn(BaseModel):
    skill: str = Field(..., max_length=80)
    question: dict = Field(default_factory=dict)
    correct: bool
    course_id: str | None = Field(None, max_length=40)
    module_id: str | None = Field(None, max_length=40)


class StudyPrefsIn(BaseModel):
    target: str = Field(..., max_length=80)
    level: str = Field(..., max_length=80)
    minutes: int = Field(60, ge=15, le=240)


class StudyTimeIn(BaseModel):
    seconds: int = Field(..., ge=0, le=600)


class StudyCardGradeIn(BaseModel):
    remembered: bool | None = None                        # the two-button answer (before 9.8)
    grade: str | None = Field(None, pattern="^(again|hard|good|easy)$")   # 9.8: Again / Hard / Good / Easy


class StudyReminderIn(BaseModel):
    on: bool


class StudyStepIn(BaseModel):
    index: int
    done: bool = True


class StudyTutorIn(BaseModel):
    lesson_id: str = Field(..., max_length=40)
    question: str = Field(..., max_length=1500)
    model: str | None = Field(None, max_length=200)


class StudyPlanIn(BaseModel):
    jd: str = Field(..., max_length=20000)
    resume_text: str = Field("", max_length=20000)
    resume_doc: str | None = Field(None, max_length=300)
    interview_date: str | None = Field(None, max_length=10)
    minutes: int = Field(60, ge=15, le=240)


class StudyPlanItemIn(BaseModel):
    day: int
    index: int
    done: bool = True


class StudyStoryIn(BaseModel):
    id: str | None = Field(None, max_length=40)
    title: str = Field(..., max_length=120)
    competencies: list[str] = Field(default_factory=list, max_length=8)
    situation: str = Field("", max_length=2000)
    task: str = Field("", max_length=2000)
    action: str = Field("", max_length=2000)
    result: str = Field("", max_length=2000)


class StudyCoachIn(BaseModel):
    model: str | None = Field(None, max_length=200)


@app.get("/learn/tracks", dependencies=[Depends(local_only)])
def study_tracks():
    return study.tracks()


@app.get("/learn/state", dependencies=[Depends(local_only)])
def study_state():
    """Everything the Study tab shows: courses with progress, the plan, readiness, today's items, streak, due reviews."""
    return study.overview()


@app.get("/learn/courses/{cid}", dependencies=[Depends(local_only)])
def study_course(cid: str):
    d = study.load()
    c = d["courses"].get(cid)
    if not c:
        raise HTTPException(404, "Unknown course.")
    o = study.course_outline(c)
    cached = {k.split("/", 1)[1] for k in d["lessons"] if k.startswith(cid + "/")}
    return {**c, "modules": [{**m, "lessons": [{**l, "done": l["id"] in c["done"], "ready": l["id"] in cached} for l in m["lessons"]]}
                             for m in o["modules"]]}


@app.post("/learn/courses", dependencies=[Depends(local_only)])
async def study_add_course(req: StudyCourseIn):
    try:
        if req.track:
            return study.create_course(track=req.track)
        return await study.custom_course(req.topic or "", await _study_model(req.model))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _study_err(e)


@app.delete("/learn/courses/{cid}", dependencies=[Depends(local_only)])
def study_delete_course(cid: str):
    if not study.delete_course(cid):
        raise HTTPException(404, "Unknown course.")
    return {"deleted": cid}


class StudyOutlineIn(BaseModel):                                   # Custom tab: an outline typed by the user (course_edit.py checks it)
    title: str = Field("", max_length=400)
    modules: list[dict[str, Any]] = Field(default_factory=list, max_length=60)


class StudyTestIn(BaseModel):                                      # a module test: one entry per question (True = right)
    module_id: str = Field(..., max_length=40)
    answers: list[bool] = Field(..., min_length=1, max_length=20)


@app.post("/learn/courses/own", dependencies=[Depends(local_only)])
def study_own_course(req: StudyOutlineIn):
    """Custom tab: a course with the modules and lessons the user typed (no AI)."""
    return _study_call(study.own_course, req.title, req.modules)


class StudyNotesIn(BaseModel):                                    # 10.5.0 (S1): a course from the user's own notes
    notes: str = Field(..., max_length=200_000)
    name: str = Field("", max_length=200)
    model: str | None = Field(None, max_length=200)


@app.post("/learn/courses/notes", dependencies=[Depends(local_only)])
async def study_notes_course(req: StudyNotesIn):
    """10.5.0 (S1): a course outline from the user's notes, by a model on this computer only (Study's rule: an online
    choice falls back to the local default, so the notes never go online). Only the outline is saved."""
    try:
        return await study.notes_course(req.notes, req.name, await _study_model(req.model))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _study_err(e)


@app.post("/learn/notes/extract", dependencies=[Depends(local_only)])
async def study_notes_extract(file: UploadFile = File(...)):
    """10.5.0 (S1): a file's text for "Course from my notes", read on this computer with the chat files readers (PDF,
    Word, PowerPoint, Excel, text). Nothing is kept: the text goes back to the page, which shows it before it is used."""
    import chat_files
    name = Path(file.filename or "notes").name
    data = await file.read(chat_files.MAX_BYTES + 1)
    try:
        r = await asyncio.to_thread(chat_files.extract, name, data)
    except chat_files.FileError as e:
        raise HTTPException(400, str(e))
    return {"name": name, "kind": r["kind"], "text": "\n\n".join(p["text"] for p in r["parts"])[:100_000], "warnings": r["warnings"]}


@app.put("/learn/courses/{cid}/outline", dependencies=[Depends(local_only)])
def study_edit_course(cid: str, req: StudyOutlineIn):
    """Custom tab: save an edited outline of a custom course (ready-made courses are refused)."""
    return _study_call(study.edit_course, cid, req.title, req.modules)


@app.post("/learn/courses/{cid}/test", dependencies=[Depends(local_only)])
def study_module_test(cid: str, req: StudyTestIn):
    """MCQs: save a finished module test (10 questions; 70% passes; the best score is kept)."""
    return _study_call(study.record_test, cid, req.module_id, req.answers)


@app.post("/learn/lesson", dependencies=[Depends(local_only)])
async def study_lesson(req: StudyLessonIn):
    try:
        return await study.lesson(req.course_id, req.lesson_id, req.refresh, await _study_model(req.model))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _study_err(e)


@app.post("/learn/lesson/done", dependencies=[Depends(local_only)])
def study_lesson_done(req: StudyDoneIn):
    try:
        return study.set_done(req.course_id, req.lesson_id, req.done)
    except study.StudyError as e:
        raise HTTPException(400, str(e))


@app.post("/learn/mcq", dependencies=[Depends(local_only)])
async def study_mcq(req: StudyMcqIn):
    """One more batch for a course (the Study tab asks again as the list scrolls to the end)."""
    try:
        return await study.course_mcq(req.course_id, req.round, req.level, req.difficulty, req.count, await _study_model(req.model),
                                      [a[:200] for a in req.avoid], req.module_id, req.weak)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _study_err(e)


@app.post("/learn/mcq/answer", dependencies=[Depends(local_only)])
def study_mcq_answer(req: StudyAnswerIn):
    q = {k: req.question.get(k) for k in ("key", "q", "options", "answer", "explanation", "module") if k in req.question}
    return study.answer(req.skill, q, req.correct, course_id=req.course_id, module_id=req.module_id)


def _study_call(fn, *a):
    try:
        return fn(*a)
    except study.StudyError as e:
        raise HTTPException(400, str(e))


async def _study_ai(coro):
    try:
        return await coro
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _study_err(e)


@app.put("/learn/courses/{cid}/prefs", dependencies=[Depends(local_only)])
def study_prefs(cid: str, req: StudyPrefsIn):
    """Goal and level for this course. Changing them later keeps all progress; the overview is rebuilt."""
    return _study_call(study.set_prefs, cid, req.target, req.level, req.minutes)


@app.get("/learn/prefs/options", dependencies=[Depends(local_only)])
def study_prefs_options():
    return {"targets": study.TARGETS, "levels": study.LEVELS}


@app.post("/learn/courses/{cid}/overview", dependencies=[Depends(local_only)])
async def study_overview(cid: str, req: StudyCoachIn):
    return await _study_ai(study.build_overview(cid, await _study_model(req.model)))


@app.get("/learn/courses/{cid}/dashboard", dependencies=[Depends(local_only)])
def study_dashboard(cid: str):
    return _study_call(study.dashboard, cid)


@app.post("/learn/courses/{cid}/time", dependencies=[Depends(local_only)])
def study_time(cid: str, req: StudyTimeIn):
    return {"seconds": _study_call(study.add_time, cid, req.seconds)}


@app.post("/learn/courses/{cid}/exercise", dependencies=[Depends(local_only)])
def study_exercise(cid: str, req: StudyDoneIn):
    return _study_call(study.set_exercise, cid, req.lesson_id, req.done)


@app.post("/learn/courses/{cid}/cards", dependencies=[Depends(local_only)])
async def study_make_cards(cid: str, req: StudyLessonIn):
    return {"cards": await _study_ai(study.make_cards(cid, req.lesson_id, await _study_model(req.model)))}


@app.get("/learn/cards", dependencies=[Depends(local_only)])
def study_cards(course_id: str | None = None, weekly: bool = False):
    return {"cards": study.due_cards(course_id, weekly=weekly)}


@app.post("/learn/cards/{card_id}", dependencies=[Depends(local_only)])
def study_grade_card(card_id: str, req: StudyCardGradeIn):
    if req.grade is None and req.remembered is None:
        raise HTTPException(422, "Send a grade (again, hard, good or easy).")
    return _study_call(study.grade_card, card_id, req.remembered, None, req.grade)


@app.get("/learn/review/today", dependencies=[Depends(local_only)])
def study_review_today():
    """9.8: one Due today queue (flashcards and missed questions, at most 50 a day), the forecast and statistics."""
    return study.review_today()


@app.get("/learn/progress", dependencies=[Depends(local_only)])
def study_progress():
    """9.8: the Learning progress page (courses, reviews, practice interviews, skills, 12-week calendar), read-only."""
    return study.learning_progress()


@app.put("/learn/review/reminder", dependencies=[Depends(local_only)])
def study_review_reminder(req: StudyReminderIn):
    return study.set_review_reminder(req.on)


@app.post("/learn/courses/{cid}/capstone", dependencies=[Depends(local_only)])
async def study_capstone(cid: str, req: StudyCoachIn):
    return await _study_ai(study.make_capstone(cid, await _study_model(req.model)))


@app.post("/learn/courses/{cid}/capstone/step", dependencies=[Depends(local_only)])
def study_capstone_step(cid: str, req: StudyStepIn):
    return _study_call(study.capstone_step, cid, req.index, req.done)


@app.post("/learn/courses/{cid}/tutor", dependencies=[Depends(local_only)])
async def study_tutor(cid: str, req: StudyTutorIn):
    return await _study_ai(study.tutor(cid, req.lesson_id, req.question, await _study_model(req.model)))


@app.get("/learn/copies", dependencies=[Depends(local_only)])
def study_copies():
    """10.5.0: the safety copies kept by Study imports (count, size, how many are older than the newest 3)."""
    return study.import_copies()


@app.post("/learn/copies/remove", dependencies=[Depends(local_only)])
def study_copies_remove():
    """10.5.0: removes the copies older than the newest 3, only when the user asks (the page asks first)."""
    return study.remove_older_copies()


@app.get("/learn/export", dependencies=[Depends(local_only)])
def study_export():
    """Your Study data as one JSON file (courses, progress, lessons, cards, plan, stories). Saved where you choose."""
    return study.export_data()


@app.post("/learn/import", dependencies=[Depends(local_only)])
def study_import(body: dict):
    return _study_call(study.import_data, body)


# ---- 7.2.0-dev.2: mock interview, resume tailoring, Personal AI Brain opt-in, model quality check (study_plus.py)
import study_plus  # noqa: E402


class StudyBrainIn(BaseModel):
    enabled: bool = False
    memories: list[int] = Field(default_factory=list, max_length=20)
    projects: list[str] = Field(default_factory=list, max_length=10)


class StudyTailorIn(BaseModel):
    jd: str = Field(..., max_length=20000)
    resume_text: str = Field("", max_length=30000)
    resume_doc: str | None = Field(None, max_length=300)
    model: str | None = Field(None, max_length=200)


class StudyMockIn(BaseModel):
    count: int = Field(6, ge=3, le=12)
    skills: list[str] = Field(default_factory=list, max_length=8)
    model: str | None = Field(None, max_length=200)
    course_id: str | None = Field(None, max_length=80)       # 9.8: a practice interview on a course
    module_id: str | None = Field(None, max_length=80)       # ... or on one of its modules


class StudyMockAnswerIn(BaseModel):
    i: int = Field(..., ge=0, le=20)
    answer: str = Field(..., max_length=4000)
    seconds: int = Field(0, ge=0, le=3600)
    model: str | None = Field(None, max_length=200)


@app.get("/learn/brain/sources", dependencies=[Depends(local_only)])
def study_brain_sources():
    """What can be shared with a course (goal memories, other memories, projects). Nothing is shared until chosen."""
    return study_plus.brain_sources()


@app.put("/learn/courses/{cid}/brain", dependencies=[Depends(local_only)])
def study_brain(cid: str, req: StudyBrainIn):
    return _study_call(study_plus.set_brain, cid, req.enabled, req.memories, req.projects)


@app.get("/learn/quality", dependencies=[Depends(local_only)])
def study_quality(model: str | None = None):
    return {"result": study_plus.quality_status(model)}


@app.post("/learn/quality", dependencies=[Depends(local_only)])
async def study_quality_run(req: StudyCoachIn):
    return await _study_ai(study_plus.quality_check(await _study_model(req.model)))


@app.post("/learn/resume/tailor", dependencies=[Depends(local_only)])
async def study_tailor(req: StudyTailorIn):
    """Rewrites the most relevant resume bullets for a job, keeping only facts already in the resume. Nothing is stored."""
    resume = req.resume_text
    if req.resume_doc and not resume.strip():
        resume = await asyncio.to_thread(knowledge.document_text, req.resume_doc, 30000) or ""
    return await _study_ai(study_plus.tailor(resume, req.jd, await _study_model(req.model)))


@app.post("/learn/mock", dependencies=[Depends(local_only)])
async def study_mock_start(req: StudyMockIn):
    if req.course_id:                                        # 9.8: written questions, no model needed to start
        return _study_call(study_plus.course_mock_start, req.course_id, req.module_id, req.count)
    return await _study_ai(study_plus.mock_start(req.count, req.skills, await _study_model(req.model)))


@app.get("/learn/mock", dependencies=[Depends(local_only)])
def study_mock_list(course_id: str | None = None):
    return {"sessions": study_plus.mock_list(course_id)}


@app.get("/learn/mock/{sid}", dependencies=[Depends(local_only)])
def study_mock_get(sid: str):
    return _study_call(study_plus.mock_get, sid)


@app.post("/learn/mock/{sid}/answer", dependencies=[Depends(local_only)])
async def study_mock_answer(sid: str, req: StudyMockAnswerIn):
    return await _study_ai(study_plus.mock_answer(sid, req.i, req.answer, req.seconds, await _study_model(req.model)))


@app.post("/learn/mock/{sid}/finish", dependencies=[Depends(local_only)])
def study_mock_finish(sid: str):
    return _study_call(study_plus.mock_finish, sid)


@app.delete("/learn/mock/{sid}", dependencies=[Depends(local_only)])
def study_mock_delete(sid: str):
    if not study_plus.mock_delete(sid):
        raise HTTPException(404, "Unknown interview session.")
    return {"deleted": sid}


@app.get("/learn/review", dependencies=[Depends(local_only)])
def study_review():
    return {"due": study.due_reviews()}


@app.post("/learn/plan", dependencies=[Depends(local_only)])
async def study_plan(req: StudyPlanIn):
    resume = req.resume_text
    if req.resume_doc and not resume.strip():
        resume = await asyncio.to_thread(knowledge.document_text, req.resume_doc, 20000) or ""
    try:
        return study.make_plan(req.jd, resume, req.interview_date, req.minutes)
    except study.StudyError as e:
        raise HTTPException(400, str(e))


@app.delete("/learn/plan", dependencies=[Depends(local_only)])
def study_plan_delete():
    return study.clear_plan()


@app.post("/learn/plan/item", dependencies=[Depends(local_only)])
def study_plan_item(req: StudyPlanItemIn):
    try:
        return study.plan_item(req.day, req.index, req.done)
    except study.StudyError as e:
        raise HTTPException(400, str(e))


@app.get("/learn/stories", dependencies=[Depends(local_only)])
def study_stories():
    return {"stories": study.load()["stories"], "competencies": study.tracks()["competencies"]}


@app.post("/learn/stories", dependencies=[Depends(local_only)])
def study_save_story(req: StudyStoryIn):
    try:
        old = next((x for x in study.load()["stories"] if x["id"] == req.id), None) if req.id else None
        return study.save_story({**req.model_dump(), "coach": (old or {}).get("coach")})
    except study.StudyError as e:
        raise HTTPException(400, str(e))


@app.delete("/learn/stories/{sid}", dependencies=[Depends(local_only)])
def study_delete_story(sid: str):
    if not study.delete_story(sid):
        raise HTTPException(404, "Unknown story.")
    return {"deleted": sid}


@app.post("/learn/stories/{sid}/coach", dependencies=[Depends(local_only)])
async def study_coach(sid: str, req: StudyCoachIn):
    try:
        return await study.coach(sid, await _study_model(req.model))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise _study_err(e)


# --------------------------------------------------------------------------- projects (stability milestone)
class ProjectIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    instructions: str = Field("", max_length=1500)


class ProjectStatusIn(BaseModel):
    objective: str = Field("", max_length=400)
    stack: str = Field("", max_length=400)
    current: str = Field("", max_length=400)
    milestones: list[str] = Field(default_factory=list, max_length=12)
    issues: list[str] = Field(default_factory=list, max_length=12)
    next: list[str] = Field(default_factory=list, max_length=12)
    decisions: list[str] = Field(default_factory=list, max_length=12)


class ProjectPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    instructions: str | None = Field(None, max_length=1500)
    use_memory: bool | None = None
    status: ProjectStatusIn | None = None


class ProjectDocs(BaseModel):
    names: list[str] = Field(..., min_length=1, max_length=50)


class ArchiveIn(BaseModel):
    archived: bool = True


def _project(pid: str) -> dict:
    p = projects.get(pid)
    if not p:
        raise HTTPException(404, "Project not found.")
    return p


@app.get("/projects", dependencies=[Depends(local_only)])
def project_list(archived: bool = True):
    return {"projects": projects.list_projects(include_archived=archived)}


@app.post("/projects", dependencies=[Depends(local_only)])
def project_create(req: ProjectIn):
    try:
        return projects.create(req.name, req.instructions)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/discover", dependencies=[Depends(local_only)])
async def discover_courses(q: str = Query("", max_length=80), free_only: bool = False):
    """Next build: Study → Discover (live MIT OCW, OpenStax, Wikibooks + provider search links; cost only as the source states)."""
    import brain
    return await brain.discover(q, free_only)


@app.get("/briefing", dependencies=[Depends(local_only)])
def personal_briefing(kind: Literal["now", "morning", "evening", "weekly"] = "now", offset: int | None = Query(None, ge=-840, le=840)):
    """7.5: the existing briefing with the Hub sections appended (agenda, focus, goals, habits, Study, goal memories)."""
    import hub
    return hub.extend_briefing(_briefing_records(kind), offset)


def _briefing_records(kind: str):
    """Next build: the personal briefing from local records only (projects, failed AI tasks, MCQ practice, last saved news).
    5.6: kind=morning (today's plan + briefing), evening (what changed today), weekly (last 7 days); default unchanged."""
    import brain
    import career_mcq
    import insights
    p = news_center.prefs()
    args = (projects.list_projects(), task_runner.load_all(), career_mcq.load()["attempts"], news_center.cached(news_center.cache_key("foryou", p)))
    if kind == "now":
        return brain.briefing(*args)
    return insights.briefing(kind, *args, conversations=mem.list_conversations(limit=500) if kind == "weekly" else None)


@app.get("/plan", dependencies=[Depends(local_only)])
def daily_plan():
    """5.5: today's plan from projects' recorded issues and next actions (no invented deadlines)."""
    import brain
    return brain.plan(projects.list_projects())


@app.get("/skills", dependencies=[Depends(local_only)])
def skill_map(min_answers: int = Query(5, ge=3, le=20)):
    """5.5: skill levels from MCQ answers (none below min_answers), trend from the last 10 answers."""
    import brain
    import career_mcq
    return brain.skills(career_mcq.load()["attempts"], min_answers)


@app.get("/search", dependencies=[Depends(local_only)])
def universal_search(q: str = Query("", max_length=80), types: str | None = Query(None, max_length=120),
                     days: int | None = Query(None, ge=1, le=3650), project: str | None = Query(None, max_length=40),
                     sort: Literal["relevance", "recent"] = "relevance"):
    """Next build: one local search (conversations, memories only when memory is on, projects, AI tasks, knowledge files, saved news).
    5.6 (Universal Search 2.0): optional filters types (comma list), days, project, sort; results also grouped by type with counts."""
    import knowledge
    import insights
    import career_mcq
    q = q.strip()
    if len(q) < 2:
        return {"results": [], "groups": [], "total": 0}
    with db.connect() as c:
        hits = [dict(r) for r in c.execute(
            "SELECT m.conversation_id, m.content, m.created_at, c.title FROM messages m JOIN conversations c ON c.id = m.conversation_id "
            "WHERE m.content LIKE ? ESCAPE '\\' ORDER BY m.created_at DESC LIMIT 20",
            ("%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",))]
    mems = mem.list_memories() if db.get_prefs().get("memory_enabled", True) else None
    news_files = sorted((news_center.lfs.cache_dir() / "news").glob("cat-*.json"))
    articles = [a for f in news_files for a in (news_center.cached(f.stem) or {}).get("articles", [])]
    return insights.universal_search(q, conversations=mem.list_conversations(limit=500), messages_hits=hits, memories=mems,
                                     projects=projects.list_projects(), tasks=task_runner.load_all(), knowledge_files=knowledge.list_sources(),
                                     news_articles=articles, mcq_attempts=career_mcq.load()["attempts"], types=insights.parse_types(types),
                                     days=days, project=project, sort=sort)


# 7.3.4: local semantic search (additive; /search above is unchanged). Same access as /search: this computer only.
@app.get("/search/semantic/status", dependencies=[Depends(local_only)])
def semantic_status():
    import semantic_search
    return semantic_search.status()


@app.get("/search/semantic", dependencies=[Depends(local_only)])
def semantic_query(q: str = Query("", max_length=200), types: str | None = Query(None, max_length=120), k: int = Query(10, ge=1, le=30)):
    import semantic_search
    kinds = [t.strip() for t in types.split(",")] if types else None
    return semantic_search.search(q, kinds, k)


@app.post("/search/semantic/reindex", dependencies=[Depends(local_only)])
def semantic_reindex():
    import semantic_search
    if not __import__("consent").allows("search.semantic.local"):
        raise HTTPException(403, "Local semantic search is off. Turn it on in Settings → Privacy Center.")
    return semantic_search.reindex()


# 8.5: Connections (personal knowledge graph). Read-only links between your own items; same access as /search: this computer only.
@app.get("/graph/connections", dependencies=[Depends(local_only)])
def graph_connections(focus: str | None = Query(None, max_length=200), limit: int = Query(20, ge=1, le=60)):
    import graph_service
    return graph_service.connections(focus, limit)


# 9.2 Phase 3: the knowledge graph view (recorded, suggested and your own links; search and filters) and your corrections.
@app.get("/graph", dependencies=[Depends(local_only)])
def graph_view(q: str = Query("", max_length=200), kinds: str = Query("", max_length=200), since: int | None = Query(None, ge=0),
               until: int | None = Query(None, ge=0), focus: str | None = Query(None, max_length=400), limit: int = Query(60, ge=1, le=200)):
    import graph_service
    return graph_service.graph(q, [k for k in kinds.split(",") if k] or None, since, until, focus or None, limit)


@app.get("/graph/items", dependencies=[Depends(local_only)])
def graph_items():
    import graph_service
    return {"items": graph_service.item_list()}


class GraphCorrectionIn(BaseModel):
    op: str = Field(..., max_length=20)
    a: str = Field("", max_length=400)
    b: str = Field("", max_length=400)
    note: str = Field("", max_length=200)
    keys: list[str] = Field(default_factory=list, max_length=500)


@app.post("/graph/corrections", dependencies=[Depends(local_only)])
def graph_correct(body: GraphCorrectionIn):
    import graph_service
    try:
        return {"corrections": graph_service.correct(body.op, body.a, body.b, body.note, body.keys)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


# --------------------------------------------------------------------------- 7.4 calendar (.ics import) and Focus Mode (this computer only)
class IcsIn(BaseModel):
    text: str = Field(..., max_length=5_000_000)
    filename: str = Field("", max_length=200)
    keys: list[str] = Field(default_factory=list, max_length=5000)


class EventPatch(BaseModel):
    title: str | None = Field(None, max_length=300)
    description: str | None = Field(None, max_length=5000)
    location: str | None = Field(None, max_length=300)
    start: str | None = Field(None, max_length=40)
    end: str | None = Field(None, max_length=40)


class FocusStart(BaseModel):
    kind: Literal["focus", "short_break", "long_break"] = "focus"
    minutes: int | None = Field(None, ge=1, le=240)
    label: str = Field("", max_length=120)
    task: dict | None = None


class FocusSettingsIn(BaseModel):
    focus: int | None = None
    short_break: int | None = None
    long_break: int | None = None
    long_every: int | None = None


@app.post("/calendar/preview", dependencies=[Depends(local_only)])
def calendar_preview(body: IcsIn):
    import productivity
    return productivity.preview(body.text)


@app.post("/calendar/import", dependencies=[Depends(local_only)])
def calendar_import(body: IcsIn):
    import productivity
    if not body.keys:
        raise HTTPException(400, "Choose at least one event to import.")
    return productivity.import_events(body.text, body.keys, body.filename)


@app.get("/calendar/events", dependencies=[Depends(local_only)])
def calendar_events():
    import productivity
    return {"events": productivity.events()}


@app.patch("/calendar/events/{event_id}", dependencies=[Depends(local_only)])
def calendar_edit(event_id: str, body: EventPatch):
    import productivity
    try:
        out = productivity.edit_event(event_id, body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(422, f"That date or time isn't valid ({e}).")
    if not out:
        raise HTTPException(404, "Event not found")
    return out


@app.delete("/calendar/events/{event_id}", dependencies=[Depends(local_only)])
def calendar_delete(event_id: str):
    import productivity
    if not productivity.delete_event(event_id):
        raise HTTPException(404, "Event not found")
    return {"deleted": event_id}


@app.get("/focus", dependencies=[Depends(local_only)])
def focus_get(offset: int = Query(0, ge=-840, le=840)):
    import productivity
    return productivity.focus_state(offset)


@app.post("/focus/start", dependencies=[Depends(local_only)])
def focus_start(body: FocusStart):
    import productivity
    try:
        return productivity.focus_start(body.kind, body.minutes, body.label, body.task)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/focus/{action}", dependencies=[Depends(local_only)])
def focus_action(action: Literal["pause", "resume", "cancel"]):
    import productivity
    try:
        return productivity.focus_action(action)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.put("/focus/settings", dependencies=[Depends(local_only)])
def focus_settings(body: FocusSettingsIn):
    import productivity
    try:
        return productivity.focus_settings(body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/focus/tasks", dependencies=[Depends(local_only)])
def focus_tasks():
    import productivity
    return {"tasks": productivity.linkable_tasks()}


# --------------------------------------------------------------------------- 7.5 Personal Intelligence Hub
class GoalIn(BaseModel):
    title: str | None = Field(None, max_length=200)
    why: str | None = Field(None, max_length=1000)
    target_date: str | None = Field(None, max_length=10)
    status: Literal["active", "done", "archived"] | None = None
    progress: int | None = Field(None, ge=0, le=100)
    milestones: list[dict] | None = Field(None, max_length=50)
    links: list[dict] | None = Field(None, max_length=10)


class HabitIn(BaseModel):
    title: str | None = Field(None, max_length=200)
    schedule: dict | None = None
    archived: bool | None = None
    remind: str | None = Field(None, max_length=8)            # 8.0: optional reminder time "HH:MM" (null clears it)


class CheckIn(BaseModel):
    day: str | None = Field(None, max_length=10)


def _hub_call(fn, *a, missing: str = "Not found"):
    try:
        return fn(*a)
    except KeyError:
        raise HTTPException(404, missing)
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e))


@app.get("/hub/today", dependencies=[Depends(local_only)])
def hub_today(offset: int | None = Query(None, ge=-840, le=840)):
    """7.5 Home "Today with Abhi": today's agenda, focus minutes, nearest goals and today's habits (local records only)."""
    import hub
    return hub.today_summary(offset)


class PrioritiesIn(BaseModel):
    items: list[Any] = Field(default_factory=list, max_length=20)


@app.get("/hub/priorities", dependencies=[Depends(local_only)])
def hub_priorities(offset: int | None = Query(None, ge=-840, le=840)):
    """8.3 Today's top 3 priorities (local file; a new day starts empty)."""
    import hub
    return hub.priorities(offset)


@app.put("/hub/priorities", dependencies=[Depends(local_only)])
def hub_priorities_set(body: PrioritiesIn, offset: int | None = Query(None, ge=-840, le=840)):
    import hub
    try:
        return hub.set_priorities(body.items, offset)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/hub/links", dependencies=[Depends(local_only)])
def hub_links():
    """Read-only link targets for goals: Study courses, project next actions, AI tasks."""
    import hub
    return {"links": hub.linkable()}


@app.get("/goals", dependencies=[Depends(local_only)])
def goals_list():
    import hub
    return {"goals": hub.goals()}


@app.post("/goals", dependencies=[Depends(local_only)])
def goals_add(body: GoalIn):
    import hub
    if not (body.title or "").strip():
        raise HTTPException(422, "Give the goal a title.")
    return _hub_call(hub.save_goal, body.model_dump(exclude_unset=True))


@app.patch("/goals/{goal_id}", dependencies=[Depends(local_only)])
def goals_edit(goal_id: str, body: GoalIn):
    import hub
    return _hub_call(hub.save_goal, body.model_dump(exclude_unset=True), goal_id, missing="Goal not found")


@app.delete("/goals/{goal_id}", dependencies=[Depends(local_only)])
def goals_delete(goal_id: str):
    import hub
    if not hub.delete_goal(goal_id):
        raise HTTPException(404, "Goal not found")
    return {"deleted": goal_id}


@app.post("/goals/from-memory/{memory_id}", dependencies=[Depends(local_only)])
def goals_from_memory(memory_id: int):
    """Creates a goal from a saved memory (the memory is not changed)."""
    import hub
    return _hub_call(hub.goal_from_memory, memory_id, missing="Memory not found")


@app.get("/habits", dependencies=[Depends(local_only)])
def habits_list(offset: int | None = Query(None, ge=-840, le=840)):
    import hub
    return {"habits": hub.habits(offset)}


@app.post("/habits", dependencies=[Depends(local_only)])
def habits_add(body: HabitIn, offset: int | None = Query(None, ge=-840, le=840)):
    import hub
    if not (body.title or "").strip():
        raise HTTPException(422, "Give the habit a name.")
    return _hub_call(hub.save_habit, body.model_dump(exclude_unset=True), None, offset)


@app.patch("/habits/{habit_id}", dependencies=[Depends(local_only)])
def habits_edit(habit_id: str, body: HabitIn, offset: int | None = Query(None, ge=-840, le=840)):
    import hub
    return _hub_call(hub.save_habit, body.model_dump(exclude_unset=True), habit_id, offset, missing="Habit not found")


@app.post("/habits/{habit_id}/check", dependencies=[Depends(local_only)])
def habits_check(habit_id: str, body: CheckIn, offset: int | None = Query(None, ge=-840, le=840)):
    """Checks or unchecks a day (default today); only today and the last 7 days can change."""
    import hub
    return _hub_call(hub.check_habit, habit_id, body.day, offset, missing="Habit not found")


@app.delete("/habits/{habit_id}", dependencies=[Depends(local_only)])
def habits_delete(habit_id: str):
    import hub
    if not hub.delete_habit(habit_id):
        raise HTTPException(404, "Habit not found")
    return {"deleted": habit_id}


# --------------------------------------------------------------------------- 7.6 Learning & Career Intelligence
class JobIn(BaseModel):
    title: str | None = Field(None, max_length=200)
    company: str | None = Field(None, max_length=200)
    text: str | None = Field(None, max_length=20000)
    stage: Literal["saved", "applied", "interview", "offer", "rejected", "withdrawn"] | None = None
    applied_on: str | None = Field(None, max_length=10)
    next_step: str | None = Field(None, max_length=300)
    next_date: str | None = Field(None, max_length=10)
    notes: str | None = Field(None, max_length=3000)


class JobCheckIn(BaseModel):
    text: str = Field(..., max_length=20000)
    resume_text: str = Field("", max_length=20000)       # optional; used for this check only, never stored


class DeclaredIn(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=100)


@app.get("/career/skills", dependencies=[Depends(local_only)])
def career_skills():
    """7.6 My skills: one score per skill derived from Study and career practice already recorded (nothing stored)."""
    import career_intel
    return career_intel.my_skills()


@app.get("/career/weekly", dependencies=[Depends(local_only)])
def career_weekly(offset: int | None = Query(None, ge=-840, le=840)):
    """7.6 Weekly learning report: this week next to last week, from dated study events already on record."""
    import career_intel
    return career_intel.weekly(offset)


@app.get("/career/path", dependencies=[Depends(local_only)])
def career_path():
    """8.4 Learning path: what to learn next and why, from My skills and your saved jobs (read-only, local records)."""
    import career_intel
    return career_intel.path()


@app.get("/career/jobs", dependencies=[Depends(local_only)])
def career_jobs(offset: int | None = Query(None, ge=-840, le=840)):
    import career_intel
    return career_intel.jobs(offset)


@app.post("/career/jobs", dependencies=[Depends(local_only)])
def career_jobs_add(body: JobIn):
    import career_intel
    if not (body.title or "").strip():
        raise HTTPException(422, "Give the job a title.")
    return _hub_call(career_intel.save_job, body.model_dump(exclude_unset=True))


@app.patch("/career/jobs/{job_id}", dependencies=[Depends(local_only)])
def career_jobs_edit(job_id: str, body: JobIn):
    import career_intel
    return _hub_call(career_intel.save_job, body.model_dump(exclude_unset=True), job_id, missing="Job not found")


@app.delete("/career/jobs/{job_id}", dependencies=[Depends(local_only)])
def career_jobs_delete(job_id: str):
    import career_intel
    if not career_intel.delete_job(job_id):
        raise HTTPException(404, "Job not found")
    return {"deleted": job_id}


@app.post("/career/check", dependencies=[Depends(local_only)])
def career_check(body: JobCheckIn):
    """9.8: what do I still need for this job? Have / weak / missing, each gap linked to the module that teaches it."""
    import career_intel
    try:
        return career_intel.check(body.text, body.resume_text)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/career/jobs/{job_id}/match", dependencies=[Depends(local_only)])
def career_jobs_match(job_id: str):
    """Skills the job asks for: have / weak / missing, from My skills and the skills you listed."""
    import career_intel
    return _hub_call(career_intel.match, job_id, missing="Job not found")


@app.put("/career/declared", dependencies=[Depends(local_only)])
def career_declared(body: DeclaredIn):
    import career_intel
    return {"declared": career_intel.set_declared(body.skills)}


# --------------------------------------------------------------------------- 7.7 Knowledge & Research Intelligence
class NotebookIn(BaseModel):
    title: str | None = Field(None, max_length=200)
    question: str | None = Field(None, max_length=1000)
    notes: str | None = Field(None, max_length=10000)


class PinIn(BaseModel):
    kind: str = Field(..., max_length=20)
    ref: str = Field(..., max_length=300)
    title: str | None = Field(None, max_length=300)
    excerpt: str | None = Field(None, max_length=4000)
    day: int | None = None


@app.get("/research/notebooks", dependencies=[Depends(local_only)])
def research_list():
    import research
    return {"notebooks": research.notebooks()}


@app.post("/research/notebooks", dependencies=[Depends(local_only)])
def research_add(body: NotebookIn):
    import research
    if not (body.title or "").strip():
        raise HTTPException(422, "Give the notebook a title.")
    return _hub_call(research.save, body.model_dump(exclude_unset=True))


@app.get("/research/notebooks/{nb_id}", dependencies=[Depends(local_only)])
def research_get(nb_id: str):
    import research
    return _hub_call(research.get, nb_id, missing="Notebook not found")


@app.patch("/research/notebooks/{nb_id}", dependencies=[Depends(local_only)])
def research_edit(nb_id: str, body: NotebookIn):
    import research
    return _hub_call(research.save, body.model_dump(exclude_unset=True), nb_id, missing="Notebook not found")


@app.delete("/research/notebooks/{nb_id}", dependencies=[Depends(local_only)])
def research_delete(nb_id: str):
    import research
    if not research.delete(nb_id):
        raise HTTPException(404, "Notebook not found")
    return {"deleted": nb_id}


@app.post("/research/notebooks/{nb_id}/pins", dependencies=[Depends(local_only)])
def research_pin(nb_id: str, body: PinIn):
    """Pins a source you found (your own material; nothing new is indexed)."""
    import research
    return _hub_call(research.pin, nb_id, body.model_dump(), missing="Notebook not found")


@app.delete("/research/notebooks/{nb_id}/pins/{index}", dependencies=[Depends(local_only)])
def research_unpin(nb_id: str, index: int):
    import research
    return _hub_call(research.unpin, nb_id, index, missing="Notebook not found")


@app.get("/research/search", dependencies=[Depends(local_only)])
def research_search(q: str = Query("", max_length=500)):
    """Sources to pin, from the existing local search (each kind behind its own permission)."""
    import research
    return research.search(q)


@app.post("/research/notebooks/{nb_id}/draft", dependencies=[Depends(local_only)])
async def research_draft(nb_id: str, model: str | None = Query(None, max_length=200)):
    """The LOCAL model drafts a brief from the pinned sources only; every claim must cite one ([S1])."""
    import research
    m = await _study_model(model)
    try:
        return await research.draft(nb_id, m)
    except KeyError:
        raise HTTPException(404, "Notebook not found")
    except ValueError as e:
        raise HTTPException(422, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))


# --------------------------------------------------------------------------- 7.8 Personal AI Agents (Abhi actions)
class ProposeIn(BaseModel):
    text: str = Field(..., max_length=2000)


class ApplyIn(BaseModel):
    approved: bool = False


class ActionSettingsIn(BaseModel):
    enabled: dict[str, bool] = Field(default_factory=dict)


@app.get("/actions/settings", dependencies=[Depends(local_only)])
def actions_settings():
    """7.8: the permission (Privacy Center) and each action type's switch (all off by default)."""
    import actions
    return actions.settings()


@app.put("/actions/settings", dependencies=[Depends(local_only)])
def actions_settings_set(body: ActionSettingsIn):
    import actions
    return _hub_call(actions.set_enabled, body.enabled)


@app.post("/actions/propose", dependencies=[Depends(local_only)])
def actions_propose(body: ProposeIn, offset: int | None = Query(None, ge=-840, le=840)):
    """A preview of the one action your words ask for (fixed phrase patterns only); nothing is done yet."""
    import actions
    return {"proposal": actions.propose(body.text, offset)}


@app.post("/actions/{pid}/apply", dependencies=[Depends(local_only)])
def actions_apply(pid: str, body: ApplyIn):
    """Does the previewed action, only with approved=true and while the permission and its switch are on."""
    import actions
    try:
        return actions.apply(pid, body.approved)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except KeyError:
        raise HTTPException(404, "This proposal expired. Ask again.")
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/actions/{pid}/decline", dependencies=[Depends(local_only)])
def actions_decline(pid: str):
    import actions
    return _hub_call(actions.decline, pid, missing="This proposal expired.")


@app.get("/actions/log", dependencies=[Depends(local_only)])
def actions_log():
    """What Abhi did for you: action, status, time (never any content)."""
    import actions
    return actions.log()


@app.delete("/actions/log", dependencies=[Depends(local_only)])
def actions_log_clear():
    import actions
    return actions.clear_log()


@app.post("/actions/log/{entry_id}/undo", dependencies=[Depends(local_only)])
def actions_undo(entry_id: str):
    import actions
    return _hub_call(actions.undo, entry_id, missing="Not in the activity log")


@app.post("/actions/plan", dependencies=[Depends(local_only)])
def actions_plan(body: ProposeIn, offset: int | None = Query(None, ge=-840, le=840)):
    """8.0: a multi-step plan ("plan my week", "prepare for interview as <role> on <date>", "plan study for <topic> by <date>").
    Every allowed step is an ordinary proposal with its own id: approve, decline and undo each one; nothing is done yet."""
    import actions
    return {"plan": actions.plan(body.text, offset)}


@app.post("/actions/suggest", dependencies=[Depends(local_only)])
async def actions_suggest(body: ProposeIn, offset: int | None = Query(None, ge=-840, le=840)):
    """8.0: one action the LOCAL model suggests for a request (needs actions.suggest.local too); validated strictly and
    shown as an ordinary proposal. Never an online provider; nothing is done yet."""
    import actions
    return {"proposal": await actions.suggest(body.text, offset)}


# --------------------------------------------------------------------------- 8.0 Personal AI OS (overview, monthly review, reminders)
@app.get("/os/overview", dependencies=[Depends(local_only)])
def os_overview(offset: int | None = Query(None, ge=-840, le=840)):
    """8.0 Abhi overview: Today, goals, habits, skills, research, Abhi actions and the monthly review (local records only)."""
    import os_service
    return os_service.overview(offset)


@app.get("/os/monthly", dependencies=[Depends(local_only)])
def os_monthly(offset: int | None = Query(None, ge=-840, le=840)):
    """8.0 Monthly review: the last 30 days next to the 30 days before."""
    import os_service
    return os_service.monthly(offset)


@app.get("/os/weekly", dependencies=[Depends(local_only)])
def os_weekly(offset: int | None = Query(None, ge=-840, le=840)):
    """8.3 Weekly progress: the last 7 days next to the 7 days before (read-only, local records)."""
    import os_service
    return os_service.weekly(offset)


@app.post("/os/reminders/check", dependencies=[Depends(local_only)])
def os_reminders(offset: int | None = Query(None, ge=-840, le=840)):
    """8.0 Habit reminders due now (each shown once per day, only while the app is open)."""
    import os_service
    return os_service.check_reminders(offset)


# --------------------------------------------------------------------------- 7.9 Multimodal: ask about an image (local vision model)
class VisionIn(BaseModel):
    image: str = Field(..., max_length=12_000_000)
    question: str = Field("", max_length=2000)
    model: str | None = Field(None, max_length=80)


@app.get("/vision/status", dependencies=[Depends(local_only)])
async def vision_status():
    """7.9: the optional local image models (download size, licence, installed). Nothing is downloaded here."""
    import vision
    return await vision.status()


@app.post("/vision/ask", dependencies=[Depends(local_only)])
async def vision_ask(body: VisionIn):
    """7.9: answers a question about an image with a local vision model (Ollama on this computer). The image isn't stored."""
    import vision
    try:
        return await vision.ask(body.image, body.question, body.model)
    except vision.VisionError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(409, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))


class OcrIn(BaseModel):
    image: str = Field(..., max_length=28_000_000)
    language: str | None = Field(None, max_length=20, pattern=r"^(auto|[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})*)$")


@app.get("/ocr/status", dependencies=[Depends(local_only)])
def ocr_status():
    """9.9: Windows text recognition: available, its languages (Hindi?), and the "Read text in images" permission."""
    import ocr_service
    return ocr_service.status()


@app.post("/ocr/image", dependencies=[Depends(local_only)])
async def ocr_image(body: OcrIn):
    """9.9: the text in one image (photo, screenshot, scan), read by Windows on this computer. Needs the Privacy Center
    permission "Read text in images"; the image and its text aren't stored."""
    import base64
    import ocr_service
    s = body.image.strip()
    if s.startswith("data:"):
        s = s.split(",", 1)[-1]
    try:
        data = base64.b64decode(s, validate=True)
    except (ValueError, TypeError):
        raise HTTPException(422, "The image couldn't be read.")
    try:
        return await asyncio.to_thread(ocr_service.read_image, data, body.language)
    except ocr_service.OcrNotAllowed as e:
        raise HTTPException(403, str(e))
    except ocr_service.OcrError as e:
        raise HTTPException(422, str(e))
    except ocr_service.OcrUnavailable as e:
        raise HTTPException(503, str(e))


@app.get("/suggestions", dependencies=[Depends(local_only)])
def home_suggestions():
    """5.2 Home: "continue working" and suggestions from your projects and AI tasks (records only, computed on request)."""
    import intelligence
    return intelligence.companion(projects.list_projects(), task_runner.load_all())


@app.get("/projects/{pid}", dependencies=[Depends(local_only)])
async def project_get(pid: str):
    return await asyncio.to_thread(projects.overview, _project(pid))


@app.patch("/projects/{pid}", dependencies=[Depends(local_only)])
def project_update(pid: str, req: ProjectPatch):
    _project(pid)
    try:
        return projects.update(pid, req.name, req.instructions, req.use_memory, req.status.model_dump() if req.status else None)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/projects/{pid}/archive", dependencies=[Depends(local_only)])
def project_archive(pid: str, req: ArchiveIn):
    _project(pid)
    return projects.set_archived(pid, req.archived)


@app.delete("/projects/{pid}", dependencies=[Depends(local_only)])
def project_delete(pid: str, confirm: bool = False):
    """Removes the project record only; documents, knowledge, chats and task history are kept. Needs confirm=true."""
    _project(pid)
    if not confirm:
        raise HTTPException(400, "Deleting a project needs your confirmation (confirm=true). Its documents and chats are kept.")
    return {"deleted": projects.delete(pid)}


@app.post("/projects/{pid}/documents", dependencies=[Depends(local_only)])
async def project_add_documents(pid: str, req: ProjectDocs):
    _project(pid)
    try:
        return await asyncio.to_thread(projects.add_documents, pid, req.names)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/projects/{pid}/documents", dependencies=[Depends(local_only)])
def project_remove_document(pid: str, name: str):
    """Removes the association only; the document stays in your knowledge index."""
    _project(pid)
    return projects.remove_document(pid, name)


@app.get("/projects/{pid}/export", dependencies=[Depends(local_only)])
async def project_export(pid: str):
    from fastapi.responses import PlainTextResponse
    p = _project(pid)
    md = await asyncio.to_thread(projects.export_markdown, p)
    safe = "".join(ch for ch in p["name"] if ch.isalnum() or ch in " -_").strip()[:50] or "project"
    return PlainTextResponse(md, media_type="text/markdown", headers={"Content-Disposition": f'attachment; filename="{safe}.md"'})


@app.get("/projects/{pid}/overview", dependencies=[Depends(local_only)])
async def project_status_overview(pid: str):
    """5.6: read-only Status overview (recorded status and its age, milestones, blockers, decisions, next actions,
    documents, recent activity, next possible actions from recorded next/issues). Nothing is edited or invented."""
    import insights
    p = _project(pid)
    known = await asyncio.to_thread(knowledge.list_sources)
    return insights.project_overview(p, mem.list_conversations(limit=1000), task_runner.load_all(), known)


# --------------------------------------------------------------------------- Desktop Agent 2.0 (5.6)
class AgentPlanIn(BaseModel):
    project_id: str = Field(..., min_length=1, max_length=40)
    workflow: Literal["status", "priorities", "docs", "unfinished", "duplicates"]


class AgentApplyIn(BaseModel):
    project_id: str = Field(..., min_length=1, max_length=40)
    run_id: str = Field(..., min_length=1, max_length=40)
    item_ids: list[str] = Field(..., min_length=1, max_length=20)
    approved: bool = False


class AgentUndoIn(BaseModel):
    run_id: str = Field(..., min_length=1, max_length=40)


@app.get("/agent/tools", dependencies=[Depends(local_only)])
def agent_tools():
    """The agent's typed tool registry (READ / REVERSIBLE / SENSITIVE) and its workflows."""
    import insights
    return {"tools": [{"name": k, "kind": v["kind"], "args": list(v["args"]), "about": v["about"]} for k, v in insights.TOOLS.items()],
            "workflows": insights.WORKFLOWS}


@app.post("/agent/plan", dependencies=[Depends(local_only)])
async def agent_plan(req: AgentPlanIn):
    """Read-only planning: sections with sources and proposals with ids. Nothing is changed."""
    import insights
    docs = await asyncio.to_thread(knowledge.list_sources)
    try:
        return insights.plan(req.project_id, req.workflow, task_runner.load_all(), docs)
    except KeyError:
        raise HTTPException(404, "Project not found.")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/agent/apply", dependencies=[Depends(local_only)])
async def agent_apply(req: AgentApplyIn):
    """Applies only the approved REVERSIBLE proposals of a plan (link a document, add a next action) and verifies each one."""
    import insights
    try:
        return await asyncio.to_thread(insights.apply, req.project_id, req.run_id, req.item_ids, req.approved)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except LookupError as e:
        if isinstance(e, KeyError):
            raise HTTPException(404, "Project not found.")
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/agent/undo", dependencies=[Depends(local_only)])
async def agent_undo(req: AgentUndoIn):
    """Reverts exactly what that run applied."""
    import insights
    try:
        return await asyncio.to_thread(insights.undo, req.run_id)
    except LookupError as e:
        if isinstance(e, KeyError):
            raise HTTPException(404, "Project not found.")
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/eval/retrieval", dependencies=[Depends(local_only)])
def eval_retrieval(k: int = Query(3, ge=1, le=10)):
    """5.6: local AI-quality check on a built-in synthetic set (no user data): precision@k of search and related documents,
    duplicate detection accuracy, latency per call, and provider failure counts (counts only)."""
    import eval_local
    return eval_local.run(k)


# 8.6 Routines: an AI task you approved, repeated on your schedule while the app is open (this computer only).
class RoutineIn(BaseModel):
    task_id: str | None = Field(None, max_length=40)
    name: str | None = Field(None, max_length=120)
    schedule: dict[str, Any] | None = None
    enabled: bool | None = None


@app.get("/routines", dependencies=[Depends(local_only)])
def routines_list():
    import routines_service
    return {"routines": routines_service.list_all()}


@app.post("/routines", dependencies=[Depends(local_only)])
def routines_create(body: RoutineIn, offset: int = Query(0, ge=-900, le=900)):
    import routines_service
    try:
        return routines_service.create(body.model_dump(exclude_unset=True), offset)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))


@app.put("/routines/{rid}", dependencies=[Depends(local_only)])
def routines_update(rid: str, body: RoutineIn, offset: int = Query(0, ge=-900, le=900)):
    import routines_service
    try:
        return routines_service.update(rid, body.model_dump(exclude_unset=True), offset)
    except KeyError:
        raise HTTPException(404, "Routine not found.")
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))


@app.delete("/routines/{rid}", dependencies=[Depends(local_only)])
def routines_delete(rid: str):
    import routines_service
    if not routines_service.delete(rid):
        raise HTTPException(404, "Routine not found.")
    return {"deleted": True}


@app.post("/routines/check", dependencies=[Depends(local_only)])
async def routines_check(offset: int = Query(0, ge=-900, le=900)):
    import routines_service
    return routines_service.check(offset)


@app.post("/routines/{rid}/run", dependencies=[Depends(local_only)])
async def routines_run(rid: str):
    import routines_service
    try:
        return routines_service.run_now(rid)
    except KeyError:
        raise HTTPException(404, "Routine not found.")


@app.get("/tasks", dependencies=[Depends(local_only)])
def task_list():
    tasks = task_runner.load_all()
    # 9.7 (C3): say when the history is full instead of dropping the oldest silently
    return {"tasks": list(reversed(tasks)), "limit": task_runner.MAX_TASKS, "full": len(tasks) >= task_runner.MAX_TASKS}


@app.post("/tasks", dependencies=[Depends(local_only)])
async def task_create(req: TaskCreate):
    model = None
    if req.model:
        try:
            model = await system.resolve_chat_model(req.model)
        except ValueError as e:
            raise HTTPException(400, str(e))
        except ConnectionError as e:
            raise _unavailable(e)
    try:
        return task_runner.create(req.template, req.request, req.source, model, req.options, req.project_id)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))


@app.get("/tasks/{task_id}", dependencies=[Depends(local_only)])
def task_get(task_id: str):
    t = task_runner.get(task_id)
    if not t:
        raise HTTPException(404, "Task not found.")
    return t


@app.post("/tasks/{task_id}/run", dependencies=[Depends(local_only)])
async def task_run(task_id: str):
    try:
        return task_runner.start(task_id)
    except KeyError:
        raise HTTPException(404, "Task not found.")
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@app.post("/tasks/{task_id}/retry/{step_id}", dependencies=[Depends(local_only)])
async def task_retry(task_id: str, step_id: str):
    try:
        return task_runner.retry_step(task_id, step_id)
    except KeyError:
        raise HTTPException(404, "Task not found.")
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/tasks/{task_id}/cancel", dependencies=[Depends(local_only)])
async def task_cancel(task_id: str):
    t = await task_runner.cancel(task_id)
    if not t:
        raise HTTPException(404, "Task not found.")
    return t


@app.delete("/tasks/{task_id}", dependencies=[Depends(local_only)])
def task_delete(task_id: str, confirm: bool = False):
    if not confirm:                       # 9.7 (C4): like projects and backups, a delete is confirmed
        raise HTTPException(400, "Confirm to delete this task (confirm=true).")
    return {"deleted": task_runner.delete(task_id)}


# --------------------------------------------------------------------------- 9.7 Agent Workspace (workflow_runner)
@app.get("/agents", dependencies=[Depends(local_only)])
def agents_list():
    return workflow_runner.agents()


@app.get("/workflows", dependencies=[Depends(local_only)])
def workflow_list():
    items = workflow_runner.load_all()
    return {"workflows": list(reversed(items)), "limit": workflow_runner.MAX_WORKFLOWS, "full": len(items) >= workflow_runner.MAX_WORKFLOWS}


@app.post("/workflows", dependencies=[Depends(local_only)])
async def workflow_create(req: WorkflowCreate):
    model = None
    if req.model:
        try:
            model = await system.resolve_chat_model(req.model)
        except ValueError as e:
            raise HTTPException(400, str(e))
        except ConnectionError as e:
            raise _unavailable(e)
    try:
        return await workflow_runner.create(req.request, req.agent, req.source_text, req.source_label, model, req.use_ai_plan)
    except ValueError as e:
        raise HTTPException(400, str(e))


def _wf_call(fn, *args):
    try:
        return fn(*args)
    except KeyError:
        raise HTTPException(404, "Workflow not found.")
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/workflows/{wid}", dependencies=[Depends(local_only)])
def workflow_get(wid: str):
    w = workflow_runner.get(wid)
    if not w:
        raise HTTPException(404, "Workflow not found.")
    return w


@app.post("/workflows/{wid}/start", dependencies=[Depends(local_only)])
async def workflow_start(wid: str):
    return _wf_call(workflow_runner.start, wid)


@app.post("/workflows/{wid}/pause", dependencies=[Depends(local_only)])
async def workflow_pause(wid: str):
    return _wf_call(workflow_runner.pause, wid)


@app.post("/workflows/{wid}/resume", dependencies=[Depends(local_only)])
async def workflow_resume(wid: str):
    return _wf_call(workflow_runner.start, wid)


@app.post("/workflows/{wid}/retry/{step_id}", dependencies=[Depends(local_only)])
async def workflow_retry(wid: str, step_id: str):
    return _wf_call(workflow_runner.retry, wid, step_id)


@app.post("/workflows/{wid}/approve/{step_id}", dependencies=[Depends(local_only)])
async def workflow_approve(wid: str, step_id: str, req: WorkflowApproveIn):
    return _wf_call(workflow_runner.approve, wid, step_id, req.approved)


@app.post("/workflows/{wid}/cancel", dependencies=[Depends(local_only)])
async def workflow_cancel(wid: str):
    try:
        return await workflow_runner.cancel(wid)
    except KeyError:
        raise HTTPException(404, "Workflow not found.")
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@app.delete("/workflows/{wid}", dependencies=[Depends(local_only)])
def workflow_delete(wid: str, confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Confirm to delete this workflow (confirm=true).")
    return {"deleted": _wf_call(workflow_runner.delete, wid)}


@app.post("/tasks/{task_id}/save", dependencies=[Depends(local_only)])
async def task_save(task_id: str, req: TaskSave):
    """Saves one finished result to Knowledge. Requires confirm=true (an explicit choice); never personal memory."""
    if not req.confirm:
        raise HTTPException(400, "Saving to Knowledge needs your confirmation (confirm=true).")
    try:
        return await asyncio.to_thread(task_runner.save_to_knowledge, task_id, req.step)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(409, str(e))


# --------------------------------------------------------------------------- News Center (dev.8)
class NewsAiRequest(BaseModel):
    mode: Literal["briefing", "summarize", "explain"] = "briefing"
    category: str | None = Field(None, max_length=30)
    query: str | None = Field(None, max_length=120)
    article_id: str | None = Field(None, max_length=64)
    search_ok: bool = False                                   # 9.3 B.1: the owner confirmed searching Google News for `query`
    model: str | None = Field(None, max_length=200)


@app.get("/news/categories")
def news_categories():
    c = news_center.catalog()
    return {"categories": [{"id": x["id"], "label": x["label"], "glyph": x.get("glyph", ""), "local": bool(x.get("local")),
                            "publishers": [f["publisher"] for f in x.get("feeds", [])]} for x in c["categories"]],
            "prefs": news_center.prefs()}


@app.get("/news/article/{article_id}")
async def news_article(article_id: str, model: str | None = None, summarize: bool = True):
    """In-app reading of one story: its own text (when the publisher's page is readable) and a summary of exactly that
    text on the local model. Opening a story never opens the publisher's site; that is the reader's second Read more."""
    m = None
    if model:
        try:
            m = await system.resolve_chat_model(model)
        except ValueError as e:
            raise HTTPException(400, str(e))
        except ConnectionError as e:
            raise _unavailable(e)
    if summarize:
        await system.note_chat_model(m or system.active_models()["llm"])
    try:
        return await news_center.read_article(article_id[:80], m, summarize)
    except KeyError:
        raise HTTPException(404, "That story isn't in the current list any more. Refresh News and open it again.")


@app.get("/news/feed")
async def news_feed(category: str = "foryou", refresh: bool = False):
    return await news_center.feed(category[:30], refresh)


@app.get("/news/search")
async def news_search(q: str = "", ok: bool = False):
    import realtime
    realtime.CONSENT.set("ok" if ok else None)               # 9.3 B.1: "Ask every time" needs the owner's OK for typed words
    return await news_center.search(q)


@app.put("/news/prefs", dependencies=[Depends(local_only)])
def news_prefs(p: dict):
    return news_center.save_prefs(p)


@app.post("/news/ai")
async def news_ai(req: NewsAiRequest):
    """Briefing / summary / explanation on the local model, from the stories already retrieved (no tools, history or memory)."""
    import realtime
    realtime.CONSENT.set("ok" if req.search_ok else None)
    src = (await news_center.search(req.query)) if req.query else (news_center.cached(f"cat-{req.category or 'foryou'}") or {})
    articles = src.get("articles", [])
    if req.article_id:
        articles = [a for a in articles if a["id"] == req.article_id]
        if not articles:
            raise HTTPException(404, "That story isn't in the current list any more. Refresh News and try again.")
    model = None
    if req.model:
        try:
            model = await system.resolve_chat_model(req.model)
        except ValueError as e:
            raise HTTPException(400, str(e))
        except ConnectionError as e:
            raise _unavailable(e)
    await system.note_chat_model(model or system.active_models()["llm"])   # News AI also keeps one chat model in memory
    try:
        return await news_center.ai(req.mode, articles, model)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise _unavailable(e)


@app.post("/generate-question")
async def generate_question(req: QuestionRequest):
    exclude = list(req.exclude)
    if req.user_id:
        exclude += await asyncio.to_thread(db.seen_items, req.user_id, "interview_view")
    await system.note_chat_model(system.active_models()["llm"])   # one chat model in memory, whichever feature uses it
    try:
        return {"questions": await generators.generate_questions(req.category, req.difficulty, req.count, exclude)}
    except GenerationError as e:
        raise _unavailable(e)


@app.post("/generate-mcq")
async def generate_mcq(req: MCQRequest):
    exclude = list(req.exclude)
    if req.user_id:
        exclude += await asyncio.to_thread(db.seen_items, req.user_id, "mcq")
    await system.note_chat_model(system.active_models()["llm"])
    try:
        return {"mcqs": await generators.generate_mcqs(req.category, req.count, exclude)}
    except GenerationError as e:
        raise _unavailable(e)


# --------------------------------------------------------------------------- voice
async def _read_audio(file: UploadFile) -> bytes:
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty audio file")
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "Audio clip too large (max 25 MB)")
    return data


def _voice_error(e: Exception) -> HTTPException:
    """7.1: a missing speech model is a clear, actionable 409 (never a raw library error or a hidden download)."""
    import transcribe as tr
    if isinstance(e, tr.NotInstalled):
        return HTTPException(409, str(e))
    return _unavailable(e)


@app.get("/voice/status")
async def voice_status():
    """7.1: the local speech engine: library present, model installed (checked offline), download size and progress."""
    import transcribe as tr
    return await asyncio.to_thread(tr.status)


class VoiceDownloadIn(BaseModel):
    confirm: bool = False


@app.post("/voice/model/download", dependencies=[Depends(local_only)])
async def voice_model_download(req: VoiceDownloadIn):
    """7.1: downloads the local speech model ONLY when the user confirmed it (the size is shown first). Runs in the background;
    poll GET /voice/status. From this computer only."""
    import transcribe as tr
    if not req.confirm:
        raise HTTPException(400, f"Confirm the download first: about {tr.SIZES_MB.get(tr.model_name(), '?')} MB from Hugging Face.")
    try:
        return await asyncio.to_thread(tr.download)
    except RuntimeError as e:
        raise HTTPException(503, str(e))


class VoiceModelIn(BaseModel):
    model: Literal["base", "small", "medium"]


@app.put("/voice/model", dependencies=[Depends(local_only)])
async def voice_model_choose(req: VoiceModelIn):
    """8.13: chooses the speech model (Standard, More accurate, Most accurate). Nothing is downloaded here: a model that isn't
    on this computer yet is downloaded only after the user presses Download (POST /voice/model/download, size shown)."""
    import transcribe as tr
    return await asyncio.to_thread(tr.set_model, req.model)


# --------------------------------------------------------------------------- 10.3 P1: Personal Vocabulary (this computer only)
class VocabIn(BaseModel):
    term: str = Field(..., min_length=1, max_length=60)
    sounds_like: list[str] = Field(default_factory=list, max_length=5)
    lang: Literal["en", "hi", "hinglish"] = "en"


@app.get("/voice/vocab", dependencies=[Depends(local_only)])
def vocab_list():
    """The user's own words for speech recognition: given to the more accurate local models as a hint, and used to correct
    words after recognition (every change is shown). Stays on this computer; never synced or sent anywhere."""
    import voice_vocab
    import vocab_core
    return {"entries": voice_vocab.load(), "max": vocab_core.MAX_ENTRIES, "hint_limit": vocab_core.HINT_LIMIT}


@app.post("/voice/vocab", dependencies=[Depends(local_only)])
def vocab_add(req: VocabIn):
    import voice_vocab
    try:
        return voice_vocab.add(req.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.put("/voice/vocab/{eid}", dependencies=[Depends(local_only)])
def vocab_update(eid: str, req: VocabIn):
    import voice_vocab
    try:
        return voice_vocab.update(eid[:16], req.model_dump())
    except KeyError:
        raise HTTPException(404, "That word is no longer in your vocabulary.")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/voice/bench/clips", dependencies=[Depends(local_only)])
def bench_clips():
    """10.3 (P4): the benchmark sentences and the clips recorded on this computer (counts per language, latest 50)."""
    import voice_bench_store as vb
    return {"sentences": vb.sentences(), **vb.summary()}


@app.post("/voice/bench/clips", dependencies=[Depends(local_only)])
async def bench_clip_add(file: UploadFile = File(...), sentence_id: str = Form(..., max_length=20), reference: str = Form(..., max_length=600),
                         speaker: str = Form(..., max_length=3), speed: str = Form("normal", max_length=8), noise: str = Form("quiet", max_length=12)):
    """10.3 (P4): saves one benchmark clip with its exact reference (stays on this computer; never uploaded or backed up)."""
    import voice_bench_store as vb
    audio = await file.read(vb.MAX_BYTES + 1)
    try:
        return vb.save(audio, file.content_type or "", sentence_id, reference, speaker, speed, noise)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/voice/bench/clips/{cid}", dependencies=[Depends(local_only)])
def bench_clip_delete(cid: str):
    import voice_bench_store as vb
    if not vb.delete(cid[:80]):
        raise HTTPException(404, "That clip is no longer there.")
    return {"deleted": True}


@app.delete("/voice/vocab/{eid}", dependencies=[Depends(local_only)])
def vocab_delete(eid: str):
    import voice_vocab
    if not voice_vocab.delete(eid[:16]):
        raise HTTPException(404, "That word is no longer in your vocabulary.")
    return {"deleted": True}


# --------------------------------------------------------------------------- 7.1.0-dev.2: wake phrase (Windows, this computer only)
class WakeIn(BaseModel):
    enabled: bool | None = None
    confirm: bool = False
    use_name: bool | None = None
    phrase: str | None = Field(None, max_length=40)
    name_only: bool | None = None
    sensitivity: Literal["low", "medium", "high"] | None = None
    engine: Literal["windows", "vosk"] | None = None            # 8.11


@app.get("/voice/wake", dependencies=[Depends(local_only)])
def wake_status(visible: bool = False):
    """Wake-phrase settings and engine state. The open page calls this about once a second with visible=1: the engine runs
    only while an Abhify.AI page on this computer is visible."""
    import wakeword
    wakeword.ENGINE.heartbeat(visible)
    return wakeword.ENGINE.status()


@app.put("/voice/wake", dependencies=[Depends(local_only)])
def wake_update(req: WakeIn):
    """Turning the wake phrase on needs confirm=true (the page explains microphone use first). Off by default; after an update
    it waits for a new confirmation."""
    import wakeword
    from version import __version__
    ch = req.model_dump(exclude_none=True, exclude={"confirm"})
    if req.phrase is not None:
        ch["phrase"] = " ".join(req.phrase.split())
    if req.enabled:
        if not req.confirm:
            raise HTTPException(400, "Confirm first: the microphone listens for the wake phrase while an Abhify.AI page is open.")
        engine = ch.get("engine") or wakeword.settings().get("engine")
        if engine == "vosk":                                      # 8.11: the downloaded Vosk engine
            import wake_vosk
            if not wake_vosk.installed():
                raise HTTPException(409, "Download the Vosk engine and model first (about 53 MB).")
        else:
            av = wakeword.availability()
            if not av["supported"]:
                raise HTTPException(409, av["why"])
        bad = wakeword.compatibility(wakeword.phrases({**wakeword.settings(), **ch}))
        if bad:
            raise HTTPException(400, bad)
        ch["confirmed_version"] = __version__
    try:
        wakeword.save(ch)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if req.enabled is False:
        wakeword.ENGINE.shutdown()
    return wakeword.ENGINE.status()


@app.post("/voice/wake/pause", dependencies=[Depends(local_only)])
def wake_pause():
    """Stop listening now (until Resume or the next app start); the setting stays on."""
    import wakeword
    wakeword.ENGINE.paused_until = float("inf")
    wakeword.ENGINE._stop("paused")
    return wakeword.ENGINE.status()


# --------------------------------------------------------------------------- 8.11 Vosk wake word (download on request; audio from the page)
class VoskDownloadIn(BaseModel):
    confirm: bool = False


@app.get("/voice/wake/vosk", dependencies=[Depends(local_only)])
def wake_vosk_status():
    import wake_vosk
    return wake_vosk.status()


@app.post("/voice/wake/vosk/download", dependencies=[Depends(local_only)])
def wake_vosk_download(req: VoskDownloadIn):
    """Downloads the Vosk engine (PyPI, 14 MB) and the small English model (alphacephei.com, 41 MB); both SHA-256 checked."""
    import wake_vosk
    if not req.confirm:
        raise HTTPException(400, "Confirm the download first (about 53 MB from pypi.org and alphacephei.com).")
    return wake_vosk.download()


@app.delete("/voice/wake/vosk", dependencies=[Depends(local_only)])
def wake_vosk_remove():
    import wake_vosk
    import wakeword
    if wakeword.settings().get("engine") == "vosk":
        wakeword.save({"engine": "windows", "enabled": False})
    return wake_vosk.remove()


@app.get("/voice/wake/vosk/check", dependencies=[Depends(local_only)])
async def wake_vosk_check():
    """Which wake phrases the Vosk model can hear, and the spelling it listens for (e.g. Abhi → abby)."""
    import wake_vosk
    import wakeword
    if not wake_vosk.installed():
        raise HTTPException(409, "Download the Vosk engine and model first.")
    forms = await asyncio.to_thread(wake_vosk.spoken, wakeword.phrases(), wake_vosk.known_word)
    return {"phrases": [{"phrase": p, "heard_as": f} for p, f in forms.items()]}


@app.websocket("/voice/wake/stream")
async def wake_vosk_stream(ws: WebSocket, test: bool = False):
    """The visible Abhify page streams its microphone here (16 kHz mono 16-bit PCM, ~100 ms per message) while the Vosk wake
    word is on. Recognised in memory and dropped: nothing is stored, logged or forwarded. This computer only, same origin."""
    import wake_vosk
    import wakeword
    origin = ws.headers.get("origin")
    own = origin is None or origin.split("://", 1)[-1].rstrip("/") == (ws.headers.get("host") or "")
    if not (companion.is_local_request(ws) and own):
        await ws.close(code=1008)
        return
    await ws.accept()
    want, why = wakeword.ENGINE.vosk_wanted()
    if not test and not want:
        await ws.send_json({"type": "stopped", "why": why}); await ws.close(); return
    if not wake_vosk.installed():
        await ws.send_json({"type": "stopped", "why": "vosk_missing"}); await ws.close(); return
    cfg = wakeword.settings()
    try:
        sess = await asyncio.to_thread(wake_vosk.Session, wakeword.phrases(cfg), cfg["sensitivity"])
    except Exception as e:  # noqa: BLE001 - reported to the page
        await ws.send_json({"type": "error", "message": str(e) if isinstance(e, ValueError) else "The Vosk engine couldn't start."}); await ws.close(); return
    wakeword.ENGINE.vosk_live += 0 if test else 1
    await ws.send_json({"type": "ready", "heard_as": sorted(sess.forms)})
    n = 0
    try:
        while True:
            pcm = await ws.receive_bytes()
            if len(pcm) > 64000:
                continue
            hit = sess.feed(pcm)                                   # a few ms per 100 ms of audio
            if hit:
                det = {"phrase": hit} if test else wakeword.ENGINE.note_detection(hit)
                await ws.send_json({"type": "wake", **det})
                break
            n += 1
            if not test and n % 10 == 0 and not wakeword.ENGINE.vosk_wanted()[0]:
                await ws.send_json({"type": "stopped", "why": wakeword.ENGINE.vosk_wanted()[1]})
                break
    except Exception:  # noqa: BLE001 - the page closed or went away
        pass
    finally:
        wakeword.ENGINE.vosk_live -= 0 if test else 1
        sess.close()
        try:
            await ws.close()
        except Exception:  # noqa: BLE001
            pass


@app.post("/voice/wake/resume", dependencies=[Depends(local_only)])
def wake_resume():
    """The page finished the interaction that a detection started: listen for the wake phrase again."""
    import wakeword
    wakeword.ENGINE.resume()
    return wakeword.ENGINE.status()


class WakeTestIn(BaseModel):
    phrase: str | None = Field(None, max_length=40)
    seconds: float = Field(8.0, ge=3, le=15)


@app.post("/voice/wake/test", dependencies=[Depends(local_only)])
async def wake_test(req: WakeTestIn):
    """"Test my wake phrase": listens for a few seconds and says whether the phrase was recognised. Nothing is kept."""
    import wakeword
    av = wakeword.availability()
    if not av["supported"]:
        raise HTTPException(409, av["why"])
    ph = [" ".join(req.phrase.split())] if req.phrase else wakeword.phrases()
    bad = wakeword.compatibility(ph)
    if bad:
        raise HTTPException(400, bad)
    return await asyncio.to_thread(wakeword.test_live, ph, req.seconds, wakeword.settings()["sensitivity"])


@app.post("/transcribe")
async def transcribe_audio(file: UploadFile = File(...), language: str | None = Form(None), hint: str | None = Form(None, max_length=8)):
    from transcribe import transcribe
    audio = await _read_audio(file)
    try:
        return await asyncio.to_thread(transcribe, audio, language, hint)
    except Exception as e:
        raise _voice_error(e)


# 8.9: natural voice (Piper, on this computer). Engine and voices download only on request (owner decision); verified by SHA-256.
class NaturalSpeakIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    gender: Literal["female", "male"] = "female"
    lang: Literal["auto", "hi", "en"] = "auto"
    rate: float = Field(1.0, ge=0.5, le=2.0)
    voice: str | None = Field(None, max_length=40)            # 8.12: a chosen natural voice (e.g. "en-gb-male")


@app.get("/voice/natural", dependencies=[Depends(local_only)])
def natural_status():
    import natural_voice
    return natural_voice.status()


@app.post("/voice/natural/download/{vid}", dependencies=[Depends(local_only)])
def natural_download(vid: str):
    import natural_voice
    try:
        return natural_voice.download(vid)
    except KeyError:
        raise HTTPException(404, "Unknown voice.")


@app.post("/voice/natural/import", dependencies=[Depends(local_only)])
async def natural_import(file: UploadFile = File(...)):
    """8.11.1: a natural-voice file downloaded in the browser (when this network blocks the app's own download). Used only if
    its SHA-256 matches a published file (engine wheel, voice .onnx or .onnx.json)."""
    import tempfile
    import natural_voice
    tmp = Path(tempfile.mkdtemp(prefix="abhify-nv-")) / "upload.bin"
    try:
        size = 0
        with open(tmp, "wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > 80 * 1024 * 1024:
                    raise HTTPException(400, "This file is larger than any natural-voice file.")
                f.write(chunk)
        try:
            return await asyncio.to_thread(natural_voice.import_file, tmp)
        except ValueError as e:
            raise HTTPException(400, str(e))
    finally:
        import shutil
        shutil.rmtree(tmp.parent, ignore_errors=True)


@app.delete("/voice/natural/{vid}", dependencies=[Depends(local_only)])
def natural_remove(vid: str):
    import natural_voice
    try:
        return natural_voice.remove(vid)
    except KeyError:
        raise HTTPException(404, "Unknown voice.")


@app.post("/voice/natural/speak", dependencies=[Depends(local_only)])
async def natural_speak(body: NaturalSpeakIn):
    import natural_voice
    vid = natural_voice.pick(body.text, body.gender, body.lang, body.voice)
    if not vid:
        raise HTTPException(409, "No natural voice is downloaded yet. Download one in Settings → Voice.")
    try:
        wav = await asyncio.to_thread(natural_voice.speak, body.text, vid, body.rate)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(409, str(e))
    return Response(content=wav, media_type="audio/wav", headers={"X-Voice": vid, "Cache-Control": "no-store"})


# 8.7: transcribe an audio or video file with the local speech model (this computer only; the file is not kept).
@app.post("/media/transcribe", dependencies=[Depends(local_only)])
async def media_transcribe(file: UploadFile = File(...), language: str | None = Form(None, max_length=8),
                           scenes: bool = Form(False), describe: bool = Form(False)):
    import transcribe as tr
    name = Path(file.filename or "recording").name
    if language and not re.fullmatch(r"[a-z]{2,3}", language):
        raise HTTPException(400, "Use a language code like en, hi or de, or leave it empty to detect the language.")
    if Path(name).suffix.lower() not in tr.MEDIA_EXT:
        raise HTTPException(415, "Choose an audio or video file (for example .mp3, .m4a, .wav, .mp4, .mkv, .mov or .webm).")
    folder = lfs.cache_dir() / "media"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"upload-{uuid.uuid4().hex}{Path(name).suffix.lower()}"
    size = 0
    try:
        with open(tmp, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > tr.MEDIA_MAX_MB * 1024 * 1024:
                    raise HTTPException(413, f"File too large (max {tr.MEDIA_MAX_MB} MB).")
                out.write(chunk)
        if not size:
            raise HTTPException(400, "The file is empty.")
        try:
            result = await asyncio.to_thread(tr.transcribe_media, str(tmp), name, language or None)
            if scenes and Path(name).suffix.lower() in video_scenes.VIDEO_EXT:      # 9.9 (D9): off by default, per video
                result["scenes"], result["scene_note"] = await _video_scenes(str(tmp), describe)
            return result
        except tr.NotInstalled as e:
            raise HTTPException(409, str(e))
        except HTTPException:
            raise
        except Exception as e:                                  # an unreadable or damaged file, or no sound track
            log.warning("Media transcription failed: %s", type(e).__name__)
            raise HTTPException(422, f"This file couldn't be read as audio ({type(e).__name__}). Try another file or format.")
    finally:
        tmp.unlink(missing_ok=True)                             # only our own temporary copy


async def _video_scenes(path: str, describe: bool) -> tuple[list[dict], str | None]:
    """9.9 (D9): the video's scenes (keyframes only) and, when asked, one line per scene from the image model."""
    try:
        r = await asyncio.to_thread(video_scenes.scenes, path, video_scenes.DESCRIBE_MAX if describe else 0)
    except Exception as e:                                       # the sound track was read; scenes are optional
        log.warning("Video scenes failed: %s", type(e).__name__)
        return [], f"Scenes couldn't be read from this video ({type(e).__name__})."
    note = None
    if describe and r["scenes"]:
        note = (await video_scenes.describe(r))["note"]
    return r["scenes"], note


# 10.0 dev.4: Integrations: every outside connection, its state, last use and how to turn it off (with its own route).
@app.get("/integrations", dependencies=[Depends(local_only)])
def integrations_status():
    return integrations.status()


@app.get("/integrations/activity", dependencies=[Depends(local_only)])
def integrations_activity(limit: int = Query(100, ge=1, le=500)):
    return {"items": integrations.activity(limit)}


# 10.0 dev.2: Running now: everything working in the background, with how to cancel each (read-only).
@app.get("/running", dependencies=[Depends(local_only)])
def running_now():
    return running.summary()


# 9.9 dev.5: "Chart this": a CSV, TSV, text or Excel file into table rows (the page draws the chart); nothing is stored.
@app.post("/media/chart", dependencies=[Depends(local_only)])
async def media_chart(file: UploadFile = File(...)):
    data = await file.read(chart_files.MAX_BYTES + 1)
    try:
        return await asyncio.to_thread(chart_files.read, Path(file.filename or "table.csv").name, data)
    except ValueError as e:
        raise HTTPException(422, str(e))


# 9.9 dev.3 (D7): the transcript library: text and times only, never audio; behind media.transcripts.local.
class TranscriptIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=300)
    segments: list[dict] = Field(..., min_length=1, max_length=20000)
    language: str | None = Field(None, max_length=16)
    duration: float | None = Field(None, ge=0, le=86400 * 2)
    scenes: list[dict] | None = Field(None, max_length=500)


class TranscriptRename(BaseModel):
    name: str = Field(..., min_length=1, max_length=300)


def _transcript_error(e: Exception) -> HTTPException:
    if isinstance(e, transcripts.NotAllowed):
        return HTTPException(403, str(e))
    if isinstance(e, transcripts.NotFound):
        return HTTPException(404, str(e))
    return HTTPException(422, str(e))


@app.get("/transcripts", dependencies=[Depends(local_only)])
async def transcripts_list():
    return {"allowed": transcripts.allowed(), "items": await asyncio.to_thread(transcripts.items)}


@app.post("/transcripts", dependencies=[Depends(local_only)])
async def transcripts_save(body: TranscriptIn):
    try:
        segs = [{"start": float(x.get("start") or 0), "end": float(x.get("end") or 0), "text": str(x.get("text") or "")[:5000]} for x in body.segments]
        scenes = [{"start": float(x.get("start") or 0), "end": float(x.get("end") or 0), "text": str(x.get("text") or "")} for x in (body.scenes or [])]
        return await asyncio.to_thread(transcripts.save, body.name, segs, source="whisper", fmt="whisper", language=body.language,
                                       duration=body.duration, scenes=scenes)
    except (transcripts.NotAllowed, ValueError, TypeError) as e:
        raise _transcript_error(e)


@app.post("/transcripts/import", dependencies=[Depends(local_only)])
async def transcripts_import(file: UploadFile = File(...)):
    data = await file.read(transcripts.MAX_IMPORT_BYTES + 1)
    try:
        return await asyncio.to_thread(transcripts.import_text, Path(file.filename or "transcript.txt").name, data)
    except (transcripts.NotAllowed, ValueError) as e:
        raise _transcript_error(e)


@app.get("/transcripts/{tid}", dependencies=[Depends(local_only)])
async def transcripts_get(tid: str):
    try:
        return await asyncio.to_thread(transcripts.get, tid)
    except transcripts.NotFound as e:
        raise _transcript_error(e)


@app.get("/transcripts/{tid}/search", dependencies=[Depends(local_only)])
async def transcripts_search(tid: str, q: str = Query(..., min_length=1, max_length=200)):
    try:
        return {"matches": await asyncio.to_thread(transcripts.search, tid, q)}
    except transcripts.NotFound as e:
        raise _transcript_error(e)


@app.get("/transcripts/{tid}/export", dependencies=[Depends(local_only)])
async def transcripts_export(tid: str, fmt: str = Query("md", pattern="^(srt|vtt|md)$")):
    try:
        name, mime, text = await asyncio.to_thread(transcripts.export, tid, fmt)
    except (transcripts.NotFound, ValueError) as e:
        raise _transcript_error(e)
    from urllib.parse import quote
    return Response(content=text.encode("utf-8"), media_type=f"{mime}; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}", "Cache-Control": "no-store"})


@app.put("/transcripts/{tid}", dependencies=[Depends(local_only)])
async def transcripts_rename(tid: str, body: TranscriptRename):
    try:
        return await asyncio.to_thread(transcripts.rename, tid, body.name)
    except transcripts.NotFound as e:
        raise _transcript_error(e)


@app.delete("/transcripts/{tid}", dependencies=[Depends(local_only)])
async def transcripts_delete(tid: str, confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Add confirm=true to delete this transcript.")
    try:
        return {"deleted": await asyncio.to_thread(transcripts.delete, tid)}
    except transcripts.NotFound as e:
        raise _transcript_error(e)


@app.post("/voice")
async def voice(request: Request, file: UploadFile = File(...), thread_id: str | None = Form(None),
                language: str | None = Form(None)):
    guest = companion.role_of(request) == "member"
    from transcribe import transcribe
    audio = await _read_audio(file)
    try:
        tr = await asyncio.to_thread(transcribe, audio, language)
    except Exception as e:
        raise _voice_error(e)
    if not tr["text"]:
        return {"transcript": "", "answer": "I didn't catch that. Please try again.", "thread_id": thread_id}
    try:
        result = await (run_agent(tr["text"], None, guest=True) if guest else run_agent(tr["text"], thread_id))
    except Exception as e:
        raise _unavailable(e)
    return {"transcript": tr["text"], "thread_id": result["conversation_id"], **result}


# --------------------------------------------------------------------------- knowledge base
@app.post("/knowledge/upload")
async def upload_knowledge(file: UploadFile = File(...), background: bool = False):
    name = Path(file.filename or "upload").name
    if Path(name).suffix.lower() not in knowledge.UPLOAD_TYPES:                     # 10.5.0 (X1): + Word, Excel, PowerPoint
        raise HTTPException(415, "Only PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), .txt and .md files are supported")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File too large (max {settings.max_upload_mb} MB)")
    if background:                                                         # 8.13: returns at once; GET /knowledge/upload/jobs/{id}
        return knowledge.start_upload_job(data, name)
    try:
        r = await asyncio.to_thread(knowledge.add_upload, data, name)
    except Exception as e:
        raise _unavailable(e)
    if r["chunks"] == 0:
        import ocr_service
        raise HTTPException(422, "No text could be extracted. " + ("No text was recognised in the scanned pages." if ocr_service.allowed() else
                            "Scanned PDFs: turn on \"Read text in images\" in Settings → Privacy Center, then upload again."))
    return {**r, "total_chunks": await asyncio.to_thread(knowledge.count)}


@app.get("/knowledge/upload/jobs")
def knowledge_upload_jobs():
    """8.13: uploads being indexed in the background (and those finished in the last hour)."""
    return {"jobs": [_job_out(j) for j in knowledge.UPLOAD_JOBS.values()]}


@app.get("/knowledge/upload/jobs/{jid}")
def knowledge_upload_job(jid: str):
    j = knowledge.UPLOAD_JOBS.get(jid)
    if not j:
        raise HTTPException(404, "Unknown upload.")
    return _job_out(j)


def _job_out(j: dict) -> dict:
    out = knowledge.public_job(j)
    if j.get("exc") is not None:
        out["error"] = friendly_upstream(j["exc"])                       # the same plain sentences as everywhere else
    return out


@app.get("/knowledge")
async def list_knowledge(request: Request):
    return {"documents": _public_docs(request, await asyncio.to_thread(db.list_documents)),
            "chunks": await asyncio.to_thread(knowledge.count)}


# ---- watched knowledge folder (M2)
def _index_info() -> dict:
    k = lfs.load_settings()["knowledge"]
    return {"collection": knowledge.active_collection(), "index_embed_model": knowledge.index_embed_model(),
            "configured_embed_model": knowledge.configured_embed_model(),
            "rebuild_required": knowledge.rebuild_required(), "rebuild": dict(knowledge.REBUILD),
            "previous_collections": k.get("previous_collections", []), "watcher_enabled": k.get("watcher_enabled"),
            "default_folder": str(lfs.default_knowledge_dir())}


@app.get("/knowledge/status")
async def knowledge_status(request: Request):
    st = await asyncio.to_thread(watcher.status)
    st["folder"] = st["folder"] or str(lfs.knowledge_folder())
    out = {**st, **await asyncio.to_thread(_index_info), "chunks": await asyncio.to_thread(knowledge.count)}
    if companion.is_remote(request):                 # folder name only; no user-profile paths
        out.update(folder=companion.public_name(out["folder"]), default_folder=None,
                   last_error=companion.redact_text(out.get("last_error")))
    return out


@app.delete("/knowledge/documents/{name}", dependencies=[Depends(local_only)])
async def delete_knowledge_upload(name: str, confirm: bool = False):
    """7.2.1: delete a document added through the app: removed from search and answers now, the file kept in Trash for
    7 days. Files from the watched folder are removed by deleting them from that folder."""
    if not confirm:
        raise HTTPException(400, "Add confirm=true to delete this document.")
    try:
        return await asyncio.to_thread(knowledge.delete_upload, name)
    except KeyError:
        raise HTTPException(404, "No uploaded document with that name (files from the watched folder are removed by deleting them there).")


@app.get("/knowledge/files")
async def knowledge_files(request: Request, status: str | None = None, source: str | None = "watcher"):
    return {"files": _public_docs(request, await asyncio.to_thread(db.list_documents, source, status))}


@app.put("/knowledge/folder", dependencies=[Depends(local_only)])
async def set_knowledge_folder(f: FolderIn):
    try:
        folder = lfs.validate_knowledge_folder(Path(f.path))
    except ValueError as e:
        raise HTTPException(400, str(e))
    old = lfs.knowledge_folder()
    was_running = watcher.running
    await asyncio.to_thread(watcher.stop)
    if not await asyncio.to_thread(watcher.drain):           # never remove docs while one is still being written
        if was_running:
            await asyncio.to_thread(_start_watcher)          # nothing changed: keep watching the old folder
        raise HTTPException(409, "The watcher is still finishing a large file. Try again in a moment.")
    lfs.update_settings(knowledge={"folder": str(folder)})
    # Files from the previous folder are no longer inside the knowledge folder: remove their chunks.
    removed = 0
    if folder != old.resolve():
        for d in await asyncio.to_thread(db.list_documents, "watcher"):
            await asyncio.to_thread(document_indexer.remove_file, d["path_key"])
            removed += 1
    if was_running:
        await asyncio.to_thread(_start_watcher)
    return {"folder": str(folder), "removed_from_old_folder": removed, "watching": watcher.running}


@app.post("/knowledge/watcher/start", dependencies=[Depends(local_only)])
async def start_watcher():
    try:
        st = await asyncio.to_thread(_start_watcher)
    except ValueError as e:
        raise HTTPException(400, str(e))
    lfs.update_settings(knowledge={"watcher_enabled": True})
    return st


@app.post("/knowledge/watcher/stop", dependencies=[Depends(local_only)])
async def stop_watcher():
    await asyncio.to_thread(watcher.stop)
    lfs.update_settings(knowledge={"watcher_enabled": False})
    return watcher.status()


@app.post("/knowledge/watcher/pause", dependencies=[Depends(local_only)])
def pause_watcher():
    watcher.pause()
    return watcher.status()


@app.post("/knowledge/watcher/resume", dependencies=[Depends(local_only)])
def resume_watcher():
    watcher.resume()
    return watcher.status()


@app.post("/knowledge/rescan", dependencies=[Depends(local_only)])
def rescan_knowledge():
    if not watcher.running:
        raise HTTPException(409, "Start the watcher first")
    watcher.request_rescan()
    return watcher.status()


@app.post("/knowledge/retry", dependencies=[Depends(local_only)])
def retry_knowledge(doc_id: int | None = None):
    n = watcher.retry_failed(doc_id)
    return {"reset": n, **watcher.status()}


@app.post("/knowledge/rebuild", dependencies=[Depends(local_only)])
async def rebuild_knowledge(c: ConfirmIn):
    if not c.confirm:
        raise HTTPException(400, "Rebuilding re-embeds every document; send confirm=true")
    if knowledge.REBUILD.get("status") == "running":
        raise HTTPException(409, "A rebuild is already running")
    was_running = watcher.running
    watcher.pause()

    def job():
        try:
            knowledge.rebuild_index()
        finally:
            if was_running:
                watcher.resume()
                watcher.request_rescan()
    asyncio.get_running_loop().run_in_executor(None, job)
    return {"started": True, "model": knowledge.configured_embed_model()}


@app.post("/knowledge/rebuild/cleanup", dependencies=[Depends(local_only)])
def cleanup_old_indexes():
    return {"removed": knowledge.delete_previous_collections()}


# --------------------------------------------------------------------------- progress
@app.get("/progress/{user_id}")
def progress(user_id: str):
    return db.get_summary(user_id)


@app.post("/progress")
def record_progress(ev: ProgressEvent):
    db.record_event(ev.user_id, ev.kind, ev.category, ev.correct, ev.item)
    return db.get_summary(ev.user_id)


# --------------------------------------------------------------------------- memory & preferences
@app.get("/memory")
def memories():
    import memory_checks
    d, now = mem._load_meta(), mem._now_ms()
    rows = [mem.with_details(m, d) for m in mem.list_memories()]
    return {"memories": [{**m, "why": memory_checks.why_useful(m, now)} for m in rows], "enabled": db.get_prefs()["memory_enabled"]}


# 7.3.3: weekly "What Abhi learned about me" review and per-memory history (no content in the history)
@app.get("/memory/review")
def memory_review_state():
    return mem.review_state()


@app.post("/memory/review/done")
def memory_review_done():
    mem.close_review()
    return {"closed": True}


@app.post("/memory/review/keep")
def memory_review_keep(k: MemoryKeepIn):
    """9.6 dev.3: "Keep both" / "Keep it": this finding is not suggested again. Nothing else changes."""
    mem.dismiss_finding(k.key)
    return mem.review_state()


@app.get("/memory/{memory_id}/history")
def memory_history(memory_id: int):
    return {"events": mem.history(memory_id)}


@app.post("/memory")
def add_memory(m: MemoryIn):
    try:
        return mem.add_memory(m.content, m.category, source="user", pinned=m.pinned)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.patch("/memory/{memory_id}")
def edit_memory(memory_id: int, m: MemoryPatch):
    try:
        out = mem.update_memory(memory_id, m.content, m.category, m.pinned)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not out:
        raise HTTPException(404, "Memory not found")
    if m.purpose is not None or m.keep_days is not None:
        out = mem.set_details(memory_id, m.purpose, m.keep_days)
    return mem.with_details(out) if "created_ms" not in out else out


@app.delete("/memory/{memory_id}")
def remove_memory(memory_id: int):
    if not mem.delete_memory(memory_id):
        raise HTTPException(404, "Memory not found")
    return {"deleted": memory_id}


@app.delete("/memory", dependencies=[Depends(local_only)])      # 10.1 (C5b): delete ALL only on this computer
def remove_all_memories(confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Add ?confirm=true to delete all memories")
    return {"deleted": mem.delete_all_memories()}


# --------------------------------------------------------------------------- 7.3 M1: Privacy Center (unified consent)
class ConsentIn(BaseModel):
    cell: str = Field(..., max_length=64)
    value: bool


@app.get("/privacy/consent")
def privacy_consent():
    import consent
    return consent.view()


@app.put("/privacy/consent", dependencies=[Depends(local_only)])
def set_privacy_consent(body: ConsentIn):
    import consent
    try:
        out = consent.set_grant(body.cell, body.value)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not body.value:
        _prune_semantic_index()                     # 10.4.0-dev.2 (P0): revoked = out of the index now
    return out


@app.post("/privacy/consent/reset", dependencies=[Depends(local_only)])
def reset_privacy_consent(confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Add ?confirm=true to reset your privacy choices to safe defaults")
    import consent
    out = consent.reset()
    _prune_semantic_index()                         # 10.4.0-dev.2 (P0): safe defaults = semantic search off
    return out


@app.get("/privacy/consent/audit", dependencies=[Depends(local_only)])
def privacy_consent_audit(limit: int = 50):
    import consent
    return {"events": consent.audit_log(max(1, min(limit, 500)))}


@app.get("/preferences")
def get_preferences():
    return db.get_prefs()


@app.put("/preferences")
def put_preferences(p: PrefsIn):
    out = db.set_prefs(**p.model_dump(exclude_none=True))
    if p.memory_enabled is False:
        _prune_semantic_index()                     # 10.4.0-dev.2 (P0): memory turned off = memories out of the index now
    return out


# 8.8: speed by model (measured on this computer) and the adaptive switches.
@app.get("/system/integrity", dependencies=[Depends(local_only)])
def system_integrity(refresh: bool = False):
    """9.6 dev.4: the start-up integrity report (read-only; [refresh] checks again now)."""
    import integrity
    return integrity.check() if refresh else integrity.last()


@app.get("/models/health", dependencies=[Depends(local_only)])
def models_health():
    """9.6 dev.4: the last model that answered on this computer and models that failed to load (names and times only)."""
    import model_health
    return model_health.state()


@app.get("/models/speed", dependencies=[Depends(local_only)])
def models_speed():
    import adaptive_service
    return {"models": adaptive_service.speeds(), **adaptive_service.settings()}


@app.delete("/models/speed", dependencies=[Depends(local_only)])
def models_speed_clear():
    import adaptive_service
    adaptive_service.clear_speeds()
    return {"models": {}}


@app.get("/identity", dependencies=[Depends(local_only)])
def get_identity():
    """7.1.0-dev.2: the assistant's name on this computer, the default, suggestions and the wake phrases it implies."""
    import identity
    name = identity.current()
    return {"name": name, "default": identity.DEFAULT_NAME, "suggestions": identity.SUGGESTIONS, "max_length": identity.MAX_LEN,
            "wake_phrases": identity.wake_phrases(name), "product": "Abhify.AI"}


# --------------------------------------------------------------------------- conversations
@app.get("/conversations")
def conversations(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), q: str | None = Query(None, max_length=200)):
    """10.1 (E1): pages of conversations (default 50 as before, at most 200), newest first, with the total and where the
    next page starts (null at the end); q filters titles."""
    rows, total = mem.page_conversations(limit, offset, q)
    nxt = offset + len(rows)
    return {"conversations": rows, "total": total, "next_offset": nxt if nxt < total else None}


@app.get("/conversations/{conversation_id}")
def conversation(conversation_id: str, limit: int = 100):
    return {"id": conversation_id, "model": mem.conversation_model(conversation_id),
            "messages": mem.recent_messages(conversation_id, limit=min(limit, 500))}


class ConversationModelIn(BaseModel):
    model: str | None = Field(None, max_length=200, description="An installed chat model, or null to follow the default")


@app.put("/models/conversation/{conversation_id}", dependencies=[Depends(local_only)])
async def set_conversation_model(conversation_id: str, req: ConversationModelIn):
    """7.0: this conversation's model (the chat's model picker). Checked against Ollama; a failure keeps the previous one."""
    if not conversation_id or len(conversation_id) > 64:
        raise HTTPException(400, "Unknown conversation.")
    previous = mem.conversation_model(conversation_id)
    import providers
    if req.model and providers.is_cloud(req.model.strip()):                # 7.1: a connected cloud model
        try:
            real = providers.resolve(req.model.strip())
        except ValueError as e:
            raise HTTPException(400, str(e))
    elif req.model:
        try:
            real = await system.resolve_chat_model(req.model.strip())
        except ValueError as e:
            raise HTTPException(400, str(e))
        except ConnectionError as e:
            raise _unavailable(e)
    else:
        real = None
    mem.set_conversation_model(conversation_id, real)
    return {"id": conversation_id, "model": real, "previous": previous, "default": system.active_models()["llm"]}


@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str):
    if not mem.delete_conversation(conversation_id):
        raise HTTPException(404, "Conversation not found")
    import chat_files
    chat_files.remove_conversation(conversation_id)           # 8.11: its attached files go with it
    return {"deleted": conversation_id}


# --------------------------------------------------------------------------- 8.11 files in Chat (temporary, local, never online)
@app.post("/chat/files", dependencies=[Depends(local_only)])
async def chat_file_add(file: UploadFile = File(...), thread_id: str | None = Form(None, max_length=64)):
    """Attaches a PDF, DOCX, TXT, MD, CSV, XLSX or PPTX to a chat: the text is read here, on this computer, and kept for 24
    hours (or until removed / the chat is deleted). Not added to Knowledge or memory; never sent online."""
    import chat_files
    data = await file.read(chat_files.MAX_BYTES + 1)
    try:
        return await asyncio.to_thread(chat_files.save, thread_id or "", file.filename or "file", data)
    except chat_files.FileError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/chat/files", dependencies=[Depends(local_only)])
def chat_file_list(thread_id: str = Query(..., max_length=64)):
    import chat_files
    return {"files": chat_files.list_files(thread_id)}


@app.delete("/chat/files/{file_id}", dependencies=[Depends(local_only)])
def chat_file_remove(file_id: str):
    import chat_files
    if not chat_files.remove(file_id):
        raise HTTPException(404, "File not found")
    return {"deleted": file_id}


@app.delete("/conversations", dependencies=[Depends(local_only)])   # 10.1 (C5b): delete ALL only on this computer
def delete_all_conversations(confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Add ?confirm=true to delete all conversations")
    return {"deleted": mem.delete_all_conversations()}


# --------------------------------------------------------------------------- setup & system
@app.get("/models/advice", dependencies=[Depends(local_only)])
async def models_advice():
    """10.3 P8: the installed model that suits each kind of task on this computer, with the reasons. Recommendations only:
    nothing is switched or downloaded; models not installed are named with their size as text."""
    import model_advice
    return await model_advice.current()


@app.get("/system/perf-center", dependencies=[Depends(local_only)])
async def perf_center(fresh: bool = False):
    """10.2 (P5): the Performance Center's server-side numbers: how long the server took to start, its own memory, the data
    folder's size and the GPU list (both from the hardware facts, at most a minute old unless fresh=1; their age is given).
    Numbers only, read on this computer; nothing is sent anywhere and nothing is stored."""
    import time as _time
    import psutil
    hw = await system.hardware(fresh)
    rss = await asyncio.to_thread(lambda: psutil.Process().memory_info().rss)
    return {"server_ready_seconds": STARTUP.get("ready_seconds"), "server_memory_mb": round(rss / 1048576, 1),
            "data_used_mb": hw["data_used_mb"], "data_free_gb": hw["data_free_gb"], "gpus": hw["gpus"],
            "hardware_measured_at": int(hw["measured_at"]), "hardware_age_s": hw["age_s"], "hardware_cached": hw["cached"],
            "sampled_at": int(_time.time())}


@app.get("/system/diagnostics", dependencies=[Depends(local_only)])
async def diagnostics(fresh: bool = False):
    """10.2 (P4): the hardware part may be up to a minute old (hardware_age_s says how old); fresh=1 measures it again now."""
    d = await (system.diagnostics(fresh=True) if fresh else system.diagnostics())
    d["startup"] = STARTUP
    return d


@app.get("/setup/profiles", dependencies=[Depends(local_only)])
async def profiles():
    st = await system.ollama_status()
    names = [m["name"] for m in st["models"]]
    out = {}
    for key, p in system.PROFILES.items():
        missing = [m for m in (p["llm"], p["embed"]) if not system.model_installed(m, names)]
        out[key] = {**p, "installed": not missing, "missing": missing,
                    "disk": [system.check_disk_for(m) for m in missing]}
    return {"profiles": out, "active": lfs.load_settings().get("model_profile"),
            "active_models": system.active_models()}


@app.post("/setup/profile", dependencies=[Depends(local_only)])
def choose_profile(p: ProfileIn):
    return system.apply_profile(p.profile)


@app.post("/setup/models/pull", dependencies=[Depends(local_only)])
async def pull_model(p: PullIn):
    try:
        return await system.start_pull(p.model, p.confirm)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/setup/models/pull", dependencies=[Depends(local_only)])
def pull_status():
    return {"pulls": system.PULLS}


@app.post("/setup/models/pull/cancel", dependencies=[Depends(local_only)])
def cancel_pull(p: PullIn):
    """7.0 Model Library: stops a running download (Ollama keeps the partial download, so Download resumes it)."""
    return {"model": p.model, "cancelled": system.cancel_pull(p.model)}


@app.delete("/models/{name:path}", dependencies=[Depends(local_only)])
async def delete_model(name: str, confirm: bool = False):
    """7.0 Model Library: removes an installed Ollama model. Needs confirm=true; the default chat model and the
    embedding model can't be removed here (choose another default first)."""
    if not confirm:
        raise HTTPException(400, "Removing a model needs confirmation (confirm=true).")
    try:
        return await system.delete_model(name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except ConnectionError as e:
        raise _unavailable(e)


@app.post("/setup/test", dependencies=[Depends(local_only)])
async def test_model():
    return await system.test_inference()


@app.get("/setup/advice", dependencies=[Depends(local_only)])
async def setup_advice():
    """7.0.2: this computer's hardware (each fact labelled verified / estimate / unavailable) and the recommended local
    model with alternatives. Read-only: downloads nothing and changes nothing."""
    import hardware_advisor
    diag = await system.diagnostics()
    adapters, cpu = await asyncio.gather(asyncio.to_thread(hardware_advisor.display_adapters), asyncio.to_thread(hardware_advisor.cpu_name))
    return {"device": hardware_advisor.device_report(diag, adapters, cpu, await asyncio.to_thread(hardware_advisor.acceleration)),
            **hardware_advisor.advise(diag, default_model=system.active_models()["llm"])}


@app.get("/setup/recommendation", dependencies=[Depends(local_only)])
async def setup_recommendation():
    """8.0 Home: a better local model for this computer (compatible, comfortable, verified catalog data, not installed, a
    higher tier than the current default), or null, plus the excluded models with reasons. Read-only."""
    import hardware_advisor
    diag = await system.diagnostics()
    return hardware_advisor.recommendation(diag, default_model=system.active_models()["llm"])


class UseModelIn(BaseModel):
    model: str = Field(..., min_length=1, max_length=200, pattern=r"^[A-Za-z0-9._:\-/]+$")


@app.post("/setup/use-model", dependencies=[Depends(local_only)])
async def setup_use_model(req: UseModelIn):
    """7.0.2: the user chose this (installed) model: run a REAL local inference first; only if it answers does it become the
    default chat model. A failed test changes nothing and says why."""
    import hardware_advisor
    have = [m["name"] for m in (await system.ollama_status()).get("models", [])]
    try:                                                         # "qwen2.5:7b" (catalog) may be installed as "qwen2.5:latest"
        real = await system.resolve_chat_model(hardware_advisor.installed_name(req.model.strip(), have))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except ConnectionError as e:
        raise _unavailable(e)
    test = await system.test_inference(real)
    if not test.get("ok"):
        return {"ok": False, "model": real, "test": test, "default": system.active_models()["llm"]}
    try:
        await system.set_default_chat_model(real)
    except PermissionError as e:
        return {"ok": False, "model": real, "test": test, "error": str(e), "default": system.active_models()["llm"]}
    return {"ok": True, "model": real, "test": test, "default": real}


class AutoSetupIn(BaseModel):
    confirm: bool = False


@app.get("/setup/plan", dependencies=[Depends(local_only)])
async def setup_plan():
    """What automatic setup would install on this device (sizes, disk, internet). Downloads nothing."""
    return await setup_manager.plan()


@app.post("/setup/auto", dependencies=[Depends(local_only)])
async def setup_auto_start(c: AutoSetupIn):
    """Start (or resume / retry) automatic setup after the user confirmed the plan."""
    try:
        return await setup_manager.start(c.confirm)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/setup/auto", dependencies=[Depends(local_only)])
def setup_auto_status():
    return setup_manager.status()


@app.post("/setup/auto/pause", dependencies=[Depends(local_only)])
def setup_auto_pause():
    return setup_manager.stop("pause")


@app.post("/setup/auto/cancel", dependencies=[Depends(local_only)])
def setup_auto_cancel():
    return setup_manager.stop("cancel")


@app.post("/setup/complete", dependencies=[Depends(local_only)])
def complete_setup():
    return lfs.update_settings(setup_completed=True)


# --------------------------------------------------------------------------- backup / data location
@app.get("/backup", dependencies=[Depends(local_only)])
def backups():
    # 10.1: what the last start did with a pending restore (applied, or cancelled because the encrypted safety copy failed)
    return {"backups": lfs.list_backups(), "data_root": str(lfs.root()), "last_restore": STARTUP.get("restore")}


@app.get("/storage", dependencies=[Depends(local_only)])
async def storage_usage():
    """9.6 dev.5: sizes per category, backups with sizes, and the previews of the only cleanups offered."""
    import storage_service
    return await asyncio.to_thread(storage_service.usage)


@app.post("/storage/clean/{kind}", dependencies=[Depends(local_only)])
def storage_clean(kind: str, c: ConfirmIn):
    """9.6 dev.5: "logs" (rotated app logs) or "temp" (leftover temporary files), after the preview, with confirm=true."""
    import storage_service
    if kind not in ("logs", "temp"):
        raise HTTPException(404, "Unknown cleanup.")
    try:
        return storage_service.clean(kind, c.confirm)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/backup/{name}", dependencies=[Depends(local_only)])
def delete_backup(name: str, confirm: bool = False):
    """9.6 dev.5: deletes ONE backup by its exact name (confirm=true); nothing else."""
    import storage_service
    try:
        return storage_service.delete_backup(name, confirm)
    except ValueError as e:
        raise HTTPException(400, str(e))


class BackupIn(BaseModel):
    """10.1 (owner): a backup is encrypted unless plain text was chosen explicitly (both flags). A missing or short
    passphrase is refused: it never falls back to plain text."""
    passphrase: str | None = Field(default=None, max_length=1024)
    plaintext: bool = False
    confirm_plaintext: bool = False


def _backup_error(e: Exception) -> Exception:
    """Any backup problem as a BackupError: answered as {detail, code} with status 400 (handler below)."""
    import backup_crypto
    return e if isinstance(e, backup_crypto.BackupError) else backup_crypto.BackupError(str(e), "format")


import backup_crypto as _bc  # noqa: E402  (10.1: imported here so the handler is registered with the routes)


@app.exception_handler(_bc.BackupError)
async def _backup_error_handler(_request: Request, e: _bc.BackupError):
    return JSONResponse({"detail": str(e), "code": e.code}, status_code=400)


def _make_backup(label: str, body: BackupIn) -> dict[str, Any]:
    import backup_crypto
    if body.plaintext:
        if not body.confirm_plaintext:
            raise backup_crypto.BackupError("A backup without encryption needs your confirmation.", "plaintext")
        out = lfs.create_backup(label, schema_version=db.SCHEMA_VERSION)
        with zipfile.ZipFile(out) as z:                              # checked before it is reported as saved
            if z.testzip():
                out.unlink(missing_ok=True)
                raise backup_crypto.BackupError("The backup didn't check out after it was written, so it was not kept.", "verify")
        return {"file": out.name, "size": out.stat().st_size, "encrypted": False, "verified": True}
    return backup_crypto.create(body.passphrase or "", label, db.SCHEMA_VERSION)


@app.post("/backup", dependencies=[Depends(local_only)])
async def make_backup(body: BackupIn | None = None):
    """10.1: the encrypted full backup (.abz), read back and verified before it is reported; plain .zip only on request."""
    try:
        r = await asyncio.to_thread(_make_backup, "manual", body or BackupIn())
    except ValueError as e:
        raise _backup_error(e)
    return {k: v for k, v in r.items() if k != "sha256_plain"}


@app.get("/backup/export", dependencies=[Depends(local_only)])
def export_backup_old():
    """Before 10.1 this made a plain zip. It now needs a passphrase (POST), so an old page can never make one silently."""
    raise HTTPException(410, "Exporting now asks for a passphrase. Use Export in System & data.")


@app.post("/backup/export", dependencies=[Depends(local_only)])
async def export_backup(body: BackupIn | None = None):
    try:
        r = await asyncio.to_thread(_make_backup, "export", body or BackupIn())
    except ValueError as e:
        raise _backup_error(e)
    out = lfs.backups_dir() / r["file"]
    return FileResponse(out, filename=out.name, media_type="application/octet-stream" if r["encrypted"] else "application/zip")


@app.post("/backup/restore/preview", dependencies=[Depends(local_only)])
async def restore_backup_preview(file: UploadFile = File(...), passphrase: str = Form(default="", max_length=1024)):
    """10.1: check a backup (.abz with its passphrase, or a plain .zip from earlier versions) and say what it holds.
    Nothing changes until /backup/restore with the returned token."""
    import backup_crypto
    with tempfile.NamedTemporaryFile(suffix=".upload", delete=False, dir=lfs.cache_dir()) as tmp:
        while chunk := await file.read(1024 * 1024):
            tmp.write(chunk)
        tmp_path = Path(tmp.name)
    try:
        return await asyncio.to_thread(backup_crypto.preview, tmp_path, passphrase, db.SCHEMA_VERSION)
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        raise _backup_error(e if isinstance(e, ValueError) else backup_crypto.BackupError("The backup file is damaged.", "damaged"))
    finally:
        tmp_path.unlink(missing_ok=True)


class LocalPreviewIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    passphrase: str = Field(default="", max_length=1024)


@app.post("/backup/restore/preview-local", dependencies=[Depends(local_only)])
async def restore_backup_preview_local(body: LocalPreviewIn):
    """10.1: check a backup that is already in this PC's backups folder (e.g. a safety copy, which opens with this
    Windows account and no passphrase). Only names from the folder's own list are accepted. Nothing changes until
    /backup/restore with the returned token."""
    import backup_crypto
    if body.name not in {b["name"] for b in lfs.list_backups()} or not body.name.endswith((".abz", ".zip")):
        raise backup_crypto.BackupError("Choose one of the backups listed on this PC (.abz or .zip).", "format")
    try:
        return await asyncio.to_thread(backup_crypto.preview, lfs.backups_dir() / body.name, body.passphrase, db.SCHEMA_VERSION)
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        raise _backup_error(e if isinstance(e, ValueError) else backup_crypto.BackupError("The backup file is damaged.", "damaged"))


class RestoreIn(BaseModel):
    token: str = Field(min_length=8, max_length=64)
    confirm: bool = False


@app.post("/backup/restore", dependencies=[Depends(local_only)])
async def restore_backup(body: RestoreIn):
    """10.1: restore the backup checked by /backup/restore/preview (confirm=true). Applied on the next start, after an
    encrypted safety copy of the current data (backups/abhify-backup-pre-restore-<time>.abz) was made and verified."""
    import backup_crypto
    if not body.confirm:
        raise HTTPException(400, "Restoring needs confirm=true.")
    try:
        p = backup_crypto.take_preview(body.token)
    except ValueError as e:
        raise _backup_error(e)
    zp = Path(p["zip"])
    try:
        manifest = await asyncio.to_thread(lfs.stage_restore, zp, db.SCHEMA_VERSION)
    except (ValueError, OSError) as e:
        raise HTTPException(400, f"Backup rejected: {e}")
    finally:
        zp.unlink(missing_ok=True)
    return {"staged": manifest, "restart_required": True,
            "note": "Restart Abhify.AI to apply. Your current data is first saved as an encrypted safety copy "
                    "(abhify-backup-pre-restore-*.abz)."}


# --------------------------------------------------------------------------- 10.4.0-dev.3: Personal Recovery Kit
# All local only. The Recovery Key or passphrase is only ever in a request body (never a URL), never echoed back, never
# logged; responses are not cached. Design: docs/ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md.
class KitPathIn(BaseModel):
    path: str | None = Field(default=None, max_length=1024)


class KitSecretIn(BaseModel):
    path: str = Field(..., max_length=1024)
    kind: str | None = Field(default=None, max_length=20)              # recovery-key | passphrase
    secret: str | None = Field(default=None, max_length=1024)


class KitCreateIn(BaseModel):
    dest: str = Field(..., max_length=1024)
    kind: str = Field(..., max_length=20)
    secret: str = Field(..., max_length=1024)
    replace_key: bool = False


class KitTokenIn(BaseModel):
    token: str = Field(..., max_length=128)
    confirm: bool = False


def _kit(fn, *a, **kw):
    import recovery_kit
    try:
        out = fn(*a, **kw)
    except recovery_kit.KitError as e:
        return JSONResponse({"detail": str(e), "code": e.code}, status_code=400, headers={"Cache-Control": "no-store"})
    return JSONResponse(out, headers={"Cache-Control": "no-store"})


@app.get("/recovery-kit/status", dependencies=[Depends(local_only)])
def kit_status():
    import recovery_kit
    return _kit(recovery_kit.status)


@app.post("/recovery-kit/browse", dependencies=[Depends(local_only)])
async def kit_browse(body: KitPathIn):
    import recovery_kit
    return await asyncio.to_thread(_kit, recovery_kit.browse, body.path)


@app.post("/recovery-kit/new-key", dependencies=[Depends(local_only)])
def kit_new_key():
    """A new Recovery Key, shown once on the user's screen (not stored, not logged)."""
    import recovery_kit
    return _kit(recovery_kit.new_key)


@app.post("/recovery-kit/create", dependencies=[Depends(local_only)])
async def kit_create(body: KitCreateIn):
    import recovery_kit
    return await asyncio.to_thread(_kit, recovery_kit.create, body.dest, body.kind, body.secret, db.SCHEMA_VERSION,
                                   body.replace_key)


@app.post("/recovery-kit/info", dependencies=[Depends(local_only)])
async def kit_info(body: KitPathIn):
    import recovery_kit
    return await asyncio.to_thread(_kit, recovery_kit.info, body.path)


@app.post("/recovery-kit/verify", dependencies=[Depends(local_only)])
async def kit_verify(body: KitSecretIn):
    import recovery_kit
    return await asyncio.to_thread(_kit, recovery_kit.verify, body.path, body.kind, body.secret, db.SCHEMA_VERSION)


@app.post("/recovery-kit/preview", dependencies=[Depends(local_only)])
async def kit_preview(body: KitSecretIn):
    import recovery_kit
    return await asyncio.to_thread(_kit, recovery_kit.preview, body.path, body.kind, body.secret or "", db.SCHEMA_VERSION)


@app.post("/recovery-kit/cancel", dependencies=[Depends(local_only)])
def kit_cancel(body: KitTokenIn):
    import recovery_kit
    return {"cancelled": recovery_kit.cancel(body.token)}


@app.post("/recovery-kit/restore", dependencies=[Depends(local_only)])
async def kit_restore(body: KitTokenIn):
    import recovery_kit
    return await asyncio.to_thread(_kit, recovery_kit.restore, body.token, body.confirm, db.SCHEMA_VERSION)


@app.post("/recovery-kit/guide", dependencies=[Depends(local_only)])
async def kit_guide(body: KitPathIn):
    """The Recovery Guide again, made from the kit's plain manifest (it never holds a secret)."""
    import recovery_kit

    def guide(path):
        folder, _abk = recovery_kit._locate(path)
        m = recovery_kit._read_manifest(folder)
        if m is None:
            raise recovery_kit.KitError("This kit's manifest is missing, so its guide can't be made again.", "missing")
        return {"name": recovery_kit.GUIDE, "text": recovery_kit.guide_text(m)}
    return await asyncio.to_thread(_kit, guide, body.path)


@app.post("/system/data-location", dependencies=[Depends(local_only)])
async def move_data(loc: LocationIn):
    try:
        return await asyncio.to_thread(lfs.relocate_data_dir, Path(loc.path))
    except (ValueError, OSError) as e:
        raise HTTPException(400, str(e))


# --------------------------------------------------------------------------- companion access (Mode B)
@app.get("/companion")
def companion_status(request: Request):
    return companion.status(request)


class RedeemIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=128)
    device_name: str = Field("Phone", max_length=60)


class RegisterIn(BaseModel):
    device_name: str = Field("Phone", max_length=60)


class InvitationIn(BaseModel):
    label: str = Field("", max_length=60)
    role: Literal["owner_device", "member"] = "member"
    hours: int = Field(72, ge=1, le=720)
    device_days: int | None = Field(None, ge=0, le=3650)


class ModeIn(BaseModel):
    mode: Literal["invite_only", "public"]
    confirm: bool = False


class LanIn(BaseModel):
    enabled: bool
    confirm: bool = False


def _client_key(request: Request) -> str:
    """Rate-limit key: the real peer address. 10.1 (C5): a forwarded-for address is used only when the peer is this
    computer (Tailscale Serve relays from 127.0.0.1); from anywhere else it is ignored, so it can't be used to get a
    fresh budget for every attempt. The global limit backs it up."""
    peer = request.client.host if request.client else "?"
    if peer in companion.LOOPBACK:
        fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()[:64]
        return f"{peer}|{fwd}"
    return peer


def _pairing_error(e: membership.MembershipError) -> HTTPException:
    if isinstance(e, membership.RateLimited):
        return HTTPException(429, str(e), headers={"Retry-After": str(e.retry_after)})
    return HTTPException(400, str(e))


@app.post("/companion/redeem")
def companion_redeem(r: RedeemIn, request: Request):
    """A phone turns a single-use invitation into its own device credential (returned once)."""
    try:
        return membership.redeem(r.code, r.device_name, _client_key(request))
    except membership.MembershipError as e:
        raise _pairing_error(e)


@app.post("/companion/register")
def companion_register(r: RegisterIn, request: Request):
    """Public mode only: register this device as a restricted member."""
    try:
        return membership.register_public(r.device_name, _client_key(request))
    except membership.MembershipError as e:
        raise _pairing_error(e)


@app.post("/companion/token/renew")
def companion_token_renew(request: Request):
    """10.1 (C3): a paired device swaps its key for a new one when it is older than 7 days ({"renewed": false} otherwise).
    The new key is only in this response; the old one keeps working for 5 minutes, then using it stops the device."""
    if companion.is_local_request(request):
        raise HTTPException(400, "Only a paired device renews its key.")
    try:
        return membership.renew(companion._token_from(request))
    except membership.MembershipError as e:
        raise HTTPException(401, str(e))


@app.get("/companion/admin", dependencies=[Depends(local_only)])
def companion_admin():
    """Everything the owner's membership screen shows. No secrets, no hashes."""
    cfg = lfs.load_settings()["companion"]
    return {"enabled": bool(cfg.get("enabled")), "registration_mode": membership.get_mode(),
            **companion.connection_info(), "members": membership.list_members(),
            "invitations": membership.list_invitations()}


@app.get("/companion/invitations", dependencies=[Depends(local_only)])
def list_invitations():
    return {"invitations": membership.list_invitations()}


@app.post("/companion/invitations", dependencies=[Depends(local_only)])
def create_invitation(inv: InvitationIn):
    if not lfs.load_settings()["companion"].get("enabled"):
        raise HTTPException(409, "Turn on companion access first")
    try:
        out = membership.create_invitation(inv.label, inv.role, inv.hours, inv.device_days)
    except membership.MembershipError as e:
        raise HTTPException(400, str(e))
    return {**out, **companion.connection_info()}


@app.post("/companion/invitations/{inv_id}/revoke", dependencies=[Depends(local_only)])
def revoke_invitation(inv_id: int):
    if not membership.revoke_invitation(inv_id):
        raise HTTPException(404, "No open invitation with that id")
    return {"revoked": inv_id}


@app.get("/companion/members", dependencies=[Depends(local_only)])
def list_members():
    return {"members": membership.list_members()}


@app.post("/companion/members/{member_id}/revoke", dependencies=[Depends(local_only)])
def revoke_member(member_id: int):
    if not membership.revoke_member(member_id):
        raise HTTPException(404, "No active device with that id")
    return {"revoked": member_id}


@app.post("/companion/registration-mode", dependencies=[Depends(local_only)])
def set_registration_mode(m: ModeIn):
    try:
        return membership.set_mode(m.mode, m.confirm)
    except membership.MembershipError as e:
        raise HTTPException(400, str(e))


@app.post("/companion/lan-access", dependencies=[Depends(local_only)])
def set_lan_access(l: LanIn):
    """Serve the local network after the next restart: 10.1, ONLY over HTTPS with this PC's own certificate (port 8443 or
    the next free one); plain HTTP stays on 127.0.0.1. Off by default: Tailscale Serve only needs 127.0.0.1."""
    if l.enabled and not l.confirm:
        raise HTTPException(400, "Allowing local-network access needs explicit confirmation (confirm=true).")
    lfs.update_settings(companion={"lan_access": l.enabled})
    return {"lan_access": l.enabled, "restart_required": l.enabled != companion.listening_on_lan()}


@app.post("/companion/enable", dependencies=[Depends(local_only)])
def companion_enable():
    return companion.enable()


@app.post("/companion/pair", dependencies=[Depends(local_only)])
def companion_pair():
    """10.1 (C2): 'Pair a device': a one-time pairing code (15 minutes, single use) for one of the owner's devices."""
    if not lfs.load_settings()["companion"].get("enabled"):
        raise HTTPException(409, "Turn on companion access first")
    return companion.pair_device()


@app.post("/companion/certificate/renew", dependencies=[Depends(local_only)])
def companion_certificate_renew():
    """10.1 (C1): 'Make a new certificate' for the local network. Takes effect after a restart; the fingerprint changes,
    so phones see the warning once more."""
    import lan_tls
    out = lan_tls.make(companion.lan_addresses())
    return {"fingerprint": out["fingerprint"], "valid_until": out["valid_until"], "restart_required": True}


@app.post("/companion/disable", dependencies=[Depends(local_only)])
def companion_disable():
    return companion.disable()


# --------------------------------------------------------------------------- 7.2.0-dev.1: Data & Sync (manual, end-to-end encrypted; this computer only)
import datasync_service as dsync  # noqa: E402
from fastapi.responses import JSONResponse, Response  # noqa: E402


@app.exception_handler(dsync.DataSyncError)
async def _datasync_error(_request: Request, e: dsync.DataSyncError):
    status = {"auth": 428, "rekey": 409, "exists": 409, "missing": 409, "no_vault": 409, "account": 409, "retry": 503}.get(e.code, 400)
    return JSONResponse({"detail": str(e), "code": e.code}, status_code=status)


class DsClientIn(BaseModel):
    text: str = Field(..., max_length=20000)


class DsRecoveryIn(BaseModel):
    recovery_key: str = Field(..., max_length=200)


class DsConfirmIn(BaseModel):
    last_group: str = Field(..., max_length=10)


class DsKindsIn(BaseModel):
    kinds: list[Literal["conversation", "message", "memory", "pref"]] = Field(default_factory=list, max_length=4)


class DsApplyIn(BaseModel):
    direction: Literal["both", "upload", "download"] = "both"
    approve_deletes: list[str] = Field(default_factory=list, max_length=100000)
    keep_elsewhere: list[str] = Field(default_factory=list, max_length=100000)


class DsResolveIn(BaseModel):
    choice: Literal["keep_mine", "keep_theirs", "keep_both"]


class DsDisconnectIn(BaseModel):
    remove_remote: bool = False
    confirm: str = Field("", max_length=40)


class DsBackupIn(BaseModel):
    passphrase: str = Field(..., max_length=1024)
    categories: list[Literal["Conversations", "Personal memory", "Portable preferences"]] = Field(..., min_length=1, max_length=3)
    to_drive: bool = False


class DsRestoreIn(BaseModel):
    token: str = Field(..., max_length=64)
    kinds: list[Literal["conversation", "message", "memory", "pref"]] = Field(..., min_length=1, max_length=4)
    replace_different: bool = False
    confirm_replace: bool = False


@app.get("/datasync/status", dependencies=[Depends(local_only)])
def datasync_status():
    return dsync.status()


@app.put("/datasync/oauth-client", dependencies=[Depends(local_only)])
def datasync_oauth_client(b: DsClientIn):
    return dsync.import_client(b.text)


@app.post("/datasync/connect", dependencies=[Depends(local_only)])
def datasync_connect():
    return dsync.connect()


@app.post("/datasync/connect/finish", dependencies=[Depends(local_only)])
def datasync_connect_finish():
    return dsync.finish_connect()


@app.post("/datasync/disconnect", dependencies=[Depends(local_only)])
def datasync_disconnect(b: DsDisconnectIn):
    return dsync.disconnect(b.remove_remote, b.confirm)


@app.post("/datasync/interop-check", dependencies=[Depends(local_only)])
def datasync_interop():
    return dsync.interop_check()


@app.get("/datasync/vault", dependencies=[Depends(local_only)])
def datasync_vault():
    return dsync.vault_probe()


@app.post("/datasync/vault/create", dependencies=[Depends(local_only)])
def datasync_vault_create():
    return dsync.vault_create()


@app.post("/datasync/vault/confirm", dependencies=[Depends(local_only)])
def datasync_vault_confirm(b: DsConfirmIn):
    return dsync.vault_confirm(b.last_group)


@app.post("/datasync/vault/join", dependencies=[Depends(local_only)])
def datasync_vault_join(b: DsRecoveryIn):
    return dsync.vault_join(b.recovery_key)


@app.put("/datasync/kinds", dependencies=[Depends(local_only)])
def datasync_kinds(b: DsKindsIn):
    return {"kinds": dsync.set_kinds(list(b.kinds))}


@app.post("/datasync/preview", dependencies=[Depends(local_only)])
def datasync_preview():
    return dsync.preview()


@app.post("/datasync/apply", dependencies=[Depends(local_only)])
def datasync_apply(b: DsApplyIn):
    return dsync.apply(b.direction, b.approve_deletes, b.keep_elsewhere)


@app.get("/datasync/conflicts", dependencies=[Depends(local_only)])
def datasync_conflicts():
    return dsync.conflicts()


@app.post("/datasync/conflicts/{cid}", dependencies=[Depends(local_only)])
def datasync_resolve(cid: str, b: DsResolveIn):
    return dsync.resolve(cid, b.choice)


@app.get("/datasync/deleted", dependencies=[Depends(local_only)])
def datasync_deleted():
    return dsync.recently_deleted()


@app.post("/datasync/deleted/{tid}/restore", dependencies=[Depends(local_only)])
def datasync_restore_deleted(tid: str):
    return dsync.restore_deleted(tid)


@app.get("/datasync/history", dependencies=[Depends(local_only)])
def datasync_history():
    return dsync.history()


@app.get("/datasync/devices", dependencies=[Depends(local_only)])
def datasync_devices():
    return dsync.devices()


@app.post("/datasync/devices/{dev}/revoke", dependencies=[Depends(local_only)])
def datasync_revoke(dev: str, b: DsRecoveryIn):
    return dsync.revoke(dev, b.recovery_key)


@app.post("/datasync/identity/reset", dependencies=[Depends(local_only)])
def datasync_reset_identity():
    return dsync.reset_identity()


@app.get("/datasync/backups", dependencies=[Depends(local_only)])
def datasync_backups():
    return {"local": dsync.list_backups()}


@app.get("/datasync/backups/drive", dependencies=[Depends(local_only)])
def datasync_drive_backups():
    return {"drive": dsync.drive_backups()}


@app.post("/datasync/backups", dependencies=[Depends(local_only)])
def datasync_backup_create(b: DsBackupIn):
    return dsync.create_backup(b.passphrase, list(b.categories), b.to_drive)


@app.get("/datasync/backups/{name}", dependencies=[Depends(local_only)])
def datasync_backup_download(name: str):
    p = dsync.backup_path(name)
    return FileResponse(p, filename=p.name, media_type="application/octet-stream")


@app.post("/datasync/backups/drive/{file_id}/fetch", dependencies=[Depends(local_only)])
def datasync_backup_fetch(file_id: str):
    return dsync.fetch_drive_backup(file_id)


@app.post("/datasync/restore/preview", dependencies=[Depends(local_only)])
async def datasync_restore_preview(passphrase: str = Form(..., max_length=1024), name: str | None = Form(None),
                                   file: UploadFile | None = File(None)):
    if file is not None:
        data = await file.read(64 * 1024 * 1024 + 1)
        if len(data) > 64 * 1024 * 1024:
            raise HTTPException(413, "That backup file is too large (over 64 MB).")
    elif name:
        data = dsync.backup_path(name).read_bytes()
    else:
        raise HTTPException(400, "Choose a backup file.")
    return await asyncio.to_thread(dsync.preview_restore, data, passphrase)


@app.post("/datasync/restore/apply", dependencies=[Depends(local_only)])
def datasync_restore_apply(b: DsRestoreIn):
    return dsync.apply_restore(b.token, list(b.kinds), b.replace_different, b.confirm_replace)


# --------------------------------------------------------------------------- updates & lifecycle
class ConfirmModelIn(BaseModel):
    model: str = Field(..., min_length=1, max_length=200, pattern=r"^[A-Za-z0-9._:\-/]+$")
    confirm: bool = False


def _update_error(e: Exception) -> HTTPException:
    return HTTPException(400, str(e))


@app.get("/updates", dependencies=[Depends(local_only)])
def updates_status():
    return updates.status()


@app.post("/updates/check", dependencies=[Depends(local_only)])
async def updates_check():
    return await updates.check(force=True)


@app.post("/updates/download", dependencies=[Depends(local_only)])
async def updates_download():
    try:
        return await updates.download()
    except updates.UpdateError as e:
        raise _update_error(e)


@app.post("/updates/cancel", dependencies=[Depends(local_only)])
def updates_cancel():
    return updates.cancel_download()


@app.post("/updates/install", dependencies=[Depends(local_only)])
def updates_install(c: ConfirmIn):
    try:
        return updates.install(c.confirm)
    except updates.UpdateError as e:
        raise _update_error(e)


@app.post("/updates/models/check", dependencies=[Depends(local_only)])
async def updates_models_check():
    return await updates.check_models()


@app.post("/updates/models/apply", dependencies=[Depends(local_only)])
async def updates_models_apply(m: ConfirmModelIn):
    try:
        return await updates.apply_model_update(m.model, m.confirm)
    except updates.UpdateError as e:
        raise _update_error(e)


@app.post("/updates/models/remove-backup", dependencies=[Depends(local_only)])
async def updates_models_remove_backup(m: ConfirmModelIn):
    return await updates.remove_model_backup(m.model)


@app.get("/system/update-check", dependencies=[Depends(local_only)])
async def update_check():
    return await system.check_for_update()


@app.get("/privacy/firewall", dependencies=[Depends(local_only)])
def privacy_firewall_status():
    """9.0: the AI Privacy Firewall: always on, its rules, and recent decisions (no prompt text, keys or identifiers)."""
    import consent
    import privacy_firewall as pf
    import providers
    return {"enabled": True, "default": "local", "online_ai": consent.allows("providers.access.online"),
            "rules": {"private": "never sent", "uncertain": "always local", "history": "never sent", "fallback": "fresh check every time"},
            "destinations": {k: sorted(v) for k, v in pf.ALLOWLIST.items()}, "activity": pf.activity(50), "usage": pf.usage(),
            "router": providers.router_settings()}


@app.post("/privacy/firewall/selftest", dependencies=[Depends(local_only)])
def privacy_firewall_selftest():
    """9.0: runs the synthetic privacy cases on this computer (fabricated data only; no network)."""
    import privacy_firewall as pf
    return pf.self_test()


class PresenceIn(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    state: Literal["open", "visible", "hidden", "closed"] = "visible"
    model: str | None = Field(None, max_length=200)


@app.post("/system/presence", dependencies=[Depends(local_only)])
async def system_presence(req: PresenceIn):
    """8.13: an Abhify.AI window on this computer is open/visible/hidden/closed. While one is visible the chat model is kept
    ready; when none is left, the models this app loaded are released (memory_saver)."""
    import memory_saver
    memory_saver.seen(req.id, req.state)
    if req.state == "visible" and memory_saver.should_keep(True) and not (req.model or "").startswith("@"):
        asyncio.create_task(memory_saver.keep_ready(req.model))
    return memory_saver.status()


@app.post("/system/shutdown", dependencies=[Depends(local_only)])
def shutdown():
    hook = SHUTDOWN_HOOK.get("fn")
    if not hook:
        raise HTTPException(501, "Not started by the Abhify.AI launcher; stop the server from its window")
    hook()
    return {"stopping": True}


# --------------------------------------------------------------------------- static PWA
companion.register_api_routes(r.path for r in app.routes if hasattr(r, "methods"))

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
# 6.1: direct links / refreshes of the app's own pages (/home, /assistant, /study, /more) get the app shell, which opens that
# page. Not API routes (no JSON, not in the route table): only these exact names, everything else is served as before.
PAGE_PATHS = {"home", "assistant", "study", "more"}


class AppStatic(StaticFiles):
    async def get_response(self, path: str, scope):
        if path.strip("/\\") in PAGE_PATHS:
            if scope.get("path", "").endswith("/"):           # /home/ -> /home (relative asset URLs would break under a slash)
                from fastapi.responses import RedirectResponse
                return RedirectResponse(scope["path"].rstrip("/"), status_code=308)
            path = "index.html"
        return await super().get_response(path, scope)


if FRONTEND_DIR.is_dir():
    app.mount("/", AppStatic(directory=FRONTEND_DIR, html=True), name="frontend")
