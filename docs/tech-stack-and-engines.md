# Tech Stack & How the Math Works

This guide covers two things: the tools used to build Maximum Delta, and the exact math behind every score, chart indicator, return range, tax estimate, and Groww fee. Every section starts with a simple explanation before showing the exact formula.

---

## 1. The Tools We Used (and Why)

| Part of the app | Tool | Version | Why we chose it |
| --- | --- | --- | --- |
| **Web UI** | Next.js (Webpack) + React | `16.3.5` / `19.1.0` | Fast, reliable React app with a built-in proxy so the browser never deals with cross-port CORS headaches. |
| **Type Safety (UI)** | TypeScript | `^5.7.0` | Catches mismatched field names between Python and React before you even run the app. |
| **Styling & Icons** | Tailwind CSS v4 + Lucide React | `^4.0.0` / `^0.468.0` | Clean, responsive styling and crisp icons with almost zero CSS bloat. |
| **Charts** | Recharts | `^3.10.1` | Interactive bar charts (after-tax wealth race) and area charts (price history). |
| **Backend API** | FastAPI + Uvicorn | `>=0.115` / `>=0.34` | Fast Python API that automatically validates inputs and generates live Swagger docs at `/docs`. |
| **Validation** | Pydantic v2 + `pydantic-settings` | `>=2.7` | Checks every API request and forces Gemini replies to follow strict JSON shapes. |
| **Database** | SQLAlchemy 2.0 + SQLite WAL *(default)* / PostgreSQL 16 *(Docker)* | `>=2.0` / `psycopg>=3.2` | A single local database file for everyday use, with clean Postgres support if you ever use Docker. |
| **Math & Money** | NumPy + SciPy + Python `Decimal` | `>=2` / `>=1.14` | NumPy handles fast stock indicators; `Decimal` keeps rupees, quantities, and tax math exact. |
| **HTTP & Scheduling** | `httpx` + APScheduler | `>=0.28` / `>=3.11` | Clean REST calls with timeouts and a lightweight 5-minute schedule checker. |
| **Broker Read-Only** | `growwapi` *(optional)* | `>=1.5` | Connects read-only to Groww for holdings, cash, orders, and quotes. |
| **PDF Reading** | `pypdf` | `>=6` | Extracts text from uploaded company filings and PDFs. |
| **AI Brain** | Google Gemini REST API (`v1beta`) | Direct `httpx` call | No bloated SDK — gives us full control over thinking mode, timeouts, exact costs, and fallbacks. |
| **Testing & Lint** | `pytest` + `ruff` + `vitest` + Playwright | `>=8` / `>=0.16` / `^4.1` / `^1.50` | Covers Python logic, unused code, UI helpers, and real browser workflows. |

---

## 2. Reverse-DCF: "How Much Growth Is Already Baked Into the Price?"

**Simple idea:** Trying to guess a stock's "exact fair price" is full of guesswork. Reverse-DCF flips the question around: given today's P/E ratio, *how fast does this company have to grow its profits every year for the next 5 years just to justify what people are already paying?*

For example, if a stock trades at a high P/E that implies **24%/yr** growth, and the company is actually growing **12%/yr**, it's priced for perfection. If it implies **15%/yr** and the company is growing **25%/yr**, you have a nice margin of safety.

<details>
<summary><strong>Exact formula (<code>quant_brain.py</code>)</strong></summary>

Uses a 32-step binary search to solve for $g \in [-0.25, +0.65]$:

$$\text{Fair P/E}(g) = \sum_{t=1}^{5} \frac{0.25 \cdot (1+g)^t}{(1+r)^t} + \frac{18.0 \cdot (1+g)^5}{(1+r)^5}$$

- Discount rate $r = 12\%$, cash payout ratio $= 25\%$, terminal exit multiple $= 18\times$.
- **Growth Edge** $= \text{observed growth} - \text{implied 5Y growth}$.
- Labels:
  - Edge $\ge +5\%$: `Mispriced Compounder`
  - Edge $-5\%$ to $+5\%$: `Fairly Priced Growth`
  - Edge $-12\%$ to $-5\%$: `Premium — Needs Execution`
  - Edge $< -12\%$ (or P/E $> 85\times$ with growth $< 28\%$): `Priced for Perfection`
  - ETFs: `Index / Commodity ETF`

</details>

---

## 3. Forensic Hygiene Check (0 to 100)

**Simple idea:** Good earnings don't mean much if the cash isn't actually hitting the bank or the company is drowning in debt. Every stock starts at **100**, and points are knocked off for common red flags in Indian markets. (ETFs default to **95 / Clean**.)

| Red flag | Points off | Applies to banks/NBFCs? |
| --- | --- | --- |
| Negative ROCE (`< 0%`) or ROE (`< -5%`) | `-22` | Yes |
| Negative operating margin (`< 0%`) | `-18` | No |
| Weak cash flow vs profit (`CFO/PAT < 0.40x` / `< 0.65x`) | `-30` / `-12` | No |
| Heavy debt (`Debt/Equity > 1.8x` / `> 1.0x`) | `-25` / `-10` | No |
| Promoters trimming stake (`QoQ < -2.5%`) | `-15` | Yes |
| High promoter pledge (`> 15%`) | `-25` | Yes |
| Falling knife (`> 35%` below 52W high **and** falling EPS) | `-28` | Yes |
| Deep dip (`> 35%` below 52W high, EPS still growing) | `-10` | Yes |
| Sky-high P/E (`> 90x` with EPS growth `< 22%`) | `-18` | Yes |
| Very low daily trading volume (`< ₹25L/day`) | Penalty applied | Yes |

---

## 4. Technical & Chart Check (`technicals.py`)

**Simple idea:** Even a fantastic company can be painful to buy if it's already falling hard or way too stretched. This pure NumPy module reads daily prices and volumes (in under 1 millisecond per stock) to give you a plain-English timing read:

- **Stage 1–4 Trend:** `Stage 1` Basing (resting), `Stage 2` Healthy uptrend, `Stage 3` Topping out, `Stage 4` Downtrend.
- **RSI (14):** Measures whether buyers or sellers are getting tired (below `30` = oversold, above `75` = overbought).
- **MACD (12, 26, 9):** Spots momentum speeding up or slowing down.
- **Moving Averages (SMA 20 / 50 / 150 / 200):** Checks whether price is comfortably above key trend lines and whether the 200-day average is rising.
- **Up/Down Volume Ratio (20d):** Tells you whether big money is quietly buying on green days (`Institutional Accumulation`) or selling on red days (`Distribution`).
- **VCP Squeeze:** Flags tight price coils that often come before a bigger move.
- **Key Price Levels:** Nearest support floor, 52-week high, and a **2×ATR trailing stop** guide for risk management.

---

## 5. Return Outlook Ranges: Worst, Likely & Best (`outlook.py`)

**Simple idea:** Nobody can predict an exact stock price, so we show a realistic range across **1M, 3M, 6M, 1Y, and 3Y**:
- **Worst** = 10th percentile (a rough patch, though not the absolute worst day imaginable).
- **Likely** = the middle estimate.
- **Best** = 90th percentile (a strong run).
- **Chance of Gain** = rough odds of finishing above 0%.

Over **1–3 months**, recent momentum nudges the center up or down. Over **3 years**, momentum fades out and business growth + uncertainty about that estimate take over.

<details>
<summary><strong>Exact log-normal math</strong></summary>

- Trading days used: `1M = 21`, `3M = 63`, `6M = 126`, `1Y = 252`, `3Y = 756`.
- Annual volatility $\sigma$: `60%` stock's own 1Y realized vol + `40%` market norm (`28%` stocks / `16%` ETFs), kept between `8%` and `85%`.
- Momentum tilt: based on 63-day return (capped at $\pm 15\%$), weighted `{"1M": 1.0, "3M": 0.8, "6M": 0.5, "1Y": 0.25, "3Y": 0.0}`.
- Spread adds fundamental uncertainty of `±6%/yr`:

$$\text{sd}_T = \sqrt{\sigma_T^2 + (0.06 \cdot T)^2}, \quad \text{Bear / Bull} = e^{\text{centre} \mp 1.2816 \cdot \text{sd}_T} - 1$$

- Chance of gain $= \Phi(\text{centre} / \text{sd}_T)$ using `math.erf`.

</details>

---

## 6. After-Tax Switch Math, Taxes & Groww Fees

**Simple idea:** Selling a good stock triggers tax and fees *today*. That means any replacement stock starts behind and has to earn back that cost — *plus* beat your hurdle rate (default **+4.5%/yr**) — before switching makes sense.

### How It Decides
1. **If the business is broken** (or permanent-loss risk is high), it tells you to `SELL` or `SWITCH` right away.
2. **60-Day LTCG Wait Guard:** If selling a profitable lot would trigger 20% short-term tax today, but waiting **≤ 60 days** drops it to 12.5% long-term tax (saving at least **₹500**), it emits `WAIT_FOR_LTCG` with the unlock date and exact savings.
3. **If the holding is healthy:** Compares after-tax ending wealth at your chosen window (`3M`, `6M`, `1Y`, or `3Y`). It only says `SWITCH` if the challenger wins after paying every rupee of tax, brokerage, DP fee, and slippage — and clears your hurdle.

### Default Tax Rates (Editable in Settings)
- **STCG (held ≤ 365 days):** `20.0%` + `4%` cess.
- **LTCG (held > 365 days, equity-qualified):** `12.5%` + `4%` cess, with the **₹1,25,000** annual exemption applied automatically across your financial year.
- **Non-equity ETFs (Gold, Silver, International):** Taxed at STCG/slab assumption (`equity_tax_qualified=False`).

### Groww Equity Delivery Fee Estimate (`fees.py`)
| Fee | How it's calculated | Charged on |
| --- | --- | --- |
| Brokerage | `min(₹20, 0.10% × trade value)` | Buy & Sell |
| STT | `0.10% × trade value` | Buy & Sell |
| Stamp Duty | `0.015% × trade value` | Buy only |
| Exchange Fee | `0.00297% × trade value` | Buy & Sell |
| SEBI Fee | `0.0001% × trade value` | Buy & Sell |
| DP Charge | `₹16.50` per stock sold | Sell only |
| GST | `18% × (brokerage + exchange + SEBI + DP)` | Buy & Sell |
| Slippage | `base bps + 50 × √(order size / daily volume)` | Buy & Sell |

---

## 7. How Market Finder Ranks the Whole Market (`market_finder.py`)

Scanning all ~500 Nifty stocks with fundamental scraping every time would be slow, so it works in two quick passes:

1. **Pass 1 (fast price scan):** Downloads cached daily price history for Nifty 500 + strategic ETFs + your watchlist. Drops anything with no data, `<120` trading days of history, stale quotes (`>10` days old), or poor liquidity.
2. **Pass 2 (deep check on finalists):** Fetches Screener financials and Google News RSS only for the shortlist, then scores them using weights tailored to your timeframe:

| Window | Focus | Exit tax assumed | Weights (`Expected Return` / `Risk-Adjusted` / `Quality` / `Momentum`) |
| --- | --- | --- | --- |
| **3M** | Short-term trend & breakouts | STCG | `25%` / `30%` / `10%` / `35%` |
| **6M** | Swing trend + earnings speedup | STCG | `30%` / `25%` / `20%` / `25%` |
| **1Y** | Growth at a fair price (GARP) | LTCG | `35%` / `25%` / `25%` / `15%` |
| **3Y** | Durable high-ROCE compounders | LTCG | Long-term quality & Reverse-DCF focus |

It also caps how many picks can come from the same sector and automatically excludes anything Gemini labels **`Avoid Trap`** from swap suggestions.
