# How to Use Maximum Delta

Think of this as your quick walkthrough. You can set everything up in about 5 minutes, and after that you only need a few minutes a week to keep an eye on your portfolio.

---

## 1. Getting Set Up (First Time Only)

1. Run `./start.sh` in your terminal and open **http://127.0.0.1:3000**.
2. Click the **Settings (⚙)** icon in the top-right corner.
3. Under **Groww & Gemini AI**:
   - **Groww (read-only):** Paste your `GROWW_API_KEY` and `GROWW_API_SECRET` once so the app can fetch a fresh daily token automatically. If you prefer, you can paste a one-day `GROWW_ACCESS_TOKEN` instead.
   - **Gemini AI:** Paste your `GEMINI_API_KEY`. Leaving **`gemini-3.1-flash-lite`** as the default keeps costs tiny — you can always switch to a stronger model for one specific question or stock later.
   - **Monthly AI Cap:** Set the maximum you're comfortable spending per month (default is `$5.00`). Once it hits that limit, the app simply stops calling AI and uses local math instead.
4. Under **Auto-Schedule & Resume**:
   - Pick how often you'd like reviews: `Manual Only`, `Daily`, `Weekly`, `Bi-Weekly`, or `Monthly`.
   - You don't have to leave your laptop on 24×7. When you open the app after a review is overdue, it shows a reminder button (or runs it automatically if you turn that checkbox on).
5. Under **Investment Rules & Hurdles**:
   - Choose your **Active Calculation Window**: `3M`, `6M`, `1Y`, or `3Y`. This instantly updates tax assumptions (short-term for 3M/6M, long-term for 1Y/3Y), switch math, your Holdings outlook column, and Market Finder defaults.
   - Tune your preferences if you want: **Focused Stock Target** (`8`), **Switch Hurdle** (`+4.5%/yr` after tax), **Min Return to Deploy Cash** (`14%/yr`), **Max Buy Position Size** (`25%`), and **LTCG Wait Guard** (`60 days`).
6. Click **Save Settings**. Your keys go into your OS keychain (or a locked-down `0600` `.env` file) — never into the database or logs.

---

## 2. Your Simple Weekly Loop

```mermaid
flowchart LR
    A["1. Open the app<br/>(./start.sh)"] --> B["2. Sync Groww<br/>(update holdings & cash)"]
    B --> C["3. Click Review<br/>(run math & AI checks)"]
    C --> D["4. Read cards & place<br/>trades you agree with in Groww"]
    D --> E["5. Mark Done or Skip,<br/>then Sync Groww later"]
```

- **When you place a trade in Groww:** Come back and click **Mark Done on Groww**. The next time you hit **Sync Groww**, the app confirms the fill and updates your FIFO tax lots.
- **When you don't want to take a suggestion:** Click **Skip**, pick a quick reason, and add a short note if you like. Future reviews remember it so you don't get repeated nagging. Changed your mind? Click **Undo Skip**.

---

## 3. A Quick Tour of Every Screen

### Portfolio (Your Home Screen)
- **Top 3 cards:** Your total portfolio value (plus actual cost basis and last sync time), your overall profit/loss with XIRR, and your available Groww cash (plus any tax/churn saved).
- **Advisor Verdict:** Tells you right away whether you should hold tight or act. A small badge tells you honestly whether the verdict used pure math (`Math · ₹0`) or AI + math (`AI + Math`).
- **Action Cards:**
  - `SWITCH POSITION` — Shows *Step 1: Sell* and *Step 2: Buy* with share counts and rupee estimates. Expand it to see the full tax/fee breakdown and an after-tax wealth chart.
  - `BUY NEW POSITION` / `ADD TO WINNER` — Suggests putting idle cash to work.
  - `EXIT POSITION` / `PARTIAL TRIM` — Flags a broken business or major risk worth exiting.
  - `HOLD X DAYS FOR LTCG` — Stops you from selling a profitable stock right before its 1-year anniversary, showing the exact unlock date and tax saved by waiting.
- **Alert Strip:** Surfaces serious thesis warnings and stocks turning LTCG within 30 days. Click any stock alert to open its detail panel.
- **Active Holdings Table:** Filter by `All`, `Action & Watch`, or `Strong`. Click **Value**, **P&L**, or **Outlook** column headers to sort. Click any row (or press `Enter`) to open its full dossier. Unlisted or untradable demat entries stay neatly tucked below the table.

### Market Finder
- **Scan Whole Market:** Looks across liquid Nifty 500 stocks, strategic ETFs (`MON100`, `GOLDBEES`, `SILVERBEES`, `NIFTYBEES`, `MID150BEES`, `LIQUIDBEES`), and your watchlist to surface top picks for 3M, 6M, 1Y, and 3Y.
- **AI Re-Verify:** Re-runs only the AI check on the current shortlist — handy when you want to test a stronger model or thinking level without re-downloading market data.
- **Search any ticker:** Type something like `TRENT` or `BSE:INFY` in the search box to fetch it on the spot and inspect its dossier.
- **Market Pulse & Note:** Shows overall market health (% of stocks above their 200-day average), leading sectors, and clickable news headlines behind the macro note.
- **Swap Report:** Tests each of your holdings (and spare cash) against the strongest replacement after tax and fees, plus an expandable *Other options* section.
- **Compare Any 2 Stocks:** Collapsible calculator to pit any holding or cash amount against any stock or ETF side by side.

### Decision Trail (See How the App Thinks)
If you ever wonder *"Why did it pick this stock?"*, this is the screen for you.
1. **Architecture & Process:** Shows live highlights from your latest run, step-by-step diagrams of both pipelines, and all 10 roles with what goes in, what comes out, and what rules keep them honest.
2. **Market Finder Funnel:** Shows how the entire market got narrowed down — liquidity filter, shortlist, fundamentals, forensic rejections, sector limits, and exact score bars.
3. **Committee & Stock Trail:** Walks through a single stock's 5-step decision story.
4. **Agent Performance & Runs:** Tracks your monthly AI spend, how fast each agent ran, token counts, and any fallbacks. Click any row to open the **Call Trace** drawer and read what each role actually wrote.

### Ask Advisor
- Ask normal questions in plain English — like *"Which holding is weakest right now?"* or *"Compare WEAKCO vs SUPERCO"*.
- If you name a stock, the app runs exact after-tax switch math behind the scenes before Gemini answers, so the numbers aren't guesses.
- You can pick a different model or thinking level for just that one question. The side panel also keeps your **Past Reviews** and **Decision Outcomes** (how stocks moved after you acted or skipped).

### Tax & CSV
- **Financial Year Tax Summary:** Estimated realized tax, STCG vs LTCG split, and how much of your **₹1.25L annual LTCG exemption** you've used.
- **Download CA CSV:** One click gives you a clean spreadsheet for your chartered accountant.
- **LTCG Countdown & Loss Harvesting:** Lists short-term holdings working toward LTCG, plus lots currently sitting at a loss if you want to offset gains.
- **Import Groww Tradebook CSV:** Upload your CSV, hit **Preview CSV** to see how many trades, skips, new stocks, and warnings it found, then import. This gives every share its true purchase date for accurate tax math.
- **Manual Cash or Trade Entry:** Handy if you ever want to record off-Groww cash or an older trade. It prevents accidental zero-value entries and won't fail if an optional watchlist sync hiccups.

---

## 4. The Stock Detail Drawer

Clicking any stock anywhere opens a 4-tab panel on the right:

- **Outlook & Thesis:** A plain-English summary, a **1M / 3M / 6M / 1Y / 3Y Worst / Likely / Best** return table with win odds, the Bull case, the Bear case, catalysts, and clear exit triggers.
- **Decision Trail:** The 5-step story for this stock (`Context → Quant → AI Debate → Risk Check → Verdict`) plus past AI calls.
- **Technicals & Fundamentals:** The 4-pillar scorecard, trend stage, RSI(14) gauge, MACD, Up/Down volume signal, moving averages, support / 52-week high / 2×ATR stop, price history chart, Reverse-DCF check, and 12 business quality numbers.
- **Tax Lots & Sources:** Your exact FIFO buy dates and days left to LTCG (if you own it), plus dated news and filing links.

---

## 5. Quick Plain-English Glossary

| Term | What it means in plain English |
| --- | --- |
| **XIRR** | Your real yearly return taking into account *when* you put money in or took it out. |
| **FIFO Tax Lot** | "First in, first out" — Indian tax rules assume the oldest shares you bought are the ones sold first. |
| **STCG / LTCG** | Short-term gains (<1 year, taxed at 20% + 4% cess) vs long-term gains (>1 year, taxed at 12.5% + 4% cess after the first ₹1.25L per year). |
| **LTCG Cliff Guard** | Tells you to pause when selling a profitable lot that is within 60 days of turning long-term (unless the company is in serious trouble). |
| **Reverse-DCF** | Starts from today's P/E ratio and figures out how fast the company *has* to grow for the next 5 years to deserve that price. |
| **Forensic Hygiene** | A 0–100 health check that flags things like fake-looking profits (low cash flow), heavy debt, promoter selling/pledging, or collapsing earnings. |
| **Stage 1–4** | Simple chart trend label: `1` Resting/basing, `2` Healthy uptrend, `3` Losing steam at the top, `4` Downtrend. |
| **VCP Squeeze** | Price swings tightening up before a possible breakout move. |
| **2×ATR Stop** | A sensible safety-line price placed two average daily swings below the current price. |
| **Materiality Cache** | The app's money-saving memory — if a stock's price, news, and age haven't changed much, it reuses the last AI review for ₹0. |
