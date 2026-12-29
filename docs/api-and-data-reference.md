# API Catalog, Database Schema & Operations Runbook

> **Tip:** Interactive Swagger documentation with live request/response schemas is served at **http://127.0.0.1:8000/docs** whenever the API is running.

---

## 1. REST API Reference

### Primary v2 Advisor API (`/api/v2/*` — `apps/api/routers/advisor.py`)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v2/overview` | Single cohesive payload for all 5 workspaces (portfolio + exact `cost_basis`, active review recomputed for current horizon, watchdog alerts, tax summary, performance, schedule, AI budget, settings, credentials health). |
| `POST` | `/api/v2/sync` | Synchronous read-only Groww sync, reconciliation, and fill verification. |
| `POST` | `/api/v2/jobs/sync` | Launches Groww sync as a background job (`{id, kind, message}`). |
| `POST` | `/api/v2/review` | Synchronous full portfolio review (optional `model` / `thinking_level` overrides). |
| `POST` | `/api/v2/jobs/review` | Launches full portfolio review as a background job. |
| `POST` | `/api/v2/actions/{action_id}/respond` | Records `executed`, `will_execute`, `skipped` (with `reason_tag` & `note`), or `pending`. |
| `GET` | `/api/v2/stocks/{symbol}` | Complete stock dossier: profile, holding, 5-horizon outlook, living thesis, history, price bars, fundamentals, evidence, AI runs, and 5-step decision trail. |
| `POST` | `/api/v2/stocks/{symbol}/deep-dive` | Forces a fresh live refresh + 3-role Gemini committee debate (`force=True`). |
| `POST` | `/api/v2/compare` | Runs exact horizon-aware after-tax Hold vs Switch (or Deploy Cash) simulation. |
| `POST` | `/api/v2/watchlist` | Adds or removes a ticker in the custom watchlist (`NSE:`/`BSE:`). |
| `POST` | `/api/v2/universe/refresh` | Refreshes seeded universe prices, fundamentals, and news. |
| `POST` | `/api/v2/chat` | Tool-augmented Gemini advisor chat with exact simulation grounding & fallback telemetry. |
| `GET` | `/api/v2/chat/history` | Returns recent conversation turns (default 25, max 100). |
| `GET` | `/api/v2/audit-trail` | Glass-box payload: 10-agent architecture blueprint, 6-stage pipelines, inter-agent highlights, funnel counts, stock trails, and agent telemetry. |
| `GET` | `/api/v2/audit-trail/agents/{agent_id}/calls` | On-demand per-agent Gemini call trace with role-by-role output blocks. |
| `GET` | `/api/v2/models` | Lists available Gemini model catalog (grouped by tier) and thinking levels. |
| `GET` / `PUT` | `/api/v2/settings` | Reads or updates persistent advisor rules, schedule, horizon, models, budget, and optional secrets (saved to OS keyring / `0600 .env`). |
| `POST` | `/api/v2/jobs/market-scan` | Launches Market Finder scan (`mode: "full"` or `"ai_only"` re-verification). |
| `GET` | `/api/v2/market-finder` | Returns latest scan run + horizon-aware Swap Report. |

### Core Platform, Import, Jobs & Audit API (`/api/*`)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health`, `/api/readiness` | Health check and secret-free setup readiness report. |
| `GET` | `/api/jobs`, `/api/jobs/{job_id}`, `/api/jobs/{job_id}/stream` | Lists jobs, polls live in-memory job progress (600ms UI poll), or streams SSE. |
| `POST` | `/api/broker/token`, `GET /api/broker/token` | Checks or saves daily Groww token override. |
| `POST` | `/api/import/groww-csv` | Dry-run preview or commit of Groww Tradebook / Holdings CSV. |
| `POST` | `/api/transactions` | Records manual cash/trade/dividend/split ledger event. |
| `GET` | `/api/tax-summary`, `GET /api/tax-summary/export` | Annual FY tax summary JSON and downloadable CA CSV. |
| `GET` | `/api/lineage/{entity_type}/{entity_id}` | Forensic lineage trace across linked records. |
| `GET` | `/api/records/{record_id}` | Raw immutable record inspection. |
| `GET` | `/api/search?q=...` | Quick search across stored records and instruments. |
| `GET` | `/api/migrations` | Applied database schema migration status. |

---

## 2. Database Schema & Storage Layout

Maximum Delta uses an **append-only event log** (`records`) as the immutable source of truth, paired with **typed SQLAlchemy projections** (`maximum_delta/models.py`) for fast queries.

| Table | Purpose | Key Columns / Indexes |
| --- | --- | --- |
| `records` | Immutable forensic log (`instrument`, `price`, `fundamental`, `evidence`, `living_thesis`, `advisor_review`, `advisor_action_response`, `advisor_chat`, `market_finder_run`, `model_usage`, `broker_sync`, `broker_failure`) | `id`, `kind`, `key`, `event_time`, `published_time`, `effective_time`, `source`, `data` JSON, SHA-256 hash |
| `instruments` | Security master & metadata | `symbol` (PK), `isin` (unique), `exchange`, `sector`, `instrument_type`, `equity_tax_qualified` |
| `prices_daily` | Indexed OHLCV history | `(symbol, trade_date)` PK, `ix_prices_daily_date_symbol`, `Decimal` OHLCV |
| `ledger_events` | Cash, buy, sell, dividend, fee, tax, split events | `reference` (PK), `type`, `symbol`, `event_at`, `Numeric(24,8)` qty/amount |
| `corporate_actions` | Versioned splits, bonuses, mergers, delistings | `identity_key` (unique), `symbol`, `action_type`, `effective_date`, `ratio` |
| `doc_chunks` | Extracted filing/PDF text passages | `id` (PK), `document_id`, `symbol`, `section_hint`, `text`, `source` |
| `jobs` | Queued & terminal background job state | `id` (PK), `kind`, `status`, `progress`, `steps_json`, `result_json`, `error` |
| `app_meta` | Persistent JSON config (e.g. `advisor_v2_settings`) | `key` (PK), `value_json`, `updated_at` |
| `schema_migrations` | Applied migration versions & checksums | `version` (PK), `name`, `checksum`, `applied_at` |

### Local Filesystem Layout (`./data/`)
- `advisor.db` — SQLite database in WAL mode (`advisor.db-wal`, `advisor.db-shm` created at runtime).
- `cache/market/` — Cached free feeds (`yf_chart/`, `screener/`, `universe/`, `news_rss/`, `macro_rss/`) keeping scans fast and zero-cost.
- `documents/` — SHA-256 addressed copies of uploaded filings/documents.

---

## 3. Environment Variables & Secrets

Copy `.env.example` to `.env` (or simply use the **Settings** modal — no manual `.env` editing required for daily use):

| Variable | Required? | Purpose |
| --- | --- | --- |
| `GROWW_API_KEY` / `GROWW_API_SECRET` | Optional (Recommended) | Enables automatic daily token exchange for read-only Groww sync. |
| `GROWW_ACCESS_TOKEN` | Optional | 1-day manual token override if not using key/secret. |
| `GEMINI_API_KEY` | Optional | Enables Gemini AI Committee, CIO, Market Discovery AI, and Ask Advisor. Without it, app runs 100% deterministically at ₹0. |
| `ADVISOR_DISABLE_AI` | Testing | Set to `1` to force deterministic offline mode (used by tests & E2E). |
| `DATABASE_URL` | Optional | Defaults to local SQLite `sqlite:///./data/advisor.db`. Set to PostgreSQL DSN in Docker. |
| `ALLOWED_HOSTS` / `WEB_ORIGIN` | Optional | Restricts `TrustedHostMiddleware` and CSRF origin checks (loopback by default). |
| `SCHEDULER_ENABLED` | Optional | Enables APScheduler 5-minute interval tick (`true` by default). |
| `API_ORIGIN` | Frontend | Target API URL for Next.js `/api/*` rewrites (default `http://127.0.0.1:8000`). |

---

## 4. Operations, Testing & Backup Runbook

### Daily Commands (`Makefile`)
| Command | Action |
| --- | --- |
| `make setup` | Create `.venv`, install Python deps (`[dev,groww]`), run `npm install` in `apps/web`. |
| `./start.sh` / `make dev` | Start API + Web UI locally on loopback (`127.0.0.1:8000` & `:3000`). |
| `make migrate` | Apply pending database migrations manually. |
| `make doctor` | Run secret-free readiness diagnostics. |
| `make test` | Run backend `pytest`, frontend `typecheck`, and `vitest`. |
| `make docker-up` / `make docker-down` | Start or stop the optional Docker Compose PostgreSQL stack. |
| `./scripts/backup.sh` | Create a timestamped local database backup. |

### Full Quality Verification
```sh
# 1. Backend tests (114 passed, 1 skipped Postgres test when offline)
.venv/bin/pytest -q

# 2. Unused Python code check
.venv/bin/ruff check --select F401,F841,F811 maximum_delta apps tests scripts

# 3. Frontend strict typecheck, unit tests & production build
cd apps/web && npx tsc --noEmit --noUnusedLocals --noUnusedParameters && npm test && npm run build

# 4. Playwright E2E (isolated API on :8101, Web on :3101, temp SQLite DB)
cd apps/web && PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run test:e2e
```

---

## 5. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| **"Backend Server Offline"** in UI | API on `127.0.0.1:8000` isn't running. | Run `./start.sh` in terminal and click **Retry Connection**. |
| **Groww Sync fails (502)** | Daily token expired or API key/secret missing. | Re-enter `GROWW_API_KEY` + `GROWW_API_SECRET` (or fresh 1-day token) in **Settings → Groww & Gemini AI**. |
| **Amber `Fallback used` badge on AI output** | Requested Pro / Gemini 4 model hit `429` quota, `404`, or `503`. | Expected safe degradation. Hover the badge for exact reason, or keep `gemini-3.1-flash-lite` as default. |
| **AI disabled / `Math · ₹0` badge everywhere** | `GEMINI_API_KEY` not set, monthly USD cap reached, or `ADVISOR_DISABLE_AI=1`. | Check **Settings → Groww & Gemini AI** key status and Monthly AI Spend bar. |
| **Playwright says Chromium executable missing** | Default Playwright browser cache not downloaded. | Pass `PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"` or run `npx playwright install chromium`. |
| **Stale `.next/types` TypeScript errors after file deletion** | Cached Next.js route validator types. | Run `cd apps/web && rm -rf .next .next-e2e && npm run build`. |
