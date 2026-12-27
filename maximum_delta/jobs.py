"""Lightweight local background job queue backed by the `jobs` table (no Redis/Celery)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
from uuid import uuid4
from sqlalchemy import select
from .db import Session
from .models import JobRow

logger = logging.getLogger("maximum_delta.jobs")
_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="md-job")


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
    return job_dict(row)


def update_job(job_id: str, progress: int, message: str, status: str = "running", result=None, error: str | None = None):
    with Session() as session:
        row = session.get(JobRow, job_id)
        if not row:
            return
        ts = _now()
        row.status = status
        row.progress = max(0, min(100, int(progress)))
        row.message = message
        steps = json.loads(row.steps_json or "[]")
        steps.append({"time": ts.isoformat(), "progress": row.progress, "message": message})
        row.steps_json = json.dumps(steps[-50:])
        if result is not None:
            row.result_json = json.dumps(result, default=str)
        if error is not None:
            row.error = error
        row.updated_at = ts
        session.commit()


def get_job(session, job_id: str) -> dict | None:
    row = session.get(JobRow, job_id)
    return job_dict(row) if row else None


def list_jobs(session, limit: int = 20) -> list[dict]:
    rows = session.scalars(
        select(JobRow).order_by(JobRow.created_at.desc()).limit(limit)
    ).all()
    return [job_dict(r) for r in rows]


def enqueue(kind: str, target: str, worker_fn, session_factory=Session) -> dict:
    """Persist a job row and execute `worker_fn(report_fn)` on the bounded thread pool."""
    with session_factory() as session:
        job = create_job(session, kind=kind, target=target)
    job_id = job["id"]

    def _run():
        def report(pct: int, msg: str):
            update_job(job_id, pct, msg, status="running")

        try:
            report(5, f"Starting {kind}...")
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
