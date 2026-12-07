"""Append-only event store, portable tests and local PostgreSQL production storage."""

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (
    create_engine,
    String,
    Text,
    Integer,
    event,
    select,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from .config import settings


def now():
    return datetime.now(timezone.utc)


def stamp(value=None):
    value = value or now()
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Timestamps must include timezone")
    return value.astimezone(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


class Base(DeclarativeBase):
    pass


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
    opts = (
        {"connect_args": {"check_same_thread": False}}
        if url.startswith("sqlite")
        else {}
    )
    engine = create_engine(url, **opts)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def sqlite_connect(connection, _):
            connection.isolation_level = None
        @event.listens_for(engine, "begin")
        def sqlite_begin(connection):
            connection.exec_driver_sql("BEGIN")
    return engine, sessionmaker(engine, expire_on_commit=False)


engine, Session = database(settings.database_url)


def migrate(engine=engine):
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.exec_driver_sql("""CREATE OR REPLACE FUNCTION deny_record_mutation() RETURNS trigger AS $$
                BEGIN RAISE EXCEPTION 'Records are append-only'; END; $$ LANGUAGE plpgsql""")
            connection.exec_driver_sql(
                "DROP TRIGGER IF EXISTS immutable_records ON records"
            )
            connection.exec_driver_sql(
                "CREATE TRIGGER immutable_records BEFORE UPDATE OR DELETE ON records FOR EACH ROW EXECUTE FUNCTION deny_record_mutation()"
            )
    else:
        with engine.begin() as connection:
            for operation in ("UPDATE", "DELETE"):
                connection.exec_driver_sql(
                    f"CREATE TRIGGER IF NOT EXISTS immutable_{operation.lower()} BEFORE {operation} ON records BEGIN SELECT RAISE(ABORT, 'Records are append-only'); END"
                )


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
        body=json.dumps(data, allow_nan=False),
    )
    session.add(record)
    session.flush()
    return record.json()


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


def latest(session, kind, key=None, cutoff=None):
    rows = records(session, kind, key, cutoff)
    return rows[-1] if rows else None


def lock_portfolio(session):
    # All ledger/review mutations share one transaction-scoped lock on PostgreSQL.
    if session.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        session.execute(text("SELECT pg_advisory_xact_lock(731991)"))
