from contextlib import asynccontextmanager
import json
import logging
from typing import Literal
from urllib.parse import urlparse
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
from maximum_delta.broker import GrowwBroker
from maximum_delta.research import research, chat
from maximum_delta.service import dashboard, review, decision_response, tick
from maximum_delta.backtesting import backtest
from maximum_delta.policy import Policy, active_policy, set_policy
from maximum_delta.risk import drawdown_state
from maximum_delta.tax import annual_summary

logging.getLogger("httpx").setLevel(logging.WARNING)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)


def scheduled_tick():
    with Session() as session:
        try:
            tick(session)
            from maximum_delta.advisor.scheduler import advisor_scheduled_tick

            advisor_scheduled_tick(session)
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


from apps.api.routers.advisor import router as advisor_router
from apps.api.routers.audit import router as audit_router
from apps.api.routers.extended import router as extended_router

app = FastAPI(title="Maximum Delta", version="2.0.0", lifespan=lifespan)
app.include_router(advisor_router)
app.include_router(audit_router)
app.include_router(extended_router)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        host.strip() for host in settings.allowed_hosts.split(",") if host.strip()
    ],
)


@app.middleware("http")
async def local_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    is_loopback_origin = False
    if origin:
        parsed = urlparse(origin)
        try:
            port = parsed.port
            port_ok = port is None or (1 <= port <= 65535)
        except ValueError:
            port = None
            port_ok = False
        host = (parsed.hostname or "").lower()
        expected_netloc = f"{host}:{port}" if port is not None else host
        is_loopback_origin = (
            origin == settings.web_origin
            or (
                port_ok
                and parsed.scheme in ("http", "https")
                and host in ("localhost", "127.0.0.1")
                and parsed.username is None
                and parsed.password is None
                and parsed.netloc.lower() == expected_netloc
                and not parsed.path
                and not parsed.query
                and not parsed.fragment
            )
        )
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin
        and not is_loopback_origin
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
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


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


from maximum_delta.imports import ImportRow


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
    strategy: str = Field("momentum", max_length=100)
    strict: bool = False


@app.get("/api/dashboard")
def get_dashboard(session=Depends(session_dependency, scope="function")):
    return dashboard(session)


@app.get("/api/portfolio")
def get_portfolio(session=Depends(session_dependency, scope="function")):
    return portfolio(session)


@app.post("/api/transactions")
def transaction(
    body: Transaction, session=Depends(session_dependency, scope="function")
):
    return add_transaction(session, body.model_dump(mode="json"))


@app.post("/api/import")
def import_data(body: Import, session=Depends(session_dependency, scope="function")):
    rows = ingest(session, [r.model_dump(mode="json") for r in body.rows])
    return {"imported": len(rows), "ids": [r["id"] for r in rows]}


@app.post("/api/sync")
def sync(session=Depends(session_dependency, scope="function")):
    try:
        from maximum_delta.data_refresh import sync_everything

        return sync_everything(session, GrowwBroker())
    except Exception as exc:
        session.rollback()
        append(session, "broker_failure", "groww", {"error_type": type(exc).__name__})
        session.commit()
        raise HTTPException(
            502,
            "Groww sync failed. Check credentials, entitlement, and the local logs; known portfolio state was preserved.",
        ) from exc


@app.post("/api/market/{symbol}")
def fetch_market(
    symbol: str, body: Backtest, session=Depends(session_dependency, scope="function")
):
    instrument = latest(session, "instrument", symbol)
    if not instrument:
        raise ValueError("Import instrument metadata first")
    broker = GrowwBroker()
    from zoneinfo import ZoneInfo

    if body.start >= body.end:
        raise ValueError("Market history start must be before end")
    from maximum_delta.data_refresh import candle_rows

    result = broker.get_historical_data(
        instrument["data"]["symbol"],
        instrument["data"]["exchange"],
        body.start.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S"),
        body.end.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S"),
    )
    rows = candle_rows(symbol, result)
    if not rows:
        raise ValueError("Groww returned no historical candles")
    return {"imported": len(ingest(session, rows))}


@app.post("/api/review")
def run_review(session=Depends(session_dependency, scope="function")):
    return review(session)


@app.get("/api/policy")
def get_policy(session=Depends(session_dependency, scope="function")):
    return active_policy(session)


@app.post("/api/policy")
def update_policy(
    body: Policy, session=Depends(session_dependency, scope="function")
):
    return set_policy(session, body.model_dump())


@app.get("/api/risk")
def get_risk(session=Depends(session_dependency, scope="function")):
    policy = active_policy(session)
    drawdown = drawdown_state(session, policy)
    decision = latest(session, "decision")
    allocation = (decision or {}).get("data", {}).get("allocation", {})
    return {
        "policy": policy,
        "risk_budget": drawdown,
        "allocation_risk": allocation.get("risk"),
        "sleeves": allocation.get("sleeves"),
        "binding_constraints": allocation.get("binding_constraints", []),
    }


@app.get("/api/tax-summary")
def get_tax_summary(
    year: int | None = None,
    session=Depends(session_dependency, scope="function"),
):
    return annual_summary(session, year)


@app.post("/api/decisions/{decision_id}/response")
def respond(
    decision_id: str,
    body: Approval,
    session=Depends(session_dependency, scope="function"),
):
    return decision_response(session, decision_id, body.action, body.note)


@app.get("/api/securities/{symbol}")
def security(symbol: str, session=Depends(session_dependency, scope="function")):
    from maximum_delta.corporate_actions import adjusted_history
    from maximum_delta.market import fundamentals

    return {
        "instrument": latest(session, "instrument", symbol),
        "prices": history(session, symbol),
        "features": {
            **fundamentals(records(session, "fundamental", symbol, cutoff=stamp())),
            **features(adjusted_history(session, symbol)),
        },
        **{
            kind: records(session, kind, symbol)
            for kind in (
                "fundamental",
                "document",
                "evidence",
                "research",
                "thesis",
                "thesis_rule",
                "event",
            )
        },
    }


@app.post("/api/research/{symbol}")
def run_research(symbol: str, session=Depends(session_dependency, scope="function")):
    if not latest(session, "instrument", symbol):
        raise ValueError("Unknown security")
    return research(session, symbol)


@app.post("/api/chat")
def ask(body: Question, session=Depends(session_dependency, scope="function")):
    return chat(session, body.question)


@app.post("/api/backtests")
def run_backtest(body: Backtest, session=Depends(session_dependency, scope="function")):
    return backtest(session, **body.model_dump())


@app.get("/api/backtests")
def get_backtests(session=Depends(session_dependency, scope="function")):
    return records(session, "backtest")[::-1]


@app.get("/api/health")
def health(session=Depends(session_dependency, scope="function")):
    return dashboard(session)["health"]


@app.post("/api/market-refresh")
def refresh_all_market(session=Depends(session_dependency, scope="function")):
    from maximum_delta.data_refresh import refresh_market

    return refresh_market(session)


@app.get("/api/evaluation")
def evaluation(session=Depends(session_dependency, scope="function")):
    from maximum_delta.evaluation import calibration

    return calibration(session)


@app.post("/api/shadows")
def compare_shadows(
    body: Backtest, session=Depends(session_dependency, scope="function")
):
    from maximum_delta.evaluation import shadows

    return shadows(session, body.start, body.end, body.initial)


@app.get("/api/readiness")
def setup_readiness(session=Depends(session_dependency, scope="function")):
    return dashboard(session)["health"]["readiness"]


class DocumentUpload(StrictModel):
    symbol: str = Field(min_length=1, max_length=100)
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1, max_length=26666672)
    source: str = Field(min_length=1, max_length=4000)
    published_time: AwareDatetime
    title: str = Field("", max_length=300)


@app.post("/api/documents")
def upload_document(
    body: DocumentUpload, session=Depends(session_dependency, scope="function")
):
    from maximum_delta.documents import import_document

    return import_document(session, **body.model_dump())


@app.get("/api/documents/search")
def document_search(
    query: str,
    symbol: str | None = None,
    session=Depends(session_dependency, scope="function"),
):
    from maximum_delta.documents import search_documents

    return {"passages": search_documents(session, query, symbol)}


class ThesisCondition(StrictModel):
    label: str = Field(min_length=1, max_length=300)
    feature: str = Field(pattern=r"^[a-z][a-z0-9_]{0,80}$")
    operator: Literal["gt", "gte", "lt", "lte"]
    threshold: float


class ThesisRules(StrictModel):
    rules: list[ThesisCondition] = Field(max_length=20)


@app.post("/api/securities/{symbol}/thesis-rules")
def save_thesis_rules(
    symbol: str,
    body: ThesisRules,
    session=Depends(session_dependency, scope="function"),
):
    from maximum_delta.db import lock_portfolio

    lock_portfolio(session)
    if not latest(session, "instrument", symbol):
        raise ValueError("Unknown security")
    return append(
        session,
        "thesis_rule",
        symbol,
        body.model_dump(),
        source="User-defined monitoring conditions",
    )


@app.post("/api/feeds-refresh")
def refresh_source_feeds(session=Depends(session_dependency, scope="function")):
    from maximum_delta.feeds import refresh_feeds

    return refresh_feeds(session, force=True)
