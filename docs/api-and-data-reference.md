# API, Database & Running the App (Reference)

This page is for when you want to look up an endpoint, peek at what's stored in SQLite, tweak an environment variable, run tests, or fix something that broke.

> **Shortcut:** While the app is running, you can browse and test every API route visually at **http://127.0.0.1:8000/docs**.

---

## 1. API Routes

### Main Advisor Routes (`/api/v2/*` — `apps/api/routers/advisor.py`)

| Method | Route | What it does |
| --- | --- | --- |
| `GET` | `/api/v2/overview` | Sends everything the main screen needs in one call: portfolio (with exact `cost_basis`), active review adjusted to your current window, alerts, tax summary, performance, schedule, AI budget, settings, and key status. |
| `POST` | `/api/v2/sync` | Runs Groww sync right away and waits for the result. |
| `POST` | `/api/v2/jobs/sync` | Starts Groww sync in the background and returns a job ID. |
| `POST` | `/api/v2/review` | Runs a full portfolio review right away (supports `model` / `thinking_level` overrides). |
| `POST` | `/api/v2/jobs/review` | Starts a portfolio review in the background. |
| `POST` | `/api/v2/actions/{action_id}/respond` | Saves your response to an action card (`executed`, `will_execute`, `skipped` with reason/note, or `pending`). |
| `GET` | `/api/v2/stocks/{symbol}` | Loads everything for a stock drawer: profile, holding, outlook, thesis, price bars, financials, news, AI runs, and decision trail. |
| `POST` | `/api/v2/stocks/{symbol}/deep-dive` | Pulls fresh data and forces a brand-new 3-role Gemini debate for one stock. |
| `POST` | `/api/v2/compare` | Runs exact after-tax Hold vs Switch (or Deploy Cash) math for two options. |
| `POST` | `/api/v2/watchlist` | Adds or removes a stock from your watchlist (`NSE:` or `BSE:`). |
| `POST` | `/api/v2/universe/refresh` | Updates prices, financials, and news across the tracked list. |
| `POST` | `/api/v2/chat` | Answers a question via Gemini after running tax/switch math on any stock mentioned. |
| `GET` | `/api/v2/chat/history` | Fetches past chat turns (default 25, max 100). |
| `GET` | `/api/v2/audit-trail` | Returns the full Decision Trail: 10-agent list, both 6-step pipelines, highlights, funnel numbers, stock trails, and agent stats. |
| `GET` | `/api/v2/audit-trail/agents/{agent_id}/calls` | Fetches every past Gemini call for a specific role. |
| `GET` | `/api/v2/models` | Lists available Gemini models (grouped by tier) and thinking levels. |
| `GET` / `PUT` | `/api/v2/settings` | Reads or saves your rules, schedule, horizon, models, budget, and optional API keys. |
| `POST` | `/api/v2/jobs/market-scan` | Starts a Market Finder scan (`mode: "full"` or `"ai_only"`). |
| `GET` | `/api/v2/market-finder` | Returns the latest scan results and Swap Report. |

### Helper, Import & Audit Routes (`/api/*`)

| Method | Route | What it does |
| --- | --- | --- |
| `GET` | `/api/health`, `/api/readiness` | Quick health check and secret-free setup check. |
| `GET` | `/api/jobs`, `/api/jobs/{job_id}`, `/api/jobs/{job_id}/stream` | Lists jobs, polls live progress (the UI uses this every 600ms), or streams SSE updates. |
| `GET` / `POST` | `/api/broker/token` | Checks or updates today's manual Groww token override. |
| `POST` | `/api/import/groww-csv` | Previews (`dry_run: true`) or imports your Groww Tradebook / Holdings CSV. |
| `POST` | `/api/transactions` | Records a manual cash deposit, withdrawal, buy, sell, dividend, fee, tax, or split. |
| `GET` | `/api/tax-summary`, `/api/tax-summary/export` | Returns the annual FY tax breakdown or downloads a CA-ready CSV. |
| `GET` | `/api/lineage/{entity_type}/{entity_id}` | Traces which records led to a given item. |
| `GET` | `/api/records/{record_id}` | Views one raw historical record as saved. |
| `GET` | `/api/search?q=...` | Quick search across stored records and stocks. |
| `GET` | `/api/migrations` | Shows which database migrations have run. |

---

## 2. How Your Data Is Stored

Everything lives inside **`./data/advisor.db`** (SQLite in WAL mode, or PostgreSQL if you run Docker).

There's one main rule: **history is never quietly overwritten.** Every event goes into the append-only `records` table. A handful of helper tables keep indexes so the app stays snappy.

| Table | What's inside |
| --- | --- |
| `records` | The permanent log of everything (`instrument`, `price`, `fundamental`, `evidence`, `living_thesis`, `advisor_review`, `advisor_action_response`, `advisor_chat`, `market_finder_run`, `model_usage`, `broker_sync`, `broker_failure`). |
| `instruments` | Basic info for each stock/ETF (symbol, ISIN, exchange, sector, tax qualification). |
| `prices_daily` | Daily open/high/low/close/volume bars using exact `Decimal` numbers. |
| `ledger_events` | Every cash transfer, buy, sell, dividend, fee, tax, and stock split. |
| `corporate_actions` | Splits, bonuses, mergers, and delistings with version tracking. |
| `doc_chunks` | Text snippets pulled from uploaded PDFs or filings. |
| `jobs` | Queued and finished background tasks (live % ticks stay in memory). |
| `app_meta` | Saved app settings (such as `advisor_v2_settings` — never secrets). |
| `schema_migrations` | Tracks applied schema updates and checksums. |

**Other folders under `./data/`:**
- `cache/market/` — Cached free downloads (`yf_chart/`, `screener/`, `universe/`, `news_rss/`, `macro_rss/`) so repeat scans are fast.
- `documents/` — Local copies of uploaded filings saved by SHA-256 hash.

---

## 3. Environment Variables (Optional)

You can set almost everything from the **Settings** window in the app, so you rarely need to touch `.env`. Here's what the variables mean if you ever inspect `.env.example`:

| Variable | Needed? | What it does |
| --- | --- | --- |
| `GROWW_API_KEY` / `GROWW_API_SECRET` | Optional (recommended) | Lets the app fetch a fresh daily read-only Groww token automatically. |
| `GROWW_ACCESS_TOKEN` | Optional | Lets you paste a single-day Groww token instead. |
| `GEMINI_API_KEY` | Optional | Turns on Gemini AI analysis and chat. Leave empty to run purely on free local math. |
| `ADVISOR_DISABLE_AI` | Testing only | Set to `1` to force offline ₹0 mode (used by automated tests). |
| `DATABASE_URL` | Optional | Defaults to `sqlite:///./data/advisor.db`. Set to a Postgres URL when using Docker. |
| `ALLOWED_HOSTS` / `WEB_ORIGIN` | Optional | Controls which hostnames and origins are allowed to talk to the API (localhost by default). |
| `SCHEDULER_ENABLED` | Optional | Turns the 5-minute background schedule check on or off (default `true`). |
| `API_ORIGIN` | Frontend | Tells Next.js where the Python API runs (default `http://127.0.0.1:8000`). |

---

## 4. Handy Commands & Testing

| Command | What it does |
| --- | --- |
| `make setup` | Creates `.venv`, installs Python packages, and installs web dependencies. |
| `./start.sh` / `make dev` | Starts both the Python API (`:8000`) and Web UI (`:3000`) locally. |
| `make migrate` | Runs any pending database migrations. |
| `make doctor` | Runs a quick setup check (never prints secrets). |
| `make test` | Runs Python tests, TypeScript check, and frontend unit tests. |
| `make docker-up` / `make docker-down` | Starts or stops the optional Docker + PostgreSQL setup. |
| `./scripts/backup.sh` | Saves a timestamped backup of your local database. |

**Running every check manually:**
```sh
# 1. Backend tests (114 passing; Postgres test skips when offline)
.venv/bin/pytest -q

# 2. Check for unused Python imports or variables
.venv/bin/ruff check --select F401,F841,F811 maximum_delta apps tests scripts

# 3. Strict frontend typecheck, unit tests, and production build
cd apps/web && npx tsc --noEmit --noUnusedLocals --noUnusedParameters && npm test && npm run build

# 4. End-to-end Playwright browser test (uses its own temp DB and ports 8101/3101)
cd apps/web && PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run test:e2e
```

---

## 5. Common Fixes (Troubleshooting)

| Problem | Why it happens | Quick fix |
| --- | --- | --- |
| **UI says "Backend Server Offline"** | The Python API on `:8000` isn't running. | Start `./start.sh` in your terminal, then click **Retry Connection**. |
| **Groww Sync fails with 502** | Daily token expired or API key/secret is wrong. | Open **Settings → Groww & Gemini AI** and re-save your API Key & Secret (or paste a fresh 1-day token). |
| **Yellow `Fallback used` badge on AI reply** | A Pro or Gemini 4 model hit a rate/quota limit (`429`), `404`, or `503`. | Nothing broke — the app safely switched to a backup model. Hover the badge to see why, or stick with `gemini-3.1-flash-lite`. |
| **Everything shows `Math · ₹0`** | No Gemini key saved, monthly cap reached, or `ADVISOR_DISABLE_AI=1`. | Check **Settings → Groww & Gemini AI** to confirm your key is saved and you're under your monthly cap. |
| **Playwright says Chromium is missing** | Playwright's bundled browser isn't downloaded on this Mac. | Pass `PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"` or run `npx playwright install chromium`. |
| **TypeScript complains about deleted pages inside `.next/types`** | Old cached route files after removing pages. | Run `cd apps/web && rm -rf .next .next-e2e && npm run build`. |
