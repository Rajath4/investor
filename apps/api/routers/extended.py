"""Extended endpoints: Groww token/CSV/bootstrap, free feeds, simulator, jobs SSE, briefs, tax CSV."""

import asyncio
import json
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from maximum_delta.alerts import latest_brief, record_daily_brief
from maximum_delta.backtesting import backtest, decision_override_shadow
from maximum_delta.broker import (
    GrowwBroker,
    build_bootstrap_draft,
    set_groww_token,
    token_status,
)
from maximum_delta.db import Session, engine
from maximum_delta.free_feeds import import_benchmark_tri_csv, import_bhavcopy
from maximum_delta.groww_csv import import_groww_csv
from maximum_delta.jobs import enqueue, get_job, list_jobs
from maximum_delta.migrations import status as migration_status
from maximum_delta.portfolio import portfolio
from maximum_delta.quant import universe
from maximum_delta.research import research
from maximum_delta.risk import etf_overlap_xray
from maximum_delta.service import review
from maximum_delta.simulate import run_simulation
from maximum_delta.tax import annual_summary, export_csv

router = APIRouter(prefix="/api", tags=["extended"])


def _session():
    with Session() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class TokenUpdate(Strict):
    token: str = Field(min_length=1, max_length=8192)
    expires_at: str | None = None
    persist: bool = True


class GrowwCsvBody(Strict):
    csv_text: str = Field(min_length=1, max_length=10_000_000)
    dry_run: bool = True
    auto_fund_opening: bool = False


class BhavcopyBody(Strict):
    csv_text: str = Field(min_length=1, max_length=20_000_000)
    only_tracked: bool = True


class BenchmarkTriBody(Strict):
    csv_text: str = Field(min_length=1, max_length=10_000_000)
    symbol: str = Field("NIFTY500TRI", min_length=1, max_length=40)


class SimTrade(Strict):
    symbol: str
    side: Literal["buy", "sell"]
    quantity: float = Field(gt=0)
    price: float | None = Field(default=None, gt=0)


class SimulateBody(Strict):
    market_shock: float = Field(0.0, ge=-0.95, le=5.0)
    sector_shocks: dict[str, float] = Field(default_factory=dict)
    symbol_shocks: dict[str, float] = Field(default_factory=dict)
    proposed_trades: list[SimTrade] = Field(default_factory=list)


class JobLaunchBody(Strict):
    symbol: str = ""
    start: str = ""
    end: str = ""
    strategy: str = "momentum"


@router.get("/broker/token")
def get_broker_token():
    return token_status()


@router.post("/broker/token")
def update_broker_token(body: TokenUpdate):
    return set_groww_token(body.token, expires_at=body.expires_at, persist=body.persist)


class ApplyFillItem(Strict):
    reference: str = Field(min_length=1, max_length=120)
    type: Literal["buy", "sell"]
    symbol: str = Field(min_length=1, max_length=120)
    timestamp: str
    quantity: float = Field(gt=0)
    price: float = Field(gt=0)
    fee: float = Field(0.0, ge=0)
    amount: float = 0.0
    ratio: float = 1.0


class ApplyFillsBody(Strict):
    fills: list[ApplyFillItem] = Field(min_length=1, max_length=500)


@router.post("/sync/apply-fills")
def apply_detected_fills(body: ApplyFillsBody, session=Depends(_session, scope="function")):
    from maximum_delta.portfolio import add_transaction

    recorded = []
    for item in body.fills:
        rec = add_transaction(session, item.model_dump())
        recorded.append(rec["id"])
    return {"recorded": len(recorded), "ids": recorded}


@router.post("/broker/bootstrap")
def bootstrap_groww(session=Depends(_session, scope="function")):
    try:
        return build_bootstrap_draft(session, GrowwBroker())
    except Exception as exc:
        raise HTTPException(
            502,
            f"Groww bootstrap failed ({type(exc).__name__}). Refresh your daily token in Settings.",
        ) from exc


@router.post("/import/groww-csv")
def upload_groww_csv(body: GrowwCsvBody, session=Depends(_session, scope="function")):
    return import_groww_csv(
        session,
        body.csv_text,
        dry_run=body.dry_run,
        auto_fund_opening=body.auto_fund_opening,
    )


@router.post("/import/bhavcopy")
def upload_bhavcopy(body: BhavcopyBody, session=Depends(_session, scope="function")):
    return import_bhavcopy(session, body.csv_text, only_tracked=body.only_tracked)


@router.post("/import/benchmark-tri")
def upload_benchmark_tri(
    body: BenchmarkTriBody, session=Depends(_session, scope="function")
):
    return import_benchmark_tri_csv(session, body.csv_text, symbol=body.symbol)


@router.post("/simulate")
def simulate(body: SimulateBody, session=Depends(_session, scope="function")):
    return run_simulation(
        session,
        market_shock=body.market_shock,
        sector_shocks=body.sector_shocks,
        symbol_shocks=body.symbol_shocks,
        proposed_trades=[t.model_dump() for t in body.proposed_trades],
    )


@router.get("/portfolio/xray")
def portfolio_xray(session=Depends(_session, scope="function")):
    return etf_overlap_xray(portfolio(session), universe(session))


@router.get("/tax-summary/export")
def export_tax_csv(
    year: int | None = None, session=Depends(_session, scope="function")
):
    summary = annual_summary(session, year)
    csv_data = export_csv(summary)
    return PlainTextResponse(
        content=csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="maximum-delta-tax-fy-{summary["financial_year"]}.csv"'
        },
    )


@router.get("/jobs")
def get_jobs(limit: int = 20, session=Depends(_session, scope="function")):
    return {"jobs": list_jobs(session, limit=min(100, max(1, limit)))}


@router.get("/jobs/{job_id}")
def get_job_status(job_id: str, session=Depends(_session, scope="function")):
    job = get_job(session, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@router.get("/jobs/{job_id}/stream")
async def stream_job(job_id: str):
    async def event_gen():
        last_key = ""
        for _ in range(1500):
            with Session() as session:
                job = get_job(session, job_id)
            if not job:
                yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                return
            key = f"{job['status']}:{job['progress']}:{len(job['steps'])}"
            if key != last_key:
                last_key = key
                yield f"data: {json.dumps(job)}\n\n"
            if job["status"] in ("done", "failed"):
                return
            await asyncio.sleep(0.5)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.post("/jobs/{kind}")
def launch_job(kind: Literal["review", "research", "market_refresh", "backtest", "daily_brief"], body: JobLaunchBody):
    if kind == "review":
        def _work(report):
            report(20, "Running portfolio review & policy checks...")
            with Session() as s:
                res = review(s)
                s.commit()
            report(90, "Decision journal updated")
            return {"decision_id": res["id"], "status": res["data"]["status"]}
        return enqueue("review", "portfolio", _work)

    if kind == "research":
        if not body.symbol:
            raise ValueError("symbol is required for research job")
        sym = body.symbol.upper()
        def _work(report):
            report(15, f"Retrieving role-targeted filings & Q-o-Q delta for {sym}...")
            with Session() as s:
                res = research(s, sym, parallel=True)
                s.commit()
            report(95, "Thesis updated")
            return {"research_id": res["id"], "status": res["data"]["status"]}
        return enqueue("research", sym, _work)

    if kind == "market_refresh":
        def _work(report):
            from maximum_delta.data_refresh import refresh_market
            report(20, "Refreshing Groww daily candles...")
            with Session() as s:
                res = refresh_market(s)
                s.commit()
            return res
        return enqueue("market_refresh", "groww", _work)

    if kind == "backtest":
        if not body.start or not body.end:
            raise ValueError("start and end are required for backtest job")
        def _work(report):
            report(20, f"Running vectorized backtest ({body.strategy})...")
            with Session() as s:
                res = backtest(s, body.start, body.end, strategy=body.strategy)
                s.commit()
            return {"backtest_id": res["id"], "metrics": res["data"]["metrics"]}
        return enqueue("backtest", body.strategy, _work)

    def _brief(report):
        report(30, "Generating Daily Brief...")
        with Session() as s:
            res = record_daily_brief(s, send_external=True)
            s.commit()
        return {"brief_id": res["id"], "headline": res["data"]["headline"]}
    return enqueue("daily_brief", "portfolio", _brief)


@router.get("/alerts/brief")
def get_brief(session=Depends(_session, scope="function")):
    existing = latest_brief(session)
    if existing:
        return existing
    return record_daily_brief(session, send_external=False)


@router.post("/alerts/brief")
def generate_brief(send_external: bool = False, session=Depends(_session, scope="function")):
    return record_daily_brief(session, send_external=send_external)


@router.get("/backtests/override-shadow")
def get_override_shadow(session=Depends(_session, scope="function")):
    return decision_override_shadow(session)


@router.get("/migrations")
def get_migrations():
    return migration_status(engine)
