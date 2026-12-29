# System Architecture & Security Oversight

> **At a glance:** Maximum Delta v2 is a single-user, local-first modular monolith: a **Next.js 16 / React 19** UI proxies `/api/*` to a synchronous **FastAPI** server backed by **SQLite WAL** (or optional PostgreSQL via Docker Compose). Deterministic math runs first at ₹0; Gemini AI is invoked only through a budgeted, audited gateway.

---

## 1. Architectural Principles

1. **Deterministic-First, AI-Second:** Price history, technical indicators, Reverse-DCF, forensic hygiene, FIFO capital gains, and Groww charges are computed deterministically in Python/NumPy/Decimal. LLMs synthesize judgment on structured, verified facts — never invent prices or tax math.
2. **Fail-Closed Safety & Anti-Churn:** Missing broker/market data fails cleanly without overwriting known portfolio state. No orders are ever placed by the app. Switch recommendations must clear an exact after-tax compounding hurdle.
3. **Immutable Auditability (Append-Only Truth):** Every import, transaction, decision, thesis version, AI usage row, and user action response is appended to the `records` table with UTC timestamps and SHA-256 digests. Indexed SQLAlchemy tables serve as fast read projections.
4. **Local-First Privacy & Zero Cloud Lock-In:** Binds strictly to `127.0.0.1`. No external queues, Redis, vector databases, or cloud accounts are required beyond optional read-only Groww and Gemini API calls.
5. **Honest Degraded Mode:** If `GEMINI_API_KEY` is absent, offline, or budget-capped — or if a requested model returns `429`/`503`/`404` — the system falls back transparently, records `requested_model`, `fallback_used`, and `fallback_reason`, and displays honest `Math · ₹0` vs `AI + Math` badges.

---

## 2. High-Level System Diagram

```mermaid
flowchart TB
    User["Investor Browser<br/>http://127.0.0.1:3000"]

    subgraph Web["Frontend — Next.js 16 + React 19 (apps/web)"]
        UI["5 Workspaces + StockDossierDrawer<br/>+ SettingsModal"]
        Proxy["Next.js Rewrite Proxy<br/>/api/:path* → 127.0.0.1:8000"]
    end

    subgraph API["API Gateway — FastAPI (apps/api)"]
        MW["Security Middleware<br/>TrustedHost + Strict urlparse Origin/CSRF"]
        R2["/api/v2/* Router<br/>(routers/advisor.py)"]
        R1["/api/* Routers<br/>(main.py, extended.py, audit.py)"]
        Jobs["Background Job Queue<br/>(ThreadPoolExecutor + In-Memory Live Ticks)"]
    end

    subgraph Core["Domain & Advisor Engines (maximum_delta/)"]
        Orch["review_engine.py &<br/>market_finder.py"]
        Det["Deterministic Engines (₹0)<br/>quant_brain · technicals · outlook<br/>switch_engine · lots · fees · tax"]
        AI["Gemini AI Gateway<br/>committee.py · finder_memo.py · chat_agent.py<br/>Materiality Cache & Cost Ledger"]
        Sync["groww_sync.py & broker.py<br/>(Read-Only Groww Adapter)"]
        Feed["market_data.py<br/>(Yahoo Chart · Screener · Google News RSS)"]
    end

    subgraph Storage["Local Persistence (./data/)"]
        DB[("SQLite WAL (advisor.db)<br/>or PostgreSQL 16<br/>records + indexed projections")]
        Cache[("Disk Cache<br/>./data/cache/market/")]
        Keys["OS Keyring / 0600 .env<br/>(Secrets never in SQLite)"]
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

## 3. Codebase & Module Map

### Frontend (`apps/web/`)
| Path | Responsibility |
| --- | --- |
| `app/page.tsx` | Main v2 single-page workspace shell (`Portfolio`, `Market Finder`, `Decision Trail`, `Ask Advisor`, `Tax & CSV`), KPI strip, watchdog alerts, sortable holdings table, header controls, and footer. |
| `app/layout.tsx`, `app/globals.css` | Metadata, Tailwind CSS v4 entry, accessible `:focus-visible` outlines, and scrollbar styling. |
| `components/v2/ActionCard.tsx` | Expandable recommendation ticket (`SWITCH`, `BUY`, `SELL`, `TRIM`, `WAIT_FOR_LTCG`), two-step Groww box, Recharts after-tax wealth chart, skip/undo controls. |
| `components/v2/MarketFinderView.tsx` | Nifty 500 + ETF scanner, live progress polling, Swap Report, horizon tabs, Market Pulse, custom 2-stock After-Tax Simulator. |
| `components/v2/DecisionTrailView.tsx` | 4-tab glass-box audit: Architecture & Process, Market Finder Funnel, Committee & Stock Trail, Agent Performance & Call Trace Inspector Drawer. |
| `components/v2/AdvisorHistoryView.tsx` | Grounded Q&A chat with model/thinking overrides, markdown answer formatting, simulation cards, review history, and hindsight outcomes. |
| `components/v2/WealthTaxView.tsx` | FY STCG/LTCG summary, ₹1.25L exemption bar, LTCG countdown, tax-harvest lots, CA CSV download, Groww CSV import preview/commit, and manual transaction form. |
| `components/v2/StockDossierDrawer.tsx` | Slide-over 4-tab dossier (`Outlook & Thesis`, `Decision Trail`, `Technicals & Fundamentals`, `Tax Lots & Sources`) with price chart and per-stock AI refresh. |
| `components/v2/StockFinalisationSequence.tsx` | Connected 5-step visual sequence (`Context → Quant → AI Debate → Risk Check → Verdict`) and collapsible historical AI trace log. |
| `components/v2/SettingsModal.tsx` | Connections (Groww/Gemini), Auto-Schedule, Investment Rules & Horizons, live monthly AI spend meter. |
| `components/v2/OutlookTable.tsx`, `RoleOutputBlocks.tsx`, `EngineModeBadge.tsx`, `GeminiModelOptions.tsx` | Reusable visual range table, per-role debate blocks, deterministic/AI/hybrid badges, and Gemini model tier selectors. |
| `lib/v2-api.ts`, `lib/v2-types.ts` | Typed fetch wrapper, background job poller, INR/pct/time formatters, and TypeScript API contracts. |

### API Layer (`apps/api/`)
| Path | Responsibility |
| --- | --- |
| `main.py` | FastAPI lifespan (migrations + APScheduler interval tick every 5 min), `TrustedHostMiddleware`, strict `local_origin` CSRF middleware, error handlers, and core `/api/*` endpoints. |
| `routers/advisor.py` | Primary v2 API surface (`/api/v2/*`): overview, sync/review/market-scan jobs, actions, stock dossier/deep-dive, compare, watchlist, chat, audit trail, models, settings, market finder. |
| `routers/audit.py` | Forensic lineage, snapshot diffs, raw record lookup, and quick search. |
| `routers/extended.py` | Broker token status/override, Groww CSV & Bhavcopy/TRI import, stress simulator, X-ray, CA tax CSV export, job status/SSE stream, daily brief. |

### Domain & Advisor Core (`maximum_delta/`)
| Module | Responsibility |
| --- | --- |
| `db.py`, `models.py`, `migrations.py` | Append-only `records` log, temporal queries, SQLAlchemy indexed projections, schema migration tracking, WAL setup & write locks. |
| `portfolio.py`, `lots.py`, `tax.py`, `fees.py`, `performance.py` | Decimal cash ledger, FIFO tax lot engine, Indian STCG/LTCG/cess/exemption computation, itemized Groww delivery fee & slippage model, XIRR & benchmarks. |
| `advisor/review_engine.py` | Full review orchestrator, `build_overview_payload`, instant horizon recomputation on settings switch, watchdog alerts. |
| `advisor/groww_sync.py` & `broker.py` | Read-only Groww sync, untradable demat ISIN separation, auto token exchange (`api_key` + `api_secret`), order/fill reconciliation, action verification. |
| `advisor/quant_brain.py` | Reverse-DCF implied growth solver, Forensic Hygiene (0–100), 4-Pillar Advisory Scorecard, universe scanner. |
| `advisor/technicals.py` | Pure NumPy Stage 1–4 classifier, Wilder RSI(14), MACD(12,26,9), SMAs/EMAs, Up/Down Volume Ratio, Bollinger VCP Squeeze, Support/Resistance, 2×ATR trailing stop. |
| `advisor/outlook.py` | Log-normal probabilistic 1M/3M/6M/1Y/3Y Worst/Likely/Best return bands and probability of gain. |
| `advisor/switch_engine.py` | Horizon-aware after-tax terminal wealth race, breakeven/hurdle math, 60-day LTCG Cliff Guard, action ticket generator. |
| `advisor/market_finder.py` & `finder_memo.py` | Two-stage Nifty 500 + ETF scanner, sector caps, Swap Report builder, 4-role Gemini Discovery synthesis. |
| `advisor/committee.py` | Gemini REST client, Materiality Cache, 3-role Stock Committee, CIO Portfolio Synthesis, deep thinking config, fallback chain & cost ledger. |
| `advisor/chat_agent.py` | Ticker-aware tool-augmented Q&A advisor injecting exact FIFO & switch simulations. |
| `advisor/audit_trail.py` | Glass-box aggregator for 10-agent roster, 6-stage pipelines, inter-agent highlights, funnel counts, and per-call inspector payloads. |
| `advisor/settings_store.py`, `scheduler.py`, `universe_seed.py`, `market_data.py` | Persistent UI settings, secret resolution, on-demand due detection & macOS notifications, curated NSE/ETF seed list, cached free data fetchers. |
| `jobs.py` | Bounded 3-worker `ThreadPoolExecutor` with lock-free in-memory progress ticks and retried terminal SQLite persistence. |

---

## 4. Concurrency, Background Jobs & SQLite WAL

Long-running operations (`v2_sync`, `v2_review`, `v2_market_scan`) execute inside `maximum_delta/jobs.py` without blocking HTTP requests or contending for SQLite's single-writer lock:

1. **Enqueue:** Creates a `queued` row in `jobs`, commits immediately, and returns the `job.id`.
2. **Release Write Lock Before Network/AI:** Orchestrators (`review_engine.py`, `groww_sync.py`) explicitly `session.commit()` before invoking slow HTTP or Gemini calls.
3. **In-Memory Progress Ticks:** Intermediate `progress` (0–100%) and `steps` live strictly in an in-process dictionary guarded by `_LIVE_LOCK` — zero SQLite write contention during scans.
4. **JSON Polling:** The UI polls `GET /api/jobs/{job_id}` every `600ms` (avoiding dev-proxy SSE buffering) and automatically re-attaches to running market scans if you switch tabs or reload.
5. **Retried Terminal Write:** When a job finishes (`done` / `failed`), `_persist_terminal()` retries up to 4 times with backoff on `OperationalError`.
6. **Transactional Rollback Safety:** All FastAPI session dependencies wrap `yield session` in `try/except`, calling `session.rollback()` before re-raising on any error.

---

## 5. Security, Privacy & Threat Model

| Surface | Protection Implemented |
| --- | --- |
| **Network Exposure** | Both API (`127.0.0.1:8000`) and Web UI (`127.0.0.1:3000`) bind to loopback only. Never expose directly to the public internet without an auth/TLS proxy layer. |
| **Host Header Attacks** | `TrustedHostMiddleware` restricts `Host` headers to `ALLOWED_HOSTS`. |
| **Cross-Origin Writes (CSRF)** | `local_origin` middleware in `apps/api/main.py` validates non-`GET`/`HEAD`/`OPTIONS` `Origin` headers using strict `urlparse` parsing: scheme must be `http`/`https`, hostname must be `localhost` or `127.0.0.1`, port must be valid (`1..65535`), no userinfo (`user@`), exact `netloc` match, no path/query/fragment (defeating spoofs like `http://localhost:80.evil.com`), or exact match to `settings.web_origin`. |
| **Broker Blast Radius** | Groww adapter is strictly **read-only**. Order-placement endpoints do not exist anywhere in the codebase. |
| **Secret Management** | `GEMINI_API_KEY`, `GROWW_API_KEY`, `GROWW_API_SECRET`, and Telegram tokens resolve in order: runtime env → OS Keyring → `0600` local `.env`. Secrets are never written into SQLite JSON or API logs. |
| **Untrusted External Data** | Headlines, RSS items, and filing excerpts are passed strictly as data inside structured JSON payloads and validated with Pydantic schemas on LLM output. |
| **Safe External Links** | Frontend validates external news/source URLs with `/^https?:\/\//` before rendering `<a>` tags, preventing `javascript:` URI execution. |

---

## 6. Deployment Topologies

| Topology | Database | When to Use | Command |
| --- | --- | --- | --- |
| **On-Demand Local (Default)** | SQLite WAL (`./data/advisor.db`) | Daily personal use on macOS/Linux; zero Docker overhead; starts in seconds and resumes overdue reviews automatically. | `./start.sh` |
| **Docker Compose Stack** | PostgreSQL 16 | Always-on home server, multi-service isolation, or parity testing against Postgres. | `make docker-up` |
