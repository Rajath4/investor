"""On-demand forensic lineage, raw record inspection, snapshot diff & ⌘K search."""

from fastapi import APIRouter, Depends, Query
from maximum_delta.audit import quick_search, snapshot_diff, trace_entity
from maximum_delta.db import Session, record_by_id

router = APIRouter(prefix="/api", tags=["audit"])


def _session():
    with Session() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


@router.get("/lineage/{entity_type}/{entity_id:path}")
def get_lineage(entity_type: str, entity_id: str, session=Depends(_session, scope="function")):
    return trace_entity(session, entity_type, entity_id)


@router.get("/snapshots/diff")
def get_snapshot_diff(
    from_id: str = Query(..., alias="from"),
    to_id: str = Query(..., alias="to"),
    session=Depends(_session, scope="function"),
):
    return snapshot_diff(session, from_id, to_id)


@router.get("/records/{record_id}")
def get_raw_record(record_id: str, session=Depends(_session, scope="function")):
    rec = record_by_id(session, record_id)
    if not rec:
        raise ValueError("Record not found")
    return rec


@router.get("/search")
def search(q: str = "", limit: int = 15, session=Depends(_session, scope="function")):
    return {"results": quick_search(session, q, limit=min(50, max(1, limit)))}
