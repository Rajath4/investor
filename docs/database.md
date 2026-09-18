# Database and versioning

`make migrate` creates the v1 schema and append-only guards, idempotently. SQLAlchemy's metadata defines the single `records` table; every record has a UUID, domain kind, key, four UTC timestamps, source, revision, SHA-256 content digest and JSON body. Indexes cover kind, key and timestamps. `(kind, content_hash)` deduplicates identical source imports.

PostgreSQL and SQLite triggers reject UPDATE and DELETE, including raw SQL. SQLAlchemy also blocks ORM mutations. Approvals and corrections are new records. A database owner could deliberately remove guards; this is operational immutability, not cryptographically tamper-proof custody.

Published-time reads require event, effective and publication time at or before the cutoff. Strict observed-time reads additionally require ingestion time at or before it. Selection keeps the latest visible revision for each observation. Backfilled historical data is allowed only in published mode with an explicit provenance assumption.

A future schema change needs a numbered migration before deployment; v1 bootstrap is not a general migration framework. Back up the named PostgreSQL volume or use `pg_dump`. Never delete old reasoning to correct a recommendation.
