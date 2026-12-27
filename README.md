# Maximum Delta

A local-first Indian equity portfolio research and decision-support application, built from `MAXIMUM_DELTA_BUILD_SPEC.md`. Next.js + FastAPI + local PostgreSQL.

**This repository is a runnable initial implementation, not a completed or validated investment strategy.** It records actual capital, imports sourced data, discovers candidates, runs evidence-linked research, compares cash and securities, proposes manual trades, and keeps an immutable decision journal. No return is promised. No order is placed by this application.

**Target direction:** aggressive growth with a **10–30% drawdown budget**, calculated concentration, and no required safe core. The policy-driven allocator and drawdown governor are implemented as a tested baseline; investment validation remains outstanding. See [FUTURE.md](FUTURE.md), [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) and [allocation](docs/allocation.md).

## Start locally

### Docker (recommended)

Requires Docker Desktop or Docker Engine with Compose v2. Python and Node are not needed on the host.

```sh
cp .env.example .env   # optional; edit providers, taxes and limits as needed
make docker-up
```

Open **http://localhost:3000**. API reference: **http://localhost:8000/docs**. The complete stack — Next.js, FastAPI and PostgreSQL — runs in Docker. `make docker-logs` streams logs, `make docker-ps` shows health, `make docker-doctor` checks readiness, and `make docker-down` stops it. Database data persists in a named volume; uploaded documents persist in `./data`.

The stack binds to `127.0.0.1` by default. Set `BIND_ADDRESS=0.0.0.0` only for LAN or EC2 access, and put TLS and authentication in front before exposing it.

### Manual development

Requires Python 3.11+, Node 22.12+ (or a supported newer Node), npm and Docker for PostgreSQL.

```sh
cp .env.example .env
make setup
docker compose up -d database
make migrate
make dev
```

Keep one API process: the scheduler runs in that process. Close `make dev` to stop the app; the database remains running. `docker compose stop database` stops PostgreSQL without deleting data.

### Hosting later

The same images run on AWS or any Docker host. For a single user, EC2 + Docker Compose + RDS is the shortest path; for a managed setup, ECS Fargate + RDS + ALB. Set `DATABASE_URL`, `WEB_ORIGIN` and `ALLOWED_HOSTS`. The current build keeps the scheduler in-process; the target design adds a separate worker/scheduler. Never expose PostgreSQL publicly. See [system design](SYSTEM_DESIGN.md#12-platform-engineering-and-deployment).

## First use

1. In **Portfolio**, record your actual opening contribution. ₹3,00,000 is the configurable suggested amount; it is never silently treated as deposited money.
2. In **Data & settings**, import the security master, actual price histories, fundamentals, documents and evidence. [Data format](docs/data-sources.md).
3. Record actual historical trades, dividends, contributions, withdrawals, fees and splits with their true dates. Buys and sells use quantity × execution price; do not enter purchase notional as a contribution.
4. Set `GROWW_ACCESS_TOKEN` in `.env`, restart the API, then use **Sync portfolio**. Differences are reported; holdings and contributions are never invented to make balances match. Record missing transactions and sync again.
5. Use **Refresh market data** for incremental Groww daily history. The scheduler also refreshes configured Groww data every 12 hours while the API runs.
6. Optionally configure `AI_PROVIDERS` and the named provider key. Include current model prices; [routing details](docs/model-routing.md). Select a security and run **Research candidate**.
7. **Run review**. Inspect proposed trades, sources, costs, taxes and uncertainty. Approve or reject in **Portfolio**. Approval records your response; you execute any trades manually in Groww, record the executions, and reconcile again.
8. Review decisions, backtests and stored-source answers in the dashboard. The default portfolio review interval is weekly; imported material events trigger targeted research.

Without data or credentials, the UI works with an honest empty state. Allocation is blocked when essential information is missing. No mock financial data is inserted into the real database. Synthetic fixtures exist only inside automated tests and their temporary databases.

## What is implemented

- Append-only, source-versioned PostgreSQL records with database mutation guards.
- Dynamic cash and FIFO lot accounting, contributions/withdrawals, realized and unrealized P&L, dividends, fees and splits.
- Point-in-time imports, cached Groww daily history, read-only broker reconciliation.
- Price/fundamental features and twelve distinct discovery rules; missing inputs never become invented signals.
- Structured evidence, document text chunking, 13 research roles including independent bull/bear prompts, provider fallback and durable cost reservations.
- Historical scenario distributions, policy-driven aggressive allocation, sleeves, drawdown governor, concentration/volatility/turnover limits, integer shares, liquidity limits, estimated FIFO taxes, switching costs and incumbent advantage.
- Immutable decisions, human responses, scheduled reviews, event research, outcome capture, baseline shadow comparisons and descriptive attribution.
- Next-open walk-forward baseline backtests, publication-time filtering and future-revision tests.
- TWRR where flow-boundary prices exist, XIRR, flow-adjusted drawdown and annualized growth when meaningful.
- Eight working dashboard sections, data import, security research, chat retrieval and system health.

## Important implementation boundaries

The full specification is considerably broader than this initial build. [Implementation status](docs/implementation-status.md) maps all requirements and explicitly lists the remaining work. In particular: forecasts are uncalibrated historical baselines; the aggressive policy and risk governor are implemented but have not been validated as a profitable strategy; the allocator uses aligned empirical covariance when coverage is sufficient and a labeled proxy otherwise; baseline backtests reserve conservative FIFO equity-sale tax but do not model a complete taxpayer return; research chat is retrieval-based; complete statistical strategy validation, semantic document indexing, licensed feeds and real-world research quality remain dependent on configured sources and credentials. Do not interpret a populated UI as evidence of investment alpha.

Tax and cost settings are estimates, not a tax return or broker fee schedule. The default tax model conservatively assumes no remaining LTCG allowance. ETFs with different tax treatment must not use equity defaults without an appropriate model. See [allocation](docs/allocation.md).

## Commands

```sh
make test
cd apps/web && npm run build
cd apps/web && npx playwright install chromium && npm run test:e2e
# Run from repository root:
.venv/bin/python -m maximum_delta.cli import --file /absolute/path/to/records.json
.venv/bin/python -m maximum_delta.cli research --symbol NSE:SYMBOL
.venv/bin/python -m maximum_delta.cli backtest --start 2021-01-01T00:00:00+00:00 --end 2025-12-31T23:59:59+00:00
make review
```

`make research` and `make backtest` accept `ARGS`, e.g. `make research ARGS='--symbol NSE:SYMBOL'`. Tests use isolated SQLite databases; optional PostgreSQL checks can run against the local container. `requirements.lock` and the frontend package lock capture installed versions.

## Documentation

[Future guide (aggressive target)](FUTURE.md) · [System design (target)](SYSTEM_DESIGN.md) · [Current architecture](docs/architecture.md) · [Local setup](docs/local-setup.md) · [Data sources](docs/data-sources.md) · [Database](docs/database.md) · [Portfolio](docs/portfolio-model.md) · [Features](docs/features.md) · [Hunters](docs/hunters.md) · [Research agents](docs/agents.md) · [Model routing](docs/model-routing.md) · [Backtesting](docs/backtesting.md) · [Allocation](docs/allocation.md) · [Decision journal](docs/decision-journal.md) · [Testing](docs/testing.md) · [Troubleshooting](docs/troubleshooting.md).


### Readiness and new workflows

Run `make doctor` or open **Data & settings → Setup readiness**. Add security metadata, upload company documents, inspect missing inputs, and configure your real model/data providers. The app now supports native Anthropic/Gemini and compatible model APIs, optional per-tier routing, scheduled structured feeds, numeric thesis conditions, per-hunter/allocator backtests, seven shadow comparisons and confidence-bucket reports. See [local setup](docs/local-setup.md), [data sources](docs/data-sources.md) and [implementation status](docs/implementation-status.md).

External credentials, account reconciliation and sufficient sourced history are required for live use. Software tests use isolated synthetic fixtures and mocked model responses; they do not establish profitable recommendations.
