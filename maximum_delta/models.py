"""Typed indexed read projections synchronized from the append-only `records` log.

`records` remains the immutable forensic source of truth. These tables exist so
dashboards, backtests, FTS document search, and background jobs stay fast with
zero external infrastructure.
"""

from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    Boolean,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SchemaMigration(Base):
    __tablename__ = "schema_migrations"
    version: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    checksum: Mapped[str] = mapped_column(String(64))
    applied_at: Mapped[str] = mapped_column(String(40))


class InstrumentRow(Base):
    __tablename__ = "instruments"
    symbol: Mapped[str] = mapped_column(String(120), primary_key=True)
    isin: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    exchange: Mapped[str] = mapped_column(String(10))
    trading_symbol: Mapped[str] = mapped_column(String(80))
    company_name: Mapped[str] = mapped_column(Text)
    sector: Mapped[str] = mapped_column(String(120), default="Unknown")
    theme: Mapped[str | None] = mapped_column(String(120), nullable=True)
    segment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    market_cap: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    instrument_type: Mapped[str] = mapped_column(String(20))
    equity_tax_qualified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="active")
    listing_date: Mapped[str] = mapped_column(String(16))
    small_cap: Mapped[bool] = mapped_column(Boolean, default=False)
    sleeve: Mapped[str | None] = mapped_column(String(40), nullable=True)
    constituents_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_record_id: Mapped[str] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PriceDailyRow(Base):
    __tablename__ = "prices_daily"
    __table_args__ = (
        Index("ix_prices_daily_date_symbol", "trade_date", "symbol"),
    )
    symbol: Mapped[str] = mapped_column(String(120), primary_key=True)
    trade_date: Mapped[str] = mapped_column(String(10), primary_key=True)
    open: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    high: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    low: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    close: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    volume: Mapped[Decimal] = mapped_column(Numeric(24, 4))
    source: Mapped[str] = mapped_column(Text)
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    raw_record_id: Mapped[str] = mapped_column(String(36))


class LedgerEventRow(Base):
    __tablename__ = "ledger_events"
    __table_args__ = (Index("ix_ledger_events_symbol_time", "symbol", "event_at"),)
    reference: Mapped[str] = mapped_column(String(120), primary_key=True)
    type: Mapped[str] = mapped_column(String(24), index=True)
    symbol: Mapped[str] = mapped_column(String(120), default="")
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), default=Decimal("0"))
    price: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    fee: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    ratio: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=Decimal("1"))
    source: Mapped[str] = mapped_column(Text)
    raw_record_id: Mapped[str] = mapped_column(String(36))


class CorporateActionRow(Base):
    __tablename__ = "corporate_actions"
    __table_args__ = (
        UniqueConstraint("identity_key", name="uq_corporate_actions_identity"),
        Index("ix_corp_actions_symbol_eff", "symbol", "effective_date"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    identity_key: Mapped[str] = mapped_column(String(220))
    symbol: Mapped[str] = mapped_column(String(120), index=True)
    action_type: Mapped[str] = mapped_column(String(24))
    effective_date: Mapped[str] = mapped_column(String(40))
    ratio: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    amount_per_share: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    recovery_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    content_hash: Mapped[str] = mapped_column(String(64))
    raw_record_id: Mapped[str] = mapped_column(String(36))


class DocChunkRow(Base):
    __tablename__ = "doc_chunks"
    __table_args__ = (
        Index("ix_doc_chunks_symbol_doc", "symbol", "document_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(36), index=True)
    symbol: Mapped[str] = mapped_column(String(120), index=True)
    title: Mapped[str] = mapped_column(Text, default="")
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offset: Mapped[int] = mapped_column(Integer, default=0)
    section_hint: Mapped[str] = mapped_column(String(60), default="general")
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JobRow(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_created", "status", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    target: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="Queued")
    steps_json: Mapped[str] = mapped_column(Text, default="[]")
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AppMetaRow(Base):
    __tablename__ = "app_meta"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
