"""Versioned idempotent schema migrations (zero external dependencies).

Supports upgrade, downgrade, and status inspection on both PostgreSQL and SQLite.
"""

from datetime import datetime, timezone
import hashlib
from sqlalchemy import inspect, select, text
from .models import Base, SchemaMigration


def _checksum(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _up_001_records_and_triggers(engine):
    Base.metadata.tables["records"].create(bind=engine, checkfirst=True)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.exec_driver_sql(
                """CREATE OR REPLACE FUNCTION deny_record_mutation() RETURNS trigger AS $$
                BEGIN RAISE EXCEPTION 'Records are append-only'; END; $$ LANGUAGE plpgsql"""
            )
            conn.exec_driver_sql("DROP TRIGGER IF EXISTS immutable_records ON records")
            conn.exec_driver_sql(
                "CREATE TRIGGER immutable_records BEFORE UPDATE OR DELETE ON records "
                "FOR EACH ROW EXECUTE FUNCTION deny_record_mutation()"
            )
    else:
        with engine.begin() as conn:
            for op in ("UPDATE", "DELETE"):
                conn.exec_driver_sql(
                    f"CREATE TRIGGER IF NOT EXISTS immutable_{op.lower()} "
                    f"BEFORE {op} ON records "
                    "BEGIN SELECT RAISE(ABORT, 'Records are append-only'); END"
                )


def _down_001_records_and_triggers(engine):
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TRIGGER IF EXISTS immutable_records ON records")
            conn.exec_driver_sql("DROP FUNCTION IF EXISTS deny_record_mutation()")
    else:
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TRIGGER IF EXISTS immutable_update")
            conn.exec_driver_sql("DROP TRIGGER IF EXISTS immutable_delete")


def _up_002_typed_projections(engine):
    for name in (
        "instruments",
        "prices_daily",
        "ledger_events",
        "corporate_actions",
        "doc_chunks",
        "jobs",
        "app_meta",
    ):
        Base.metadata.tables[name].create(bind=engine, checkfirst=True)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            # Add generated FTS index on doc_chunks for zero-cost local RAG retrieval.
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_doc_chunks_fts ON doc_chunks "
                "USING gin (to_tsvector('english', coalesce(title, '') || ' ' || text))"
            )
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_records_kind_key_order ON records "
                "(kind, key, event_time DESC, revision DESC, ingested_time DESC)"
            )
    else:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_records_kind_key_order ON records "
                "(kind, key, event_time, revision, ingested_time)"
            )


def _down_002_typed_projections(engine):
    for name in (
        "app_meta",
        "jobs",
        "doc_chunks",
        "corporate_actions",
        "ledger_events",
        "prices_daily",
        "instruments",
    ):
        Base.metadata.tables[name].drop(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP INDEX IF EXISTS ix_records_kind_key_order")


MIGRATIONS = [
    (
        "001",
        "records_and_immutability_triggers",
        _up_001_records_and_triggers,
        _down_001_records_and_triggers,
    ),
    (
        "002",
        "typed_projections_and_fts_indexes",
        _up_002_typed_projections,
        _down_002_typed_projections,
    ),
]


def _ensure_table(engine):
    Base.metadata.tables["schema_migrations"].create(bind=engine, checkfirst=True)


def applied_versions(engine) -> list[str]:
    _ensure_table(engine)
    with engine.connect() as conn:
        rows = conn.execute(
            select(SchemaMigration.version).order_by(SchemaMigration.version)
        ).scalars()
        return list(rows)


def current_version(engine) -> str | None:
    versions = applied_versions(engine)
    return versions[-1] if versions else None


def status(engine) -> dict:
    applied = set(applied_versions(engine))
    items = [
        {"version": v, "name": n, "applied": v in applied} for v, n, _, _ in MIGRATIONS
    ]
    return {
        "current": max(applied) if applied else None,
        "latest": MIGRATIONS[-1][0],
        "pending": [i["version"] for i in items if not i["applied"]],
        "migrations": items,
    }


def upgrade(engine, target: str | None = None) -> list[str]:
    _ensure_table(engine)
    already = set(applied_versions(engine))
    executed = []
    for version, name, up_fn, _ in MIGRATIONS:
        if version in already:
            continue
        up_fn(engine)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (version, name, checksum, applied_at) "
                    "VALUES (:v, :n, :c, :a)"
                ),
                {
                    "v": version,
                    "n": name,
                    "c": _checksum(f"{version}:{name}"),
                    "a": _utc_iso(),
                },
            )
        executed.append(version)
        if target and version == target:
            break
    return executed


def downgrade(engine, steps: int = 1) -> list[str]:
    _ensure_table(engine)
    already = applied_versions(engine)
    to_revert = list(reversed(already))[: max(0, steps)]
    by_version = {v: (n, down_fn) for v, n, _, down_fn in MIGRATIONS}
    reverted = []
    for version in to_revert:
        if version not in by_version:
            continue
        _, down_fn = by_version[version]
        down_fn(engine)
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM schema_migrations WHERE version = :v"),
                {"v": version},
            )
        reverted.append(version)
    return reverted


def has_table(engine, name: str) -> bool:
    return inspect(engine).has_table(name)
