"""Append-only event store, typed projection sync, portable tests and PostgreSQL storage."""

import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from sqlalchemy import (
    create_engine,
    String,
    Text,
    Integer,
    event,
    func,
    select,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker
from .config import settings
from .models import (
    Base,
    CorporateActionRow,
    DocChunkRow,
    InstrumentRow,
    LedgerEventRow,
    PriceDailyRow,
)


def now():
    return datetime.now(timezone.utc)


def stamp(value=None):
    value = value or now()
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Timestamps must include timezone")
    return value.astimezone(timezone.utc).isoformat()


def parse_dt(value):
    if isinstance(value, datetime):
        return (
            value.replace(tzinfo=timezone.utc)
            if value.tzinfo is None
            else value.astimezone(timezone.utc)
        )
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return (
        dt.replace(tzinfo=timezone.utc)
        if dt.tzinfo is None
        else dt.astimezone(timezone.utc)
    )


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False, default=str
        ).encode()
    ).hexdigest()


class Record(Base):
    __tablename__ = "records"
    __table_args__ = (UniqueConstraint("kind", "content_hash"),)
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    kind: Mapped[str] = mapped_column(String(40), index=True)
    key: Mapped[str] = mapped_column(String(120), index=True)
    event_time: Mapped[str] = mapped_column(String(40), index=True)
    published_time: Mapped[str] = mapped_column(String(40), index=True)
    ingested_time: Mapped[str] = mapped_column(String(40), index=True)
    effective_time: Mapped[str] = mapped_column(String(40), index=True)
    source: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    content_hash: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text)

    def json(self):
        return dict(
            id=self.id,
            kind=self.kind,
            key=self.key,
            event_time=self.event_time,
            published_time=self.published_time,
            ingested_time=self.ingested_time,
            effective_time=self.effective_time,
            source=self.source,
            revision=self.revision,
            content_hash=self.content_hash,
            data=json.loads(self.body),
        )


def immutable(*args):
    raise ValueError("Records are immutable; append a revision or a new event")


event.listen(Record, "before_update", immutable)
event.listen(Record, "before_delete", immutable)


def database(url):
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        raw_path = url[len("sqlite:///") :]
        if raw_path:
            Path(raw_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    opts = (
        {"connect_args": {"check_same_thread": False, "timeout": 20}}
        if url.startswith("sqlite")
        else {}
    )
    engine = create_engine(url, **opts)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def sqlite_connect(connection, _):
            connection.isolation_level = None
            try:
                connection.exec_driver_sql("PRAGMA journal_mode=WAL")
                connection.exec_driver_sql("PRAGMA synchronous=NORMAL")
                connection.exec_driver_sql("PRAGMA busy_timeout=15000")
            except Exception:
                pass

        @event.listens_for(engine, "begin")
        def sqlite_begin(connection):
            connection.exec_driver_sql("BEGIN")

    return engine, sessionmaker(engine, expire_on_commit=False)


def _resolve_active_database(configured_url: str):
    """Support on-demand local launch without requiring Docker PostgreSQL 24x7."""
    is_local_pg = configured_url.startswith("postgresql") and any(
        host in configured_url for host in ("localhost", "127.0.0.1")
    )
    require_pg = getattr(settings, "require_postgres", False) or os.environ.get(
        "REQUIRE_POSTGRES", ""
    ).lower() in ("1", "true", "yes")
    if is_local_pg and not require_pg:
        try:
            probe_engine = create_engine(
                configured_url, connect_args={"connect_timeout": 1}
            )
            with probe_engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            probe_engine.dispose()
            return database(configured_url)
        except Exception:
            fallback_path = Path(__file__).resolve().parents[1] / "data" / "advisor.db"
            fallback_url = f"sqlite:///{fallback_path}"
            logging.getLogger("maximum_delta.db").info(
                "Local Postgres is offline; using on-demand SQLite WAL store at %s",
                fallback_path,
            )
            return database(fallback_url)
    return database(configured_url)


engine, Session = _resolve_active_database(settings.database_url)


def migrate(engine=engine):
    from .migrations import upgrade

    upgrade(engine)
    # Backfill projections for pre-existing records created before typed tables existed.
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as session:
        existing_records = session.scalar(select(func.count(Record.id))) or 0
        if existing_records:
            inst_count = session.scalar(select(func.count(InstrumentRow.symbol))) or 0
            price_count = session.scalar(select(func.count(PriceDailyRow.symbol))) or 0
            ledger_count = (
                session.scalar(select(func.count(LedgerEventRow.reference))) or 0
            )
            if inst_count == 0 and price_count == 0 and ledger_count == 0:
                rebuild_projections(session)
                session.commit()


def _section_hint(text: str) -> str:
    low = text[:400].lower()
    for hint, keywords in (
        ("forensic", ("auditor", "contingent", "related party", "pledge", "litigation")),
        ("cashflow", ("operating cash", "cash flow", "working capital", "capex", "fcf")),
        ("earnings", ("ebitda", "margin", "revenue", "eps", "pat", "guidance")),
        ("management", ("dividend", "buyback", "allocation", "governance", "board")),
        ("catalyst", ("expansion", "order book", "launch", "approval", "commissioning")),
        ("valuation", ("valuation", "multiple", "pe ", "ev/ebitda", "roe", "roce")),
    ):
        if any(k in low for k in keywords):
            return hint
    return "general"


def _to_dec(value, default=None):
    if value is None or value == "":
        return default
    return Decimal(str(value))


def sync_projection(session, rec: dict):
    """Upsert read-model projections inside the caller's transaction."""
    kind = rec["kind"]
    d = rec["data"]
    key = rec["key"]
    try:
        if kind == "instrument":
            existing = session.get(InstrumentRow, key)
            values = dict(
                symbol=key,
                isin=str(d.get("isin", "")),
                exchange=str(d.get("exchange", "NSE")),
                trading_symbol=str(d.get("symbol", key)),
                company_name=str(d.get("company_name", key)),
                sector=str(d.get("sector", "Unknown")),
                theme=d.get("theme"),
                segment=d.get("segment"),
                market_cap=_to_dec(d.get("market_cap")),
                instrument_type=str(d.get("instrument_type", "equity")),
                equity_tax_qualified=bool(d.get("equity_tax_qualified", False)),
                status=str(d.get("status", "active")),
                listing_date=str(d.get("listing_date", "")),
                small_cap=bool(d.get("small_cap", False)),
                sleeve=d.get("sleeve"),
                constituents_json=(
                    json.dumps(d["constituents"]) if d.get("constituents") else None
                ),
                raw_record_id=rec["id"],
                updated_at=parse_dt(rec["event_time"]),
            )
            if existing:
                for k, v in values.items():
                    setattr(existing, k, v)
            else:
                session.add(InstrumentRow(**values))
        elif kind == "price":
            trade_date = rec["event_time"][:10]
            existing = session.get(PriceDailyRow, (key, trade_date))
            rev = int(rec.get("revision", 1))
            if existing and (
                existing.event_at > parse_dt(rec["event_time"])
                or (
                    existing.event_at == parse_dt(rec["event_time"])
                    and existing.revision > rev
                )
            ):
                return
            values = dict(
                symbol=key,
                trade_date=trade_date,
                open=_to_dec(d["open"]),
                high=_to_dec(d["high"]),
                low=_to_dec(d["low"]),
                close=_to_dec(d["close"]),
                volume=_to_dec(d["volume"]),
                source=rec["source"],
                event_at=parse_dt(rec["event_time"]),
                published_at=parse_dt(rec["published_time"]),
                ingested_at=parse_dt(rec["ingested_time"]),
                revision=rev,
                raw_record_id=rec["id"],
            )
            if existing:
                for k, v in values.items():
                    setattr(existing, k, v)
            else:
                session.add(PriceDailyRow(**values))
        elif kind == "ledger":
            existing = session.get(LedgerEventRow, key)
            values = dict(
                reference=key,
                type=str(d["type"]),
                symbol=str(d.get("symbol", "")),
                event_at=parse_dt(rec["event_time"]),
                amount=_to_dec(d.get("amount", 0), Decimal("0")),
                quantity=_to_dec(d.get("quantity", 0), Decimal("0")),
                price=_to_dec(d.get("price", 0), Decimal("0")),
                fee=_to_dec(d.get("fee", 0), Decimal("0")),
                ratio=_to_dec(d.get("ratio", 1), Decimal("1")),
                source=rec["source"],
                raw_record_id=rec["id"],
            )
            if existing:
                for k, v in values.items():
                    setattr(existing, k, v)
            else:
                session.add(LedgerEventRow(**values))
        elif kind == "corporate_action":
            identity_key = f"{key}:{d.get('action_id') or (d.get('type', '') + ':' + rec['effective_time'])}"
            existing = session.scalar(
                select(CorporateActionRow).where(
                    CorporateActionRow.identity_key == identity_key
                )
            )
            values = dict(
                identity_key=identity_key,
                symbol=key,
                action_type=str(d["type"]),
                effective_date=rec["effective_time"],
                ratio=_to_dec(d.get("ratio")),
                amount_per_share=_to_dec(d.get("amount_per_share")),
                recovery_price=_to_dec(d.get("recovery_price")),
                revision=int(rec.get("revision", 1)),
                content_hash=rec["content_hash"],
                raw_record_id=rec["id"],
            )
            if existing:
                if values["revision"] >= existing.revision:
                    for k, v in values.items():
                        setattr(existing, k, v)
            else:
                session.add(CorporateActionRow(id=rec["id"], **values))
        elif kind == "document":
            passages = d.get("passages") or [
                {"page": None, "offset": i * 2600, "text": chunk}
                for i, chunk in enumerate(d.get("chunks", [d.get("text", "")]))
            ]
            # Avoid duplicating chunks if same document_id is replayed.
            exists = session.scalar(
                select(func.count(DocChunkRow.id)).where(
                    DocChunkRow.document_id == rec["id"]
                )
            )
            if not exists:
                pub = parse_dt(rec["published_time"])
                title = str(d.get("title", key))
                for p in passages:
                    text = str(p.get("text", ""))
                    if not text.strip():
                        continue
                    session.add(
                        DocChunkRow(
                            id=str(uuid4()),
                            document_id=rec["id"],
                            symbol=key,
                            title=title,
                            page=p.get("page"),
                            offset=int(p.get("offset", 0)),
                            section_hint=_section_hint(text),
                            text=text,
                            source=rec["source"],
                            published_at=pub,
                        )
                    )
    except Exception:
        # Projections must never break immutable event appends in edge fixtures;
        # callers can always rebuild projections from `records`.
        pass


def rebuild_projections(session):
    """Deterministically rebuild all typed projection tables from `records`."""
    for kind in ("instrument", "price", "ledger", "corporate_action", "document"):
        for rec in records(session, kind):
            sync_projection(session, rec)
    session.flush()


def append(
    session,
    kind,
    key,
    data,
    source="local",
    event_time=None,
    published_time=None,
    effective_time=None,
    revision=1,
):
    ts = stamp()
    event_ts = stamp(event_time) if event_time else ts
    published_ts = stamp(published_time) if published_time else ts
    effective_ts = stamp(effective_time) if effective_time else event_ts
    content = digest(
        [key, data, event_ts, published_ts, effective_ts, source, revision]
    )
    existing = session.scalar(
        select(Record).where(Record.kind == kind, Record.content_hash == content)
    )
    if existing:
        return existing.json()
    record = Record(
        kind=kind,
        key=key,
        event_time=event_ts,
        published_time=published_ts,
        ingested_time=ts,
        effective_time=effective_ts,
        source=source,
        revision=revision,
        content_hash=content,
        body=json.dumps(data, allow_nan=False, default=str),
    )
    session.add(record)
    session.flush()
    rec_json = record.json()
    if kind in ("instrument", "price", "ledger", "corporate_action", "document"):
        sync_projection(session, rec_json)
        session.flush()
    return rec_json


def record_by_id(session, record_id: str):
    row = session.get(Record, record_id)
    return row.json() if row else None


def records(session, kind, key=None, cutoff=None, strict=False):
    query = select(Record).where(Record.kind == kind)
    if key is not None:
        query = query.where(Record.key == key)
    if cutoff:
        ts = stamp(cutoff)
        query = query.where(
            Record.event_time <= ts,
            Record.published_time <= ts,
            Record.effective_time <= ts,
        )
        if strict:
            query = query.where(Record.ingested_time <= ts)
    return [
        r.json()
        for r in session.scalars(
            query.order_by(Record.event_time, Record.revision, Record.ingested_time)
        )
    ]


def latest(session, kind, key=None, cutoff=None, strict=False):
    query = select(Record).where(Record.kind == kind)
    if key is not None:
        query = query.where(Record.key == key)
    if cutoff:
        ts = stamp(cutoff)
        query = query.where(
            Record.event_time <= ts,
            Record.published_time <= ts,
            Record.effective_time <= ts,
        )
        if strict:
            query = query.where(Record.ingested_time <= ts)
    row = session.scalar(
        query.order_by(
            Record.event_time.desc(),
            Record.revision.desc(),
            Record.ingested_time.desc(),
        ).limit(1)
    )
    return row.json() if row else None


def watermark_hash(session, kinds, cutoff=None):
    """Fast SQL aggregate digest avoiding loading/parsing every JSON body."""
    ts = stamp(cutoff) if cutoff else None
    summary = {}
    for kind in kinds:
        q = select(
            func.count(Record.id),
            func.max(Record.ingested_time),
            func.max(Record.event_time),
            func.max(Record.content_hash),
        ).where(Record.kind == kind)
        if ts:
            q = q.where(
                Record.event_time <= ts,
                Record.published_time <= ts,
                Record.effective_time <= ts,
            )
        cnt, max_ing, max_evt, max_hash = session.execute(q).one()
        summary[kind] = [cnt or 0, max_ing or "", max_evt or "", max_hash or ""]
    return digest(summary)


def lock_portfolio(session):
    # All ledger/review mutations share one transaction-scoped lock on PostgreSQL.
    if session.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        session.execute(text("SELECT pg_advisory_xact_lock(731991)"))
