from contextlib import asynccontextmanager
from datetime import datetime
import json
import logging
from typing import Literal
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict, AwareDatetime
from sqlalchemy.exc import IntegrityError
from maximum_delta.config import settings
from maximum_delta.db import Session, migrate, records, latest, append, stamp
from maximum_delta.portfolio import add_transaction, portfolio
from maximum_delta.market import ingest, history, features
from maximum_delta.broker import GrowwBroker, reconcile
from maximum_delta.research import research, chat
from maximum_delta.service import dashboard, review, decision_response, tick
from maximum_delta.backtesting import backtest

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)


def scheduled_tick():
    with Session() as session:
        try:
            tick(session)
            session.commit()
        except Exception as exc:
            session.rollback()
            append(
                session,
                "run",
                "scheduler",
                {"status": "failed", "error_type": type(exc).__name__},
            )
            session.commit()
            logging.getLogger("maximum_delta").error(
                json.dumps(
                    {"event": "scheduler_failure", "error_type": type(exc).__name__}
                )
            )


@asynccontextmanager
async def lifespan(app):
    migrate()
    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    if settings.scheduler_enabled:
        scheduler.add_job(
            scheduled_tick,
            "interval",
            minutes=5,
            id="review-monitor",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Maximum Delta", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def local_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin
        and origin
        not in (
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        )
    ):
        return JSONResponse(
            {"detail": "Cross-origin writes are disabled"}, status_code=403
        )
    return await call_next(request)


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse(
        {"detail": "Concurrent or duplicate write; refresh and retry."}, status_code=409
    )


def session_dependency():
    with Session() as session:
        yield session
        session.commit()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Transaction(StrictModel):
    reference: str = Field(min_length=1, max_length=100)
    type: Literal[
        "contribution", "withdrawal", "buy", "sell", "dividend", "fee", "tax", "split"
    ]
    timestamp: AwareDatetime
    symbol: str = ""
    amount: float = Field(0, ge=0)
    quantity: float = Field(0, ge=0)
    price: float = Field(0, ge=0)
    fee: float = Field(0, ge=0)
    ratio: float = Field(1, gt=0)


class ImportRow(StrictModel):
    kind: Literal[
        "instrument",
        "price",
        "fundamental",
        "document",
        "evidence",
        "event",
        "benchmark",
        "membership",
        "corporate_action",
    ]
    key: str
    data: dict
    event_time: AwareDatetime
    published_time: AwareDatetime
    effective_time: AwareDatetime
    source: str = Field(min_length=1)
    revision: int = Field(1, ge=1)


class Import(StrictModel):
    rows: list[ImportRow] = Field(min_length=1, max_length=20000)


class Approval(StrictModel):
    action: Literal["approve", "reject"]
    note: str = Field("", max_length=4000)


class Question(StrictModel):
    question: str = Field(min_length=1, max_length=4000)


class Backtest(StrictModel):
    start: AwareDatetime
    end: AwareDatetime
    initial: float = Field(300000, gt=0)
    lookback: int = Field(60, ge=2)
    frequency: int = Field(21, ge=1)
    strategy: Literal["momentum", "equal_weight", "cash"] = "momentum"
    strict: bool = False


@app.get("/api/dashboard")
def get_dashboard(session=Depends(session_dependency)):
    return dashboard(session)


@app.get("/api/portfolio")
def get_portfolio(session=Depends(session_dependency)):
    return portfolio(session)


@app.post("/api/transactions")
def transaction(body: Transaction, session=Depends(session_dependency)):
    return add_transaction(session, body.model_dump(mode="json"))


@app.post("/api/import")
def import_data(body: Import, session=Depends(session_dependency)):
    rows = ingest(session, [r.model_dump(mode="json") for r in body.rows])
    return {"imported": len(rows), "ids": [r["id"] for r in rows]}


@app.post("/api/sync")
def sync(session=Depends(session_dependency)):
    try:
        return reconcile(session, GrowwBroker())
    except Exception as exc:
        session.rollback()
        append(session, "broker_failure", "groww", {"error_type": type(exc).__name__})
        session.commit()
        raise HTTPException(
            502,
            "Groww sync failed. Check credentials, entitlement, and the local logs; known portfolio state was preserved.",
        ) from exc


@app.post("/api/market/{symbol}")
def fetch_market(symbol: str, body: Backtest, session=Depends(session_dependency)):
    instrument = latest(session, "instrument", symbol)
    if not instrument:
        raise ValueError("Import instrument metadata first")
    broker = GrowwBroker()
    from zoneinfo import ZoneInfo

    result = broker.get_historical_data(
        instrument["data"]["symbol"],
        instrument["data"]["exchange"],
        body.start.strftime("%Y-%m-%d %H:%M:%S"),
        body.end.strftime("%Y-%m-%d %H:%M:%S"),
    )
    rows = []
    for candle in result.get("candles", []):
        ts = datetime.fromisoformat(candle[0])
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
        # A daily bar is not available until after the session close.
        ts = ts.replace(hour=16, minute=0, second=0)
        rows.append(
            dict(
                kind="price",
                key=symbol,
                event_time=stamp(ts),
                published_time=stamp(ts),
                effective_time=stamp(ts),
                source="Groww historical candles",
                data=dict(zip(("open", "high", "low", "close", "volume"), candle[1:6])),
            )
        )
    if not rows:
        raise ValueError("Groww returned no historical candles")
    return {"imported": len(ingest(session, rows))}


@app.post("/api/review")
def run_review(session=Depends(session_dependency)):
    return review(session)


@app.post("/api/decisions/{decision_id}/response")
def respond(decision_id: str, body: Approval, session=Depends(session_dependency)):
    return decision_response(session, decision_id, body.action, body.note)


@app.get("/api/securities/{symbol}")
def security(symbol: str, session=Depends(session_dependency)):
    return {
        "instrument": latest(session, "instrument", symbol),
        "prices": history(session, symbol),
        "features": features(history(session, symbol)),
        **{
            kind: records(session, kind, symbol)
            for kind in (
                "fundamental",
                "document",
                "evidence",
                "research",
                "thesis",
                "event",
            )
        },
    }


@app.post("/api/research/{symbol}")
def run_research(symbol: str, session=Depends(session_dependency)):
    if not latest(session, "instrument", symbol):
        raise ValueError("Unknown security")
    return research(session, symbol)


@app.post("/api/chat")
def ask(body: Question, session=Depends(session_dependency)):
    return chat(session, body.question)


@app.post("/api/backtests")
def run_backtest(body: Backtest, session=Depends(session_dependency)):
    return backtest(session, **body.model_dump())


@app.get("/api/backtests")
def get_backtests(session=Depends(session_dependency)):
    return records(session, "backtest")[::-1]


@app.get("/api/health")
def health(session=Depends(session_dependency)):
    return dashboard(session)["health"]


@app.post("/api/market-refresh")
def refresh_all_market(session=Depends(session_dependency)):
    from maximum_delta.data_refresh import refresh_market

    return refresh_market(session)


@app.get("/api/evaluation")
def evaluation(session=Depends(session_dependency)):
    from maximum_delta.evaluation import calibration

    return calibration(session)


@app.post("/api/shadows")
def compare_shadows(body: Backtest, session=Depends(session_dependency)):
    from maximum_delta.evaluation import shadows

    return shadows(session, body.start, body.end, body.initial)
