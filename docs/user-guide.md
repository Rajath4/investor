# User & Operations Guide

> **Quick summary:** Set up once in 5 minutes, then run a calm 3-step loop whenever you check your portfolio: **Sync Groww → Review → Decide & Execute Manually**.

---

## 1. Five-Minute Setup

1. Start the app with `./start.sh` and open **http://127.0.0.1:3000**.
2. Click the **Settings (⚙)** icon in the top-right corner.
3. Open **Groww & Gemini AI**:
   - **Groww (Read-Only):** Paste `GROWW_API_KEY` and `GROWW_API_SECRET` once for automatic daily token exchange — *or* paste today's one-day `GROWW_ACCESS_TOKEN` override.
   - **Gemini AI:** Paste your `GEMINI_API_KEY`. Keep **`gemini-3.1-flash-lite`** as the default for low cost; you can override to a Pro / Gemini 4 model with Deep Thinking on individual queries anytime.
   - **Monthly AI Cap:** Set a hard USD ceiling (default `$5.00`/mo).
4. Open **Auto-Schedule & Resume**:
   - Choose `Manual Only`, `Daily`, `Weekly`, `Bi-Weekly`, or `Monthly`.
   - No 24×7 server is required: if a review is overdue when you open the app, it highlights a due banner (or runs automatically if you enable *Automatically run Sync & Review on app open*).
5. Open **Investment Rules & Hurdles**:
   - Pick your **Active Calculation Window** (`3M`, `6M`, `1Y`, or `3Y`). This immediately controls exit tax rules (STCG for 3M/6M, LTCG for 1Y/3Y), switch math, Holdings outlook, and Market Finder defaults.
   - Adjust **Focused Stock Target** (default `8`), **Switch Hurdle** (default `+4.5%/yr` after tax), **Min Return to Deploy Cash** (default `14%/yr`), **Max Buy Position Size** (default `25%`), and **LTCG Wait Guard** (default `60 days`).
6. Click **Save Settings**. Secrets are stored in your OS keyring (or a `0600` local `.env` file), never in SQLite or logs.

---

## 2. Recommended Weekly Workflow

```mermaid
flowchart LR
    A["1. Open App<br/>(./start.sh)"] --> B["2. Sync Groww<br/>(holdings + cash + fills)"]
    B --> C["3. Review<br/>(quant + AI + tax math)"]
    C --> D["4. Read Verdict<br/>& Place Chosen Trades in Groww"]
    D --> E["5. Mark Done / Skip<br/>& Re-Sync Groww"]
```

- **Mark Done on Groww:** Clicking this tracks the action so the next **Sync Groww** verifies your actual fill and updates FIFO lots.
- **Skip:** Pick a reason and optional note. Future reviews remember your preference so the advisor stops nagging about positions you intentionally keep. Changed your mind? Click **Undo Skip**.

---

## 3. Workspace-by-Workspace Walkthrough

### Workspace 1 — Portfolio (Action Desk)
- **KPI Strip:**
  - *Portfolio Value:* Total capital (stocks + cash), true FIFO **Cost Basis**, and last sync timestamp.
  - *Total Return (P&L):* Absolute rupee gain/loss, percentage return vs net contributions (falling back to cost basis), and flow-adjusted **XIRR**.
  - *Groww Cash:* Liquid cash available, active holding count vs focus target, and estimated tax/churn saved.
- **Advisor Verdict Card:** Shows the active engine badge (`Math · ₹0` or `AI + Math`), window badge (`3M / 6M / 1Y / 3Y`), exact roles used, headline, CIO letter, and expandable **Action Cards**:
  - `SWITCH POSITION` — Two-step Groww ticket (*Step 1 · Sell*, *Step 2 · Buy*), expandable after-tax wealth race chart & itemized charge breakdown.
  - `BUY NEW POSITION` / `ADD TO WINNER` — Cash deployment sized by your rules.
  - `EXIT POSITION` / `PARTIAL TRIM` — Merit-based exit on broken thesis or forensic red flag.
  - `HOLD X DAYS FOR LTCG` — Warns you when waiting up to 60 days unlocks a lower LTCG tax rate and shows exact **Tax Saved by Waiting** + unlock date.
- **Watchdog Alerts:** Highlights critical thesis warnings and upcoming `<30-day` LTCG unlocks; click any stock alert to open its dossier.
- **Active Holdings Table:** Filter by `All / Action & Watch / Strong`, sort by **Value**, **P&L**, or **Outlook**, and click (or press `Enter`/`Space` on) any row to open its full dossier. Unlisted/untradable demat ISINs are safely collapsed below the table.

### Workspace 2 — Market Finder
- **Scan Whole Market:** Runs a fast two-stage scan over liquid Nifty 500 equities, strategic ETFs (`MON100`, `GOLDBEES`, `SILVERBEES`, `NIFTYBEES`, `MID150BEES`, `LIQUIDBEES`), and your custom watchlist.
- **AI Re-Verify:** Re-runs only the Gemini vetting layer on already-scanned finalists for the selected horizon — great for testing a stronger model or thinking level in seconds.
- **Quick Ticker Lookup:** Type any NSE/BSE ticker (e.g. `TRENT`, `BSE:INFY`) to fetch live data and open its dossier immediately.
- **Market Pulse & Note:** Breadth (% above 200-DMA), regime (`Bullish / Mixed / Weak`), leading sectors, macro policy tailwinds, and verified source headlines.
- **Swap Report:** Compares each holding (and idle cash) against the strongest replacement after FIFO taxes and Groww charges, plus expandable *Other options*.
- **Compare Any 2 Stocks:** Collapsible simulator to pit any holding (or cash amount) against any stock/ETF over your chosen window.

### Workspace 3 — Decision Trail (Glass-Box Audit)
Four sub-tabs give complete transparency into every recommendation:
1. **Architecture & Process:** Live multi-agent highlights, interactive 6-stage pipelines (`Market Finder` and `Portfolio Review`), and filterable **10-Agent Roster** with inputs, outputs, and guardrails.
2. **Market Finder Funnel:** Exact counts from raw universe → liquidity filter → shortlist → fundamentals → forensic/sector caps → final picks, with weighted score percentile bars.
3. **Committee & Stock Trail:** Per-stock 5-stage reasoning chain from data gate to final verdict.
4. **Agent Performance & Runs:** Monthly AI budget utilization, per-agent calls/latency/tokens/cost/fallback rate, and clickable **Call Trace Inspector Drawer** showing what each role actually said.

### Workspace 4 — Ask Advisor
- Natural-language chat grounded in your **live portfolio, FIFO tax lots, and latest stock outlooks**.
- Mentioning tickers (e.g., *"Compare WEAKCO vs SUPERCO"* or *"Should I buy MON100?"*) automatically triggers deterministic after-tax simulations before Gemini writes the answer.
- Supports per-question **Model** and **Thinking Level** overrides, clickable follow-ups, **Past Reviews** history, and **Decision Outcomes** hindsight tracking.

### Workspace 5 — Tax & CSV
- **Capital Gains Summary (FY):** Estimated realized tax, taxable STCG/LTCG split, and **₹1.25L LTCG exemption meter**.
- **Download CA CSV:** One-click export for your chartered accountant.
- **LTCG Countdown & Tax Harvest Lots:** Shows lots nearing the 365-day mark and unrealized loss lots eligible for tax harvesting.
- **Groww Tradebook CSV Import:** Upload your historical Groww CSV, **Preview** exact trades/skips/new stocks/warnings, then **Import** so every lot has its true purchase date.
- **Manual Cash or Trade Entry:** Fallback form for off-Groww cash or trades (safely rejects zero amounts/quantities; optional watchlist sync won't block recording).

---

## 4. Stock Intelligence Dossier (Slide-Over Drawer)

Click any stock anywhere to inspect 4 tabs:
- **Outlook & Thesis:** Executive summary, **1M / 3M / 6M / 1Y / 3Y Worst / Likely / Best** range table with visual break-even bar & win probability, Bull vs Bear case, Catalysts, and Exit Triggers.
- **Decision Trail:** Connected 5-step sequence (`01 Context → 02 Quant → 03 AI Debate → 04 Risk Check → 05 Verdict`) plus collapsible historical AI call logs.
- **Technicals & Fundamentals:** 4-Pillar Advisory Scorecard, Stage 1–4 label, RSI(14) gauge, MACD, Up/Down Volume Ratio, SMA 20/50/200, Support/52W High/2×ATR stop, interactive Price History chart, Reverse-DCF implied growth, and 12 business hygiene metrics.
- **Tax Lots & Sources:** Exact FIFO buy dates/terms/days-to-LTCG (for owned holdings) and dated news/filing evidence with verified external links.

---

## 5. Plain-English Glossary

| Term | Plain-English Meaning |
| --- | --- |
| **XIRR** | Annualized return accounting for *when* you added or withdrew cash. |
| **FIFO Tax Lot** | "First-In, First-Out" — Indian tax law assumes your oldest shares sell first. |
| **STCG / LTCG** | Short-Term (<1Y, 20% + 4% cess) vs Long-Term (>1Y, 12.5% + 4% cess after ₹1.25L annual exemption) for Indian equity delivery. |
| **LTCG Cliff Guard** | Stops premature selling of a profitable lot that is ≤60 days from turning tax-advantaged LTCG (unless the thesis is broken). |
| **Reverse-DCF** | Works backward from today's P/E ratio to show what 5-year annual earnings growth the market is already pricing in. |
| **Forensic Hygiene (0–100)** | Deterministic check for cash-conversion gaps, high debt, promoter selling/pledging, negative margins, and falling-knife earnings drops. |
| **Stage 1–4 (Weinstein/Minervini)** | Trend classification: `Stage 1` Basing, `Stage 2` Healthy Uptrend, `Stage 3` Topping, `Stage 4` Downtrend. |
| **VCP Squeeze** | Tight Bollinger Band contraction indicating volatility compression before a potential breakout. |
| **2×ATR Trailing Stop** | Risk-management price guide set two Average True Ranges below the recent price. |
| **Materiality Cache** | Reuses an existing AI thesis at ₹0 if no new filing/news, material price move (≥8%), or expiry (14d) occurred. |
