# Maximum Delta — Your Personal AI Investment Advisor

Maximum Delta is a personal app that runs on your own computer and helps you make calmer, smarter decisions with your Indian stocks and ETFs on Groww.

Most investing apps push you to trade more. This one does the opposite: it checks your taxes, brokerage fees, and the quality of each business first, and only suggests a switch when moving your money actually leaves you meaningfully richer after tax.

And it never places trades for you. You always stay in control.

![Maximum Delta Portfolio screen showing portfolio value, CIO verdict, after-tax switch math with 3-year wealth projection chart, LTCG wait guard, and holdings table](docs/screenshots/01-portfolio.png)
*Live app preview (populated with sample Indian NSE stock & ETF demo data): after-tax switch math, 3-year wealth projection, LTCG wait guard, alerts, and active holdings.*

---

## Five Things You Can Count On

- **Your data stays on your computer.** Your holdings, past trades, and tax numbers live in a local file (`./data/advisor.db`). Nothing is uploaded to our cloud — there is no cloud.
- **Read-only Groww connection.** The app can read your holdings, cash balance, and executed orders. It literally cannot buy or sell anything on your behalf.
- **Taxes and fees come first.** Before telling you to replace a stock, it works out your real STCG or LTCG tax (using FIFO lots), Groww charges, the ₹16.50 DP fee, and realistic slippage. If waiting a few weeks turns your tax from 20% to 12.5%, it tells you to wait.
- **It shows its work.** Whenever the app recommends something — or stays quiet — you can open the **Decision Trail** to see the exact scores, what each AI role argued, which model answered, how long it took, and what it cost in rupees.
- **Cheap to run.** Normal math runs locally for ₹0. The app skips calling Gemini if a stock hasn't changed much since the last check, and you can set a strict monthly spending cap (default `$5`/month).

---

## How It Works (The Short Version)

```mermaid
flowchart LR
    G["Your Groww Account<br/>(read-only)"] --> S["Sync Holdings<br/>& Tax Lots"]
    M["Free Market Data<br/>(prices, financials, news)"] --> Q["Local Math Checks<br/>(₹0)"]
    S --> Q
    Q --> C["Memory Check<br/>(skip unchanged stocks)"]
    C --> AI["Gemini AI Review<br/>& Chief Advisor"]
    AI --> SW["After-Tax Switch Check<br/>& LTCG Wait Guard"]
    SW --> UI["Clean Web App<br/>(you decide what to trade)"]
```

1. **Click `Sync Groww`.** It pulls your live stocks, cash, and recent orders, updates your tax lots, and confirms any trades you already placed.
2. **Click `Review`.** It refreshes prices, company results, and news, runs all the math checks, asks Gemini to review anything that changed, and tells you whether to hold or move money.
3. **Decide and trade yourself.** If you agree with a suggestion, place the order in Groww, click **Mark Done on Groww**, and hit **Sync Groww** later to verify it. If you disagree, click **Skip** with a quick note so future reviews respect your preference.

---

## Quick Start (Takes About a Minute)

You don't need Docker or any cloud setup to run this on your Mac or Linux laptop.

```sh
# Run once to install Python and web dependencies
make setup

# Start the app whenever you want to check your portfolio
./start.sh
# (or: make dev)
```

Once it starts:
- Open **http://127.0.0.1:3000** in your browser.
- API docs live at **http://127.0.0.1:8000/docs** if you ever want to poke around.
- Prefer Docker with PostgreSQL? Run `make docker-up`.

Click the **Settings (⚙)** icon in the top-right corner to add your **Groww API Key & Secret** (or today's 1-day token), your **Gemini API Key**, your preferred time window (`3M`, `6M`, `1Y`, `3Y`), and how often you want reviews.

---

## The 5 Screens in the App (Demo Tour)

> All screenshots below are captured directly from the running web app using a sample Indian stock & ETF demo portfolio.

### 1. Portfolio
Your home screen (pictured at the top). Shows portfolio value, cost basis, profit/loss, XIRR, available cash, alerts that need attention, clear action cards (`SWITCH`, `BUY`, `WAIT FOR LTCG`) with Groww order tickets and after-tax wealth charts, and your sortable holdings table.

### 2. Market Finder
Scans liquid Nifty 500 stocks and ETFs (`MON100`, `GOLDBEES`, `SILVERBEES`, `NIFTYBEES`, `MID150BEES`, `LIQUIDBEES`, plus any ticker you type in). Shows market breadth and policy tailwinds, ranks top ideas for `3M`, `6M`, `1Y`, and `3Y`, tests whether any beat what you already own after tax, and includes a 2-stock compare tool.

![Market Finder screen showing market breadth, macro drivers, after-tax swap report, and top AI-vetted ideas](docs/screenshots/02-market-finder.png)

### 3. Decision Trail
Opens the hood. Shows how both 6-step pipelines work, lists all 10 roles (4 local math engines + 6 AI roles), displays Market Finder funnel counts, and lets you inspect every individual AI call with exact tokens, latency, and cost in rupees.

![Decision Trail screen showing the 6-stage pipeline and all 10 local math and Gemini AI agent roles](docs/screenshots/03-decision-trail.png)

### 4. Ask Advisor
Chat with your advisor in plain English. Whenever you mention a stock name or ticker, it automatically runs exact tax and switch math before answering. Also holds your past reviews and tracks how earlier decisions turned out.

![Ask Advisor screen showing natural-language Q&A with pre-computed after-tax switch math, past reviews, and decision outcomes](docs/screenshots/04-ask-advisor.png)

### 5. Tax & CSV
Your financial-year STCG/LTCG tax summary, ₹1.25L LTCG exemption progress bar, countdown to LTCG for short-term lots, loss-harvesting candidates, 1-click CA CSV download, Groww Tradebook CSV uploader, and a manual entry form.

![Tax and CSV screen showing FY realized tax, 1.25L LTCG exemption bar, LTCG countdown, tax-loss harvesting, and Groww CSV import](docs/screenshots/05-tax-csv.png)

### Stock Detail Panel (Click Any Stock Anywhere)
Click **any stock anywhere in the app** to slide open its full detail panel with return ranges (`1M` to `3Y`), AI bull/bear debate, 4-pillar scorecard, technicals, price history chart, Reverse-DCF valuation, tax lots, and news links.

![Stock Dossier panel showing 1M to 3Y return outlook ranges, AI summary verdict, and bull vs bear debate](docs/screenshots/06-stock-dossier-outlook.png)

![Stock Dossier technicals tab showing 4-pillar scorecard, RSI/MACD/SMA technicals, 320-session price history chart, and Reverse-DCF](docs/screenshots/07-stock-dossier-technicals.png)

---

## Where to Read Next

Every doc starts simple and gets technical further down, so you can stop reading as soon as you have what you need.

| If you want to... | Read this |
| --- | --- |
| Learn how to set up and use the app day to day | [docs/user-guide.md](docs/user-guide.md) |
| Understand how the pieces fit together and how your data is protected | [docs/architecture.md](docs/architecture.md) |
| See how the AI roles work, what they check, and how costs stay low | [docs/ai-agents.md](docs/ai-agents.md) |
| Read the tech stack, math formulas, technicals, tax rules, and Groww fees | [docs/tech-stack-and-engines.md](docs/tech-stack-and-engines.md) |
| Look up API endpoints, database tables, settings, backups, or fixes | [docs/api-and-data-reference.md](docs/api-and-data-reference.md) |
| Jump to the short AI summary | [docs/agents.md](docs/agents.md) |

*Older design notes and history:* [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md), [FUTURE.md](FUTURE.md), [MAXIMUM_DELTA_BUILD_SPEC.md](MAXIMUM_DELTA_BUILD_SPEC.md), [docs/audit-report.md](docs/audit-report.md), [docs/implementation-status.md](docs/implementation-status.md).

---

## Running Checks & Tests

```sh
# Backend tests (114 passing)
.venv/bin/pytest -q

# Check for unused Python code
.venv/bin/ruff check --select F401,F841,F811 maximum_delta apps tests scripts

# Frontend typecheck, unit tests, and production build
cd apps/web && npx tsc --noEmit --noUnusedLocals --noUnusedParameters && npm test && npm run build

# End-to-end browser test (uses system Chrome if Playwright's bundled browser isn't installed)
cd apps/web && PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run test:e2e
```

---

> **Heads up:** This is personal decision-support software that runs on your machine. It never places trades. All tax numbers, charges, return ranges, and AI opinions are estimates to help you think — not formal tax advice or SEBI-registered investment advice.
