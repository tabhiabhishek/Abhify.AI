"""10.0 dev.2 (approved plan 2.1, roadmap 7.7 "agents are inspectable and cancellable"): Running now. One list of
everything working in the background on this computer, each with how to cancel it and the page it belongs to:
AI tasks, agent workflows (running, paused or waiting for your answer), Knowledge uploads being indexed, model
downloads, automatic setup and an app-update download. Read-only here: each item's own cancel route does the stopping.
"""
from __future__ import annotations

import time
from typing import Any

WORKFLOW_ACTIVE = ("running", "paused", "waiting_approval")
UPLOAD_DONE = ("done", "failed", "duplicate", "cancelled")


def _pct(done: Any, total: Any) -> int | None:
    try:
        return max(0, min(100, round(100 * float(done) / float(total)))) if total else None
    except (TypeError, ValueError):
        return None


def items() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        import task_runner
        for t in task_runner.load_all():
            if t.get("status") == "running":
                out.append({"kind": "task", "id": t["id"], "title": t.get("title") or t.get("request", "")[:80] or "AI task",
                            "status": "running", "progress": t.get("progress"), "started": t.get("started_at"),
                            "cancel": {"method": "POST", "path": f"/tasks/{t['id']}/cancel"}, "open": "tasks"})
    except Exception:  # noqa: BLE001 - one source failing never hides the others
        pass
    try:
        import workflow_runner
        for w in workflow_runner.load_all():
            if w.get("status") in WORKFLOW_ACTIVE:
                steps = w.get("steps") or []
                done = sum(1 for s in steps if s.get("status") in ("done", "skipped"))
                out.append({"kind": "workflow", "id": w["id"], "title": w.get("title") or (w.get("request") or "")[:80] or "Agent workflow",
                            "status": w["status"], "progress": _pct(done, len(steps)), "started": w.get("started_at"),
                            "cancel": {"method": "POST", "path": f"/workflows/{w['id']}/cancel"}, "open": "agents"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import knowledge
        for j in list(knowledge.UPLOAD_JOBS.values()):
            if j.get("state") not in UPLOAD_DONE and not j.get("finished"):
                out.append({"kind": "indexing", "id": j["id"], "title": f"Indexing {j.get('filename', 'a document')}", "status": j.get("state") or "running",
                            "progress": _pct(j.get("done"), j.get("total")), "started": None, "cancel": None, "open": "knowledge"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import system_service as system
        for m, p in list(system.PULLS.items()):
            if p.get("status") == "downloading":
                out.append({"kind": "download", "id": m, "title": f"Downloading {m}", "status": "downloading",
                            "progress": _pct(p.get("completed"), p.get("total")), "started": None,
                            "cancel": {"method": "POST", "path": "/setup/models/pull/cancel", "body": {"model": m}}, "open": "models"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import setup_manager
        if setup_manager.JOB.get("status") == "running":
            out.append({"kind": "setup", "id": "setup", "title": f"Automatic setup: {setup_manager.JOB.get('step') or 'working'}", "status": "running",
                        "progress": setup_manager.JOB.get("progress"), "started": setup_manager.JOB.get("started_at"),
                        "cancel": {"method": "POST", "path": "/setup/auto/cancel"}, "open": "system"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import updates
        d = updates.STATE.get("download")
        if d:
            out.append({"kind": "update", "id": "update", "title": "Downloading the app update", "status": "downloading",
                        "progress": _pct(d.get("done"), d.get("total")), "started": None,
                        "cancel": {"method": "POST", "path": "/updates/cancel"}, "open": "system"})
    except Exception:  # noqa: BLE001
        pass
    return out


def summary() -> dict[str, Any]:
    it = items()
    return {"items": it, "count": len(it), "at": int(time.time() * 1000)}
