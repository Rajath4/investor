# Technology Stack & Quantitative / Tax Engines

> **Progressive disclosure:** Section 1 is a quick technology matrix. Sections 2–7 explain every financial, technical, valuation, outlook, and tax engine in **plain English first**, followed by the **exact formulas, weights, and code references**.

---

## 1. Complete Technology Stack Matrix

| Layer | Technology | Version | Role & Rationale |
| --- | --- | --- | --- |
| **Frontend Framework** | Next.js (Webpack) + React | `16.3.5` / `19.1.0` | Fast App Router UI, built-in `/api/*` rewrite proxy to backend, clean static/dynamic output. |
| **Language (UI)** | TypeScript | `^5.7.0` | Strict end-to-end API contract typing (`v2-types.ts`, `--noUnusedLocals --noUnusedParameters`). |
| **Styling & Icons** | Tailwind CSS v4 + Lucide React | `^4.0.0` / `^0.468.0` | Crisp, accessible utility styling and lightweight vector icons. |
| **Data Visualization** | Recharts | `^3.10.1` | Interactive after-tax wealth race bar charts and price history area charts. |
| **Backend API** | FastAPI + Uvicorn | `>=0.115` / `>=0.34` | High-speed typed HTTP gateway, Pydantic v2 validation, auto OpenAPI/Swagger at `/docs`. |
| **Data Validation** | Pydantic v2 + `pydantic-settings` | `>=2.7` | Strict request/response contracts and structured LLM JSON schema enforcement. |
| **Database & ORM** | SQLAlchemy 2.0 + SQLite WAL *(default)* / PostgreSQL 16 *(Docker)* | `>=2.0` / `psycopg>=3.2` | Zero-ops local ACID storage with WAL mode, `Numeric` precision for money, and optional Postgres parity. |
| **Numerical Computing** | NumPy + SciPy + Python `Decimal` | `>=2` / `>=1.14` | Vectorized returns/volatility/technicals; exact `Decimal` arithmetic for cash, FIFO lots, taxes, and fees. |
| **HTTP & Scheduling** | `httpx` + APScheduler | `>=0.28` / `>=3.11` | Bounded-timeout REST calls (mockable via `httpx.MockTransport` in tests) and coalesced 5-minute scheduler ticks. |
| **Broker Integration** | `growwapi` *(optional extra)* | `>=1.5` | Read-only Groww portfolio/orders/cash/quote sync with auto token exchange. |
| **Document Parsing** | `pypdf` | `>=6` | Text extraction for uploaded company PDFs and filings. |
| **AI Provider** | Google Gemini REST API (`v1beta`) | Native `httpx` client | No heavy SDK lock-in; exact control over `thinkingConfig`, timeouts, token/cost logging, and fallbacks. |
| **Testing & Lint** | `pytest` + `ruff` + `vitest` + Playwright | `>=8` / `>=0.16` / `^4.1` / `^1.50` | 114 backend tests, unused-code checks, frontend unit tests, and headless Chromium E2E suite. |

---

## 2. Reverse-DCF Implied Growth Solver (`quant_brain.py`)

**Plain English:** Instead of guessing a fair price target, Reverse-DCF asks *"How fast must this company grow earnings every year for the next 5 years to justify today's P/E ratio?"* — then compares that expectation against its **actual observed growth**.

**Exact Model:**
- Solves for 5-year annual earnings growth $g \in [-0.25, +0.65]$ via 32-step binary search:

$$\text{Fair P/E}(g) = \sum_{t=1}^{5} \frac{0.25 \cdot (1+g)^t}{(1+r)^t} + \frac{18.0 \cdot (1+g)^5}{(1+r)^5}$$

- Defaults: discount rate $r = 12\%$, reinvestment-adjusted payout $= 25\%$, terminal multiple $= 18\times$.
- **Growth Edge** $= \text{observed\_growth} - \text{implied\_growth\_5y}$.
- **Labels:**
  - Edge $\ge +5\%$: `Mispriced Compounder`
  - Edge $\in [-5\%, +5\%)$: `Fairly Priced Growth`
  - Edge $\in [-12\%, -5\%)$: `Premium — Needs Execution`
  - Edge $< -12\%$ (or P/E $> 85\times$ with growth $< 28\%$): `Priced for Perfection`
  - ETFs: `Index / Commodity ETF`

---

## 3. Forensic Hygiene & Permanent-Loss Scanner (`quant_brain.py`)

**Plain English:** Starts every stock at `100 / 100` and deducts points for classic Indian-market wealth-destroyer red flags (ETFs default to `95 / Clean`).

| Red Flag Trigger | Deduction | Skipped for Banks/NBFCs? |
| --- | --- | --- |
| Negative ROCE (`< 0%`) or ROE (`< -5%`) | `-22` | No |
| Negative Operating Margin (`< 0%`) | `-18` | Yes |
| Poor Cash Conversion (`CFO/PAT < 0.40x` / `< 0.65x`) | `-30` / `-12` | Yes |
| High Leverage (`D/E > 1.8x` / `> 1.0x`) | `-25` / `-10` | Yes |
| Promoter Stake Decline (`QoQ < -2.5%`) | `-15` | No |
| High Promoter Pledge (`> 15%`) | `-25` | No |
| Falling Knife (`> 35%` off 52W high **and** EPS growth `< 0%`) | `-28` | No |
| Deep Pullback (`> 35%` off 52W high, positive EPS growth) | `-10` | No |
| Extreme Valuation (`P/E > 90x` and EPS growth `< 22%`) | `-18` | No |
| Illiquid (`0 < ADV < ₹25L/day`) | Applied penalty | No |

---

## 4. Technical & Trend Analysis Engine (`technicals.py`)

**Plain English:** Pure NumPy engine (`< 1 ms` per stock, zero `NaN`/`Inf`) that tells you whether a stock is in a healthy uptrend, extended, basing, or falling — so you don't buy a great business at a terrible chart point.

- **Weinstein / Minervini Stage Classification:** `Stage 1` (Basing), `Stage 2` (Advancing Uptrend), `Stage 3` (Topping / Distribution), `Stage 4` (Declining Downtrend).
- **Wilder RSI (14):** Smoothed average gain/loss momentum oscillator (Zones: `< 30` Oversold, `> 75` Overbought).
- **MACD (12, 26, 9):** EMA-12 minus EMA-26 signal crossovers and histogram state.
- **Moving Averages:** SMA 20 / 50 / 150 / 200 alignment + 200-DMA rising check + % distance from 50-DMA and 52W high.
- **Institutional Volume Signal:** 20-day Up-Volume / Down-Volume ratio (`Institutional Accumulation` vs `Distribution`).
- **Bollinger Band VCP Squeeze:** Flags tight volatility contraction before potential breakout.
- **Actionable Levels:** Support floor, 52W resistance, and **2×ATR trailing stop** risk guide.

---

## 5. Multi-Horizon Probabilistic Return Outlook (`outlook.py`)

**Plain English:** Generates realistic **Worst (10th pct) · Likely (median) · Best (90th pct)** return ranges and **Chance of Gain** across `1M`, `3M`, `6M`, `1Y`, and `3Y`. Short horizons feel recent momentum; long horizons are dominated by fundamentals and growth uncertainty.

**Exact Log-Normal Model:**
- Trading days: `1M = 21`, `3M = 63`, `6M = 126`, `1Y = 252`, `3Y = 756`.
- Annualized volatility $\sigma$: shrunk `60%` realized 252d vol + `40%` norm (`28%` stocks, `16%` ETFs), clamped to `[8%, 85%]`.
- Short-horizon momentum tilt from 63d return (capped at $\pm 15\%$), weighted by `{"1M": 1.0, "3M": 0.8, "6M": 0.5, "1Y": 0.25, "3Y": 0.0}`.
- Total log-horizon spread blends realized $\sigma\sqrt{T}$ with empirical rolling dispersion (for $\le 6\text{M}$) plus fundamental growth uncertainty (`±6%/yr`):

$$\text{sd}_T = \sqrt{\sigma_T^2 + (0.06 \cdot T)^2}, \quad \text{Bear/Bull} = e^{\text{centre} \mp 1.2816 \cdot \text{sd}_T} - 1$$

- Chance of Gain: $\Phi(\text{centre} / \text{sd}_T)$ via `math.erf`.

---

## 6. After-Tax Switch Engine, FIFO Tax & Groww Charges (`switch_engine.py`, `lots.py`, `fees.py`, `tax.py`)

**Plain English:** Switching a healthy stock costs **real money upfront** (immediate tax + brokerage + STT + DP fee + slippage). The engine only recommends `SWITCH` if the replacement still beats keeping your current stock **after paying every rupee of friction and clearing your hurdle rate** over your active window (`3M`, `6M`, `1Y`, or `3Y`).

### Decision Hierarchy
1. **Broken Thesis / High Ruin Risk:** Emit `SELL` (or `SWITCH` to best clean replacement) immediately on merit.
2. **60-Day LTCG Cliff Guard:** If a profitable FIFO lot turns LTCG within `≤ ltcg_cliff_guard_days` (default **60 days**) and saves `≥ ₹500` in tax without urgent thesis danger, emit `WAIT_FOR_LTCG` with exact unlock date and rupees saved.
3. **Healthy Holding vs Challenger:** Compare exact terminal after-tax wealth at $T \in \{0.25, 0.5, 1.0, 3.0\}$ years (incumbent exit tax evaluated per FIFO lot at $t = T$; challenger taxed at `STCG` for `<1Y` and `LTCG` for `≥1Y`). Emit `SWITCH` only if it clears the user's `long_term_hurdle_cagr` (default `+4.5%/yr`).

### Indian Equity Delivery Tax Defaults (UI-Editable)
| Parameter | Default | Notes |
| --- | --- | --- |
| **STCG Rate** | `20.0%` | Holding period ≤ 365 days |
| **LTCG Rate** | `12.5%` | Holding period > 365 days (equity-qualified) |
| **Health & Education Cess** | `4.0%` | Applied on tax payable (`× 1.04`) |
| **Annual LTCG Exemption** | `₹1,25,000` | Consumed FIFO across FY realized + simulated sales |
| **Non-Equity ETFs (Gold/Silver/International)** | Slab / STCG | Flagged via `equity_tax_qualified=False` |

### Itemized Groww Equity Delivery Fee Model (`fees.py`)
| Component | Default Formula | Side |
| --- | --- | --- |
| **Brokerage** | `min(₹20, 0.10% × notional)` | Buy & Sell |
| **STT** | `0.10% × notional` | Buy & Sell |
| **Stamp Duty** | `0.015% × notional` | Buy only |
| **Exchange Charge** | `0.00297% × notional` | Buy & Sell |
| **SEBI Fee** | `0.0001% × notional` | Buy & Sell |
| **DP Charge** | `₹16.50` per sell ISIN | Sell only |
| **GST** | `18% × (brokerage + exchange + SEBI + DP)` | Buy & Sell |
| **Market-Impact Slippage** | `base_bps + 50 × √(notional / ADV)` | Buy & Sell |

---

## 7. Two-Stage Market Finder Scoring (`market_finder.py`)

1. **Stage 1 — Fast Price Scan (Free, Cached):** Fetches NSE Nifty 500 CSV + strategic ETFs + watchlist; pulls daily Yahoo Chart history; filters out no-data, `<120d` history, stale quotes (`>10d`), and illiquid names.
2. **Stage 2 — Deep Shortlist & Fundamentals:** Pulls Screener.in fundamentals + Google News RSS only for the shortlist; computes Technicals, Reverse-DCF, Forensic Hygiene, and Outlooks.
3. **Horizon-Weighted Percentile Ranking:**

| Horizon | Strategy Focus | Exit Tax | Weights (`base` / `sharpe` / `quant` / `pre`) |
| --- | --- | --- | --- |
| **3M** | Short-Term Momentum & Trend | STCG | `25%` / `30%` / `10%` / `35%` |
| **6M** | Swing Momentum & Earnings Accel | STCG | `30%` / `25%` / `20%` / `25%` |
| **1Y** | 1-Year GARP (Growth & Valuation) | LTCG | `35%` / `25%` / `25%` / `15%` |
| **3Y** | 3-Year High-ROCE Compounders | LTCG | Fundamental durability & Reverse-DCF focus |

- Sector concentration cap prevents all top picks from piling into a single sector; `Avoid Trap` verdicts from Gemini are hard-excluded from Swap Report replacements.
