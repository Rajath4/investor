"""Lightweight local background job queue.

Progress updates are held in memory (never contend for the SQLite write lock while a long
review transaction is open); only the queued and terminal states are persisted to `jobs`.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
import threading
import time
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from .db import Session
from .models import JobRow

logger = logging.getLogger("maximum_delta.jobs")
_EXECUTOR = ThreadPoolExecutor(max_workers=3, thread_name_prefix="md-job")
_LIVE: dict[str, dict] = {}
_LIVE_LOCK = threading.Lock()

JOB_LABELS = {
    "v2_sync": "Groww sync",
    "v2_review": "portfolio review",
    "v2_market_scan": "market scan",
}


def _now():
    return datetime.now(timezone.utc)


def job_dict(row: JobRow) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "target": row.target,
        "status": row.status,
        "progress": row.progress,
        "message": row.message,
        "steps": json.loads(row.steps_json or "[]"),
        "result": json.loads(row.result_json) if row.result_json else None,
        "error": row.error,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def create_job(session, kind: str, target: str = "", message: str = "Queued") -> dict:
    ts = _now()
    row = JobRow(
        id=str(uuid4()),
        kind=kind,
        target=target,
        status="queued",
        progress=0,
        message=message,
        steps_json=json.dumps([{"time": ts.isoformat(), "progress": 0, "message": message}]),
        result_json=None,
        error=None,
        created_at=ts,
        updated_at=ts,
    )
    session.add(row)
    session.commit()
    with _LIVE_LOCK:
        _LIVE[row.id] = {
            "status": "queued",
            "progress": 0,
            "message": message,
            "steps": json.loads(row.steps_json),
            "result": None,
            "error": None,
            "updated_at": ts.isoformat(),
        }
    return job_dict(row)


def _persist_terminal(job_id: str, live: dict):
    for attempt in range(4):
        try:
            with Session() as session:
                row = session.get(JobRow, job_id)
                if not row:
                    return
                row.status = live["status"]
                row.progress = live["progress"]
                row.message = live["message"]
                row.steps_json = json.dumps(live["steps"][-50:])
                if live.get("result") is not None:
                    row.result_json = json.dumps(live["result"], default=str)
                if live.get("error") is not None:
                    row.error = live["error"]
                row.updated_at = _now()
                session.commit()
                return
        except OperationalError:
            time.sleep(0.6 * (attempt + 1))
    logger.warning("job_terminal_persist_skipped id=%s (kept in memory)", job_id)


def update_job(job_id: str, progress: int, message: str, status: str = "running", result=None, error: str | None = None):
    ts = _now().isoformat()
    with _LIVE_LOCK:
        live = _LIVE.setdefault(
            job_id,
            {"status": status, "progress": 0, "message": "", "steps": [], "result": None, "error": None, "updated_at": ts},
        )
        live["status"] = status
        live["progress"] = max(0, min(100, int(progress)))
        live["message"] = message
        live["steps"].append({"time": ts, "progress": live["progress"], "message": message})
        live["steps"] = live["steps"][-50:]
        if result is not None:
            live["result"] = result
        if error is not None:
            live["error"] = error
        live["updated_at"] = ts
        snapshot = dict(live)
        if status in ("done", "failed") and len(_LIVE) > 60:
            for old in sorted(_LIVE, key=lambda k: _LIVE[k]["updated_at"])[:20]:
                if old != job_id and _LIVE[old]["status"] in ("done", "failed"):
                    _LIVE.pop(old, None)
    if status in ("done", "failed"):
        _persist_terminal(job_id, snapshot)


def get_job(session, job_id: str) -> dict | None:
    row = session.get(JobRow, job_id)
    base = job_dict(row) if row else None
    with _LIVE_LOCK:
        live = dict(_LIVE.get(job_id) or {})
    if live:
        merged = base or {"id": job_id, "kind": "job", "target": "", "created_at": None}
        merged.update(
            status=live["status"],
            progress=live["progress"],
            message=live["message"],
            steps=live["steps"],
            result=live["result"],
            error=live["error"],
            updated_at=live["updated_at"],
        )
        return merged
    return base


def list_jobs(session, limit: int = 20) -> list[dict]:
    rows = session.scalars(select(JobRow).order_by(JobRow.created_at.desc()).limit(limit)).all()
    return [get_job(session, r.id) or job_dict(r) for r in rows]


def enqueue(kind: str, target: str, worker_fn, session_factory=Session) -> dict:
    """Persist a job row and execute `worker_fn(report_fn)` on the bounded thread pool."""
    label = JOB_LABELS.get(kind, kind.replace("_", " "))
    with session_factory() as session:
        job = create_job(session, kind=kind, target=target, message="Queued")
    job_id = job["id"]

    def _run():
        def report(pct: int, msg: str):
            update_job(job_id, pct, msg, status="running")

        try:
            report(5, f"Starting {label}...")
            result = worker_fn(report)
            update_job(job_id, 100, "Completed", status="done", result=result)
        except Exception as exc:
            logger.exception("background_job_failed kind=%s id=%s", kind, job_id)
            update_job(
                job_id,
                100,
                f"Failed: {type(exc).__name__}",
                status="failed",
                error=str(exc),
            )

    _EXECUTOR.submit(_run)
    return job
