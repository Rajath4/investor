# Maximum Delta v2 — Personal Local-First AI Investment Advisor

**An enterprise-grade, local-first Indian equity & ETF investment advisor built for maximum long-term net after-tax compounding, low churn, and transparent decision-making.**

Maximum Delta combines **deterministic institutional math** (FIFO tax lots, Reverse-DCF, forensic hygiene, Weinstein/Minervini technicals, and after-tax switch hurdles) with a **cost-controlled Gemini AI Investment Committee** — all running privately on your own machine with **zero automated order placement**.

---

## Why It Exists (At a Glance)

| Guarantee | What It Means for You |
| --- | --- |
| **Local-First & Private** | Runs on `127.0.0.1` with SQLite WAL (`./data/advisor.db`). Your portfolio, trades, and tax lots never leave your machine. |
| **Read-Only Groww Sync** | Connects strictly read-only to Groww (auto-exchanging `GROWW_API_KEY` + `GROWW_API_SECRET` when needed). No orders are ever placed. |
| **After-Tax Anti-Churn Math** | Never tells you to swap a holding unless the challenger beats it **after** exact FIFO STCG/LTCG tax, itemized Groww charges, DP fee (₹16.50), slippage, and your hurdle rate. |
| **Glass-Box AI Decisions** | Every score, AI role debate, model call, fallback, token count, latency, and rupee cost is recorded and inspectable in the **Decision Trail**. |
| **Low-Cost by Design** | Deterministic checks run first at **₹0**. Gemini Flash Lite is the default, backed by a **Materiality Cache** (₹0 re-runs on unchanged stocks) and a hard monthly USD cap. |

---

## How It Works

```mermaid
flowchart LR
    G["Groww Account<br/>(Read-Only)"] --> S["Sync & FIFO<br/>Tax Ledger"]
    M["Free Market Feeds<br/>(Yahoo, Screener, RSS)"] --> Q["Deterministic Quant<br/>& Forensic Engine (₹0)"]
    S --> Q
    Q --> C["Materiality Cache<br/>(₹0 on Unchanged)"]
    C --> AI["Gemini AI Committee<br/>& CIO Synthesis"]
    AI --> SW["After-Tax Switch Engine<br/>& LTCG Cliff Guard"]
    SW --> UI["5-Workspace Web UI<br/>(You Decide & Execute Manually)"]
```

1. **Sync Groww (`Sync Groww`):** Pulls live holdings, cash, and executed orders; updates FIFO lots and verifies any trades you marked done.
2. **Review (`Review`):** Refreshes prices, fundamentals, and news; runs deterministic 4-Pillar, Technical, Reverse-DCF, and Forensic checks; invokes Gemini only on materially changed stocks; computes horizon-aware after-tax switch math.
3. **Decide & Execute Manually:** Read clear `HOLD / BUY / SWITCH / TRIM / SELL / WAIT FOR LTCG` cards. Place chosen trades yourself in Groww, mark them done (or skip with a reason remembered by future reviews), then re-sync to verify fills.

---

## Quick Start (60 Seconds, Zero Docker Required)

```sh
# 1. First-time setup (creates .venv and installs frontend packages)
make setup

# 2. Launch API (127.0.0.1:8000) + Web UI (127.0.0.1:3000)
./start.sh
# (alternative: make dev)
```

- **Web App:** http://127.0.0.1:3000
- **Interactive API Docs (Swagger):** http://127.0.0.1:8000/docs
- **Docker Compose (optional PostgreSQL stack):** `make docker-up`

Click **Settings (⚙)** in the top-right bar to save your **Groww API Key & Secret** (or 1-day token), **Gemini API Key**, **Calculation Window** (`3M`, `6M`, `1Y`, `3Y`), and **Auto-Review Schedule** (`Manual`, `Daily`, `Weekly`, `Bi-Weekly`, `Monthly`).

---

## The 5 Workspaces

| Workspace | What You Do There |
| --- | --- |
| **1. Portfolio** | Live KPIs (Value, Cost Basis, Return/XIRR, Cash), Watchdog Alerts, unified Advisor Verdict with expandable Groww order tickets & after-tax wealth charts, and sortable Active Holdings table. |
| **2. Market Finder** | Two-stage Nifty 500 + ETFs (`MON100`, `GOLDBEES`, `SILVERBEES`, `NIFTYBEES`, `MID150BEES`, `LIQUIDBEES` + custom tickers) scanner with horizon-based **Swap Reports** and a head-to-head **After-Tax Simulator**. |
| **3. Decision Trail** | Glass-box audit of both 6-stage pipelines, the 10-agent roster, live inter-agent highlights, Market Finder funnel counts, per-stock reasoning trails, and agent latency/token/cost/fallback telemetry. |
| **4. Ask Advisor** | Grounded Gemini chat that automatically runs exact FIFO tax & switch simulations for any ticker mentioned, plus your Review History and Decision Outcome tracker. |
| **5. Tax & CSV** | FY STCG/LTCG summary, ₹1.25L LTCG exemption meter, LTCG countdown, unrealized loss harvest lots, 1-click CA CSV export, Groww Tradebook CSV import with preview, and manual entry fallback. |

Click **any stock row or action card** anywhere in the app to slide open its **Stock Intelligence Dossier** (`Outlook & Thesis`, `Decision Trail`, `Technicals & Fundamentals`, and `Tax Lots & Sources`).

---

## Documentation Hub

Organized using **progressive disclosure** — simple at the top, deep technical reference when you need it:

| Audience | Document | What It Covers |
| --- | --- | --- |
| **Everyday Investor** | [docs/user-guide.md](docs/user-guide.md) | 5-minute setup, walkthrough of all 5 workspaces, weekly loop, and plain-English glossary. |
| **Architect / Tech Lead** | [docs/architecture.md](docs/architecture.md) | System diagram, module map, SQLite WAL & background jobs, security/threat model, deployment topologies. |
| **AI Engineer / Governance** | [docs/ai-agents.md](docs/ai-agents.md) | 10-agent roster, 6-stage pipelines, Pydantic schemas, Materiality Cache, model catalog, deep thinking, and fallback chain. |
| **Quant / Tax Engineer** | [docs/tech-stack-and-engines.md](docs/tech-stack-and-engines.md) | Full tech stack matrix, 4-Pillar Scorecard, Technicals, Reverse-DCF, Forensic rules, Outlook math, FIFO tax & Groww fee model. |
| **Backend / DevOps / QA** | [docs/api-and-data-reference.md](docs/api-and-data-reference.md) | Complete `/api/v2/*` & `/api/*` catalog, DB schema & projections, env vars, testing, backup/restore, troubleshooting. |
| **Quick Redirect** | [docs/agents.md](docs/agents.md) | Concise summary pointing to the authoritative v2 AI agents guide. |

*Additional historical/reference specs:* [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md), [FUTURE.md](FUTURE.md), [MAXIMUM_DELTA_BUILD_SPEC.md](MAXIMUM_DELTA_BUILD_SPEC.md), [docs/audit-report.md](docs/audit-report.md), [docs/implementation-status.md](docs/implementation-status.md).

---

## Testing & Verification

```sh
# Backend unit, integration & regression tests (114 passing)
.venv/bin/pytest -q

# Static unused-code check
.venv/bin/ruff check --select F401,F841,F811 maximum_delta apps tests scripts

# Frontend strict TypeScript, unit tests & production build
cd apps/web && npx tsc --noEmit --noUnusedLocals --noUnusedParameters && npm test && npm run build

# End-to-end Playwright workflow (uses installed Chromium or system Chrome)
cd apps/web && PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run test:e2e
```

---

> **Disclaimer:** Maximum Delta is personal, local decision-support software. No orders are ever placed automatically. Tax, charge, return-outlook, and AI outputs are estimates for decision support only — not tax-filing, legal, or SEBI-registered investment advice.
