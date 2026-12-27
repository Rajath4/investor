# Local setup

Fastest: copy `.env.example` to `.env` if needed, then run `make docker-up`. The complete stack (Next.js, FastAPI, PostgreSQL) runs in Docker with healthchecks and automatic migrations; open `http://localhost:3000`. Docker publishes to `127.0.0.1` by default and preserves database data in a named volume. Do not run `docker compose down -v` unless intentionally deleting your data.

For manual development, run the root README's five setup commands. The default PostgreSQL database is `maximum_delta` on localhost:5432.

The backend reads root `.env`. The frontend's default proxy uses port 8000; if changing it, export `API_ORIGIN` before launching the frontend or put it in `apps/web/.env.local`. API origin controls permit default localhost ports only. The Docker web build bakes `API_ORIGIN=http://api:8000` at build time.

`make dev` starts both processes; Ctrl-C stops the API and frontend. Start them separately for debugging:

```sh
.venv/bin/uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
cd apps/web && npm run dev
```

For an explicitly selected lightweight local database, set `DATABASE_URL=sqlite:////absolute/path/delta.db`. PostgreSQL is the default and required for concurrent production use. SQLite is primarily a deterministic test option.

`REVIEW_FREQUENCY` supports daily, weekly, fortnightly, monthly (30-day interval), custom, auto. `REVIEW_HOURS` configures custom intervals. Scheduling requires a running API and awake computer; no cloud wakeup is installed. `SCHEDULER_ENABLED=false` disables it. Auto tightens review frequency to daily after new events.

Do not paste credentials into chat or browser forms. Store `GROWW_ACCESS_TOKEN` and model keys in the local ignored `.env`. Restart after changing configuration.


## First-use readiness

Run `make doctor`, or open **Data & settings → Setup readiness**. This checks actual capital, security metadata, fresh liquid prices, evidence, broker reconciliation, provider keys/tier coverage and scheduling without exposing credentials or making paid model calls.

1. Record actual capital and dated executions; do not treat the configured initial amount as a confirmed balance.
2. Add securities using their canonical exchange/symbol and ISIN, with a real metadata source and publication time.
3. Configure the Groww token locally and use **Sync Groww**. Resolve differences with actual transaction history; a configured token alone is not a verified connection.
4. Refresh market history. Import sourced financial/evidence rows, company documents and any required TRI data; optionally configure structured feeds.
5. Configure `AI_PROVIDERS` and each referenced key in the ignored `.env`. All three research tiers need an eligible provider. Prices and model IDs are supplied by you; examples do not assume current vendor prices.
6. Restart the API after environment changes. Research a candidate, inspect source-linked bull/bear results, run a review, and approve/reject manually.
7. On a security detail page, add explicit numeric thesis conditions. Breaches create targeted research events; missing/stale facts remain unknown.
8. Keep the API running and the computer awake for monitoring. Use isolated browser tests to validate software without touching a live portfolio.

A local authentication check on 19 September 2026 returned `GrowwAPIAuthenticationException` for the configured account token. Refresh it locally before using live synchronization. No replacement token is stored in documentation.
