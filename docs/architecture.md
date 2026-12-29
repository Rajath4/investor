# How the App Is Built (Architecture & Safety)

If you want the big picture in one sentence: **Maximum Delta is a single-user app that runs entirely on your own computer.** A Next.js web app talks to a FastAPI Python backend, which stores everything in a local SQLite database file.

We deliberately kept it simple. There's no cloud backend, no Redis, no message broker, and no vector database to babysit. Whenever something needs heavy math, Python does it for free. Whenever something needs judgment, it calls Gemini through a tightly budgeted gateway.

---

## Core Design Choices (and Why)

- **Math first, AI second.** Prices, indicators, Reverse-DCF, health checks, FIFO taxes, and Groww charges are all calculated by normal code using NumPy and `Decimal`. Gemini reads those verified numbers and adds reasoning — it never invents stock prices or tax bills.
- **When in doubt, stop safely.** If Groww or Yahoo doesn't respond, the app leaves your known portfolio untouched instead of overwriting it with bad data. There is also no code anywhere in this repo that can place an order.
- **Keep a permanent history.** Every import, trade, review, thesis, AI call, and skip note gets appended to a single `records` table with timestamps and SHA-256 hashes. Separate indexed tables make the UI fast without losing that trail.
- **Be honest about AI fallbacks.** If you don't have a Gemini key, hit your monthly cap, or a model returns `429` quota exceeded, the app falls back cleanly, logs exactly what happened, and labels the screen `Math · ₹0` or `Fallback used`.

---

## The Big Picture Diagram

```mermaid
flowchart TB
    User["Your Browser<br/>http://127.0.0.1:3000"]

    subgraph Web["Web App — Next.js 16 + React 19 (apps/web)"]
        UI["5 Screens + Stock Drawer<br/>+ Settings Modal"]
        Proxy["Proxy Rewrite<br/>/api/:path* → 127.0.0.1:8000"]
    end

    subgraph API["Python API — FastAPI (apps/api)"]
        MW["Safety Checks<br/>Host check + strict Origin check"]
        R2["Main App Routes (/api/v2/*)<br/>routers/advisor.py"]
        R1["Core & Import Routes (/api/*)<br/>main.py · extended.py · audit.py"]
        Jobs["Background Workers<br/>(live progress in memory)"]
    end

    subgraph Core["Engines & Logic (maximum_delta/)"]
        Orch["Coordinators<br/>review_engine.py · market_finder.py"]
        Det["Local Math Engines (₹0)<br/>quant_brain · technicals · outlook<br/>switch_engine · lots · fees · tax"]
        AI["Gemini Gateway<br/>committee.py · finder_memo.py · chat_agent.py<br/>cache + budget cap + cost log"]
        Sync["Groww Reader<br/>groww_sync.py · broker.py"]
        Feed["Free Data Fetcher<br/>market_data.py"]
    end

    subgraph Storage["Local Files (./data/)"]
        DB[("SQLite WAL (advisor.db)<br/>or PostgreSQL 16<br/>history + fast lookup tables")]
        Cache[("Local Disk Cache<br/>./data/cache/market/")]
        Keys["OS Keychain / 0600 .env<br/>(keys never stored in DB)"]
    end

    subgraph External["External Read-Only Services"]
        Groww["Groww API"]
        Gemini["Google Gemini REST API"]
        Pub["Yahoo Finance · Screener.in<br/>NSE CSV · Google News RSS"]
    end

    User --> UI --> Proxy --> MW
    MW --> R2 & R1
    R2 --> Jobs
    R2 & Jobs --> Orch
    Orch --> Det & AI & Sync & Feed
    Sync <--> Groww
    AI <--> Gemini
    Feed <--> Pub
    Feed --> Cache
    Det & AI & Sync & Jobs --> DB
    AI & Sync -.-> Keys
```

---

## Where Everything Lives (Code Map)

### Frontend (`apps/web/`)
| File | What it does |
| --- | --- |
| `app/page.tsx` | The main app shell with the 5 tabs (`Portfolio`, `Market Finder`, `Decision Trail`, `Ask Advisor`, `Tax & CSV`), top KPIs, alert strip, sortable holdings table, and footer. |
| `app/layout.tsx`, `app/globals.css` | Page metadata, Tailwind CSS v4 styles, keyboard focus rings, and clean scrollbars. |
| `components/v2/ActionCard.tsx` | Recommendation cards (`SWITCH`, `BUY`, `SELL`, `TRIM`, `WAIT_FOR_LTCG`) with the 2-step Groww order box, wealth chart, and skip/undo buttons. |
| `components/v2/MarketFinderView.tsx` | Market scanner UI, live progress bar, Swap Report, horizon switcher, market breadth strip, and custom 2-stock compare tool. |
| `components/v2/DecisionTrailView.tsx` | Shows the pipelines, all 10 roles, funnel counts, per-stock reasoning steps, and the clickable AI call inspector drawer. |
| `components/v2/AdvisorHistoryView.tsx` | Chat interface with per-question model/thinking dropdowns, past reviews list, and decision outcomes. |
| `components/v2/WealthTaxView.tsx` | Tax summary, exemption bar, LTCG countdown, tax-harvest lots, CA CSV download, Groww CSV preview/import, and manual transaction form. |
| `components/v2/StockDossierDrawer.tsx` | Slide-over 4-tab stock detail panel with price chart, outlook, decision trail, technicals, lots, and news. |
| `components/v2/StockFinalisationSequence.tsx` | Visual 5-step story for how a stock got its verdict, plus collapsible past AI calls. |
| `components/v2/SettingsModal.tsx` | Connections, auto-schedule, rules/hurdles, horizon selector, and monthly AI spend bar. |
| `components/v2/OutlookTable.tsx`, `RoleOutputBlocks.tsx`, `EngineModeBadge.tsx`, `GeminiModelOptions.tsx` | Shared building blocks for outlook ranges, role debate cards, `Math · ₹0` / `AI + Math` badges, and model dropdowns. |
| `lib/v2-api.ts`, `lib/v2-types.ts` | API helper, background job poller, currency/date formatters, and TypeScript types. |

### Backend API (`apps/api/`)
| File | What it does |
| --- | --- |
| `main.py` | Starts the app, runs DB migrations, checks the schedule every 5 minutes, enforces host/origin security, and exposes core `/api/*` routes. |
| `routers/advisor.py` | All main v2 routes (`/api/v2/*`): overview, sync, review, market scan, actions, stock details, compare, watchlist, chat, audit trail, models, settings. |
| `routers/audit.py` | Record lineage, snapshot comparison, raw record lookup, and quick search. |
| `routers/extended.py` | Groww token helper, CSV/Bhavcopy/TRI imports, stress simulator, X-ray, CA tax CSV export, job status/stream, and daily brief. |

### Core Python Code (`maximum_delta/`)
| Module | What it does |
| --- | --- |
| `db.py`, `models.py`, `migrations.py` | Handles the append-only `records` table, fast lookup tables, SQLite WAL setup, locks, and schema migrations. |
| `portfolio.py`, `lots.py`, `tax.py`, `fees.py`, `performance.py` | Tracks cash, FIFO tax lots, STCG/LTCG tax with cess & exemption, Groww delivery fees/slippage, XIRR, and benchmarks. |
| `advisor/review_engine.py` | Runs the full review, builds the main overview payload, instantly recalculates recommendations when you change time horizons, and creates watchdog alerts. |
| `advisor/groww_sync.py`, `broker.py` | Reads holdings/cash/orders from Groww, hides untradable demat ISINs from trading math, auto-refreshes daily tokens, and verifies fills. |
| `advisor/quant_brain.py` | Computes Reverse-DCF, Forensic Hygiene (0–100), and the 4-Pillar Scorecard across tracked stocks. |
| `advisor/technicals.py` | Pure NumPy chart indicators: Stage 1–4, Wilder RSI(14), MACD(12,26,9), SMAs/EMAs, Up/Down Volume Ratio, VCP Squeeze, Support/Resistance, 2×ATR stop. |
| `advisor/outlook.py` | Builds the 1M–3Y Worst / Likely / Best return bands and win odds. |
| `advisor/switch_engine.py` | Compares holding vs switching after tax and fees, checks the 60-day LTCG wait rule, and builds action cards. |
| `advisor/market_finder.py`, `finder_memo.py` | Scans Nifty 500 + ETFs in two stages, enforces sector caps, builds Swap Reports, and runs the 4-role Gemini discovery summary. |
| `advisor/committee.py` | Talks to Gemini's REST API, manages the Materiality Cache, runs the 3-role Stock Committee and CIO synthesis, handles thinking configs and fallbacks, and logs every rupee spent. |
| `advisor/chat_agent.py` | Answers questions in chat, running exact tax/switch math first for any stock mentioned. |
| `advisor/audit_trail.py` | Powers the Decision Trail screen: agent roster, pipeline steps, live highlights, funnel counts, and per-call inspector. |
| `advisor/settings_store.py`, `scheduler.py`, `universe_seed.py`, `market_data.py` | Saves settings, reads secrets safely, checks due reviews & sends Mac notifications, seeds default Indian stocks/ETFs, and caches free market data. |
| `jobs.py` | Runs long tasks (sync, review, market scan) in the background on a 3-worker pool. |

---

## How Background Jobs Stay Fast (No Frozen UI)

SQLite only allows one writer at a time, so writing progress bars directly to the database during a 30-second market scan would lock up the app. Here's how we avoid that:

1. Clicking **Sync Groww**, **Review**, or **Scan Market** creates one `queued` job row, commits it right away, and returns the job ID immediately.
2. Before making slow network or AI calls, the backend commits and releases the database lock.
3. Live progress percentages and step messages stay in memory (`_LIVE` in `jobs.py`), not in SQLite.
4. The browser checks `GET /api/jobs/{job_id}` every 600ms (plain JSON polling avoids Next.js proxy buffering). If you switch tabs or refresh during a scan, it automatically re-attaches.
5. When a job finishes or fails, the backend writes the final state back to SQLite (retrying up to 4 times if the DB is briefly busy).
6. If any API request throws an exception mid-flight, the FastAPI session wrapper immediately calls `session.rollback()` before returning the error.

---

## Security & Privacy (How You're Protected)

| Risk | How we handle it |
| --- | --- |
| **Someone else on the network reaching the app** | Both backend (`127.0.0.1:8000`) and frontend (`127.0.0.1:3000`) listen on your own machine only. Never expose them directly to the internet without adding real login and HTTPS. |
| **Fake Host headers** | `TrustedHostMiddleware` only accepts hosts listed in `ALLOWED_HOSTS`. |
| **Another website trying to trigger actions (CSRF)** | For any write request (`POST`/`PUT`/`DELETE`), `local_origin` in `apps/api/main.py` checks the `Origin` header with strict `urlparse` validation: scheme must be `http`/`https`, hostname must be `localhost` or `127.0.0.1`, port must be a real number (`1..65535`), no `user@`, exact `netloc` match, and no extra path/query/fragment (so tricky domains like `http://localhost:80.evil.com` are rejected with `403`). |
| **Accidental trades** | The Groww adapter is strictly read-only. There are no buy/sell execution endpoints anywhere in the app. |
| **Leaked API keys** | Keys are looked up in order: runtime env → OS keychain → `0600` `.env` file. They are never saved into SQLite or printed in logs. |
| **Weird text in news/filings** | External headlines and snippets are passed as plain data inside JSON and Gemini's reply must match a strict Pydantic schema before the UI trusts it. |
| **Unsafe links** | The frontend checks every external link with `/^https?:\/\//` before turning it into a clickable `<a>` tag. |

---

## Two Ways to Run It

| Setup | Database | Best for | Command |
| --- | --- | --- | --- |
| **Local on demand (default)** | SQLite WAL (`./data/advisor.db`) | Everyday personal use on your laptop — fast, tiny, zero Docker needed. | `./start.sh` |
| **Docker Compose** | PostgreSQL 16 | Running on an always-on home box or testing against Postgres. | `make docker-up` |
