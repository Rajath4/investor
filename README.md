# Maximum Delta v2 — Personal Local-First AI Investment Advisor

A high-conviction, local-first Indian equity & ETF personal investment advisor built for maximum long-term net after-tax compounding, low churn, and frictionless Groww integration.

## Core Loop

1. **Sync Groww (`Sync Groww` button):** Connects read-only to Groww (auto-exchanging `GROWW_API_KEY` + `GROWW_API_SECRET` for daily tokens), auto-bootstraps your holdings and cash on first use with zero manual forms, and detects/verifies new manual trades on re-sync.
2. **Review (`Run Review` button):** Refreshes zero-cost market history, Indian company fundamentals, and headlines; runs a deterministic **5-Lens + Reverse-DCF + Forensic Ruin-Risk** scan across stocks and ETFs; invokes the **Gemini Low-Cost Family Investment Committee + Chief Investment Officer** (with ₹0 materiality caching on unchanged holdings); and runs exact **3-Year After-Tax Compounding Switch Math + 60-Day LTCG Cliff Protection**.
3. **Act Manually & Re-Sync:** Review clear progressive-disclosure recommendations (**HOLD / BUY / SWITCH / TRIM / SELL / WAIT FOR LTCG**), execute any chosen trades manually in Groww, mark them done (or skip with a note saved to Living Memory), and click **Sync Groww** to auto-verify fills and update FIFO tax lots.
4. **On-Demand or Periodic Auto-Schedule:** Configure `Manual`, `Daily`, `Weekly`, `Bi-Weekly`, or `Monthly` cadence directly in **Settings** — built to start and resume seamlessly on demand without needing a 24×7 server or Docker Desktop.

---

## Quick Start (On-Demand Local — Zero Docker Required)

```sh
# First-time setup (if .venv / node_modules are not installed yet):
make setup

# Start anytime on demand (uses local SQLite WAL at ./data/advisor.db):
./start.sh
# (or: make dev)
```

Open **http://127.0.0.1:3000** (API docs: **http://127.0.0.1:8000/docs**).

Click the **Settings (⚙)** icon in the top-right bar to:
- Save your **Groww API Key & Secret** (or daily access token)
- Save your **Gemini API Key** and select low-cost Gemini Flash / Pro tiering + monthly spend cap
- Pick your **Auto-Review Schedule** (`Weekly`, `Bi-Weekly`, `Monthly`, `Daily`, or `Manual`) and **Long-Term Switch Hurdle**

---

## Workspaces

1. **Action Desk:** Portfolio value, XIRR, tax/churn saved, live-streaming AI thinking tracker, CIO Action Plan with expandable Groww order tickets & 3-year after-tax wealth race charts, and Holdings Health table.
2. **Market Radar:** Unrestricted NSE/BSE Equities & Strategic ETFs (`MON100`, `GOLDBEES`, `SILVERBEES`, `NIFTYBEES`, `MID150BEES`, `LIQUIDBEES`, plus add any custom ticker) and an interactive **Head-to-Head 3-Year After-Tax Switch Simulator**.
3. **Advisor & History:** Grounded conversational Gemini Advisor equipped with exact FIFO tax & switch calculators, plus your Review Journal and Hindsight Outcome tracker.
4. **Wealth & Tax:** Flow-adjusted performance vs Nifty 500 TRI, FY STCG/LTCG summary, ₹1.25L LTCG exemption meter, 60-day LTCG unlock countdown, 1-click CA CSV export, and optional Groww Tradebook CSV drag-and-drop.

Click any holding or radar candidate anywhere in the app to slide open its **Stock Intelligence Dossier** (AI Committee Bull vs. Devil's Advocate debate, Q-o-Q Delta, Reverse-DCF implied growth, Forensic hygiene checklist, FIFO tax lots, and verbatim sources).

---

## Testing & Verification

```sh
make test
cd apps/web && npm run build
cd apps/web && npm run test:e2e
```

> **Disclaimer:** Personal local decision-support software. No orders are ever placed by this application. Tax and charge figures are estimates for decision support, not tax-filing or SEBI investment advice.
