# AI Agents, Multi-Role Pipelines & Cost Governance

> **In 60 seconds:** Maximum Delta uses **10 specialized roles** — **4 deterministic local engines (₹0)** that do all heavy math and filtering first, plus **6 Gemini AI roles** invoked efficiently via **single-call multi-role structured JSON prompts**, guarded by a **₹0 Materiality Cache** and a hard monthly budget cap.

---

## 1. Two 6-Stage Pipelines

### A. Portfolio Review Pipeline (`run_full_advisor_review`)

```mermaid
flowchart LR
    S1["1. Sync & FIFO<br/>(Math · ₹0)"] --> S2["2. Quant & Forensic<br/>(Math · ₹0)"]
    S2 --> S3["3. Materiality Cache<br/>(Math · ₹0)"]
    S3 --> S4["4. 3-Role Research<br/>Committee (Gemini)"]
    S4 --> S5["5. CIO Synthesis<br/>(Gemini)"]
    S5 --> S6["6. After-Tax Switch<br/>& LTCG Guard (Math · ₹0)"]
```

### B. Market Finder Pipeline (`run_market_scan`)

```mermaid
flowchart LR
    M1["1. Nifty 500 + ETF<br/>Liquidity Gate (Math · ₹0)"] --> M2["2. Momentum & Trend<br/>Shortlist (Math · ₹0)"]
    M2 --> M3["3. Fundamentals &<br/>News Fetch (Free Feeds)"]
    M3 --> M4["4. Quant, Forensic &<br/>Outlook Ranking (Math · ₹0)"]
    M4 --> M5["5. 4-Role Discovery AI<br/>(Gemini Single Call)"]
    M5 --> M6["6. Swap Report &<br/>Sector Caps (Math · ₹0)"]
```

---

## 2. Complete 10-Agent Roster

Every role has a narrow mandate, explicit input/output contract, and hard guardrails (live-inspectable in **Decision Trail → Architecture & Process**).

| # | Role / Agent | Category | Engine | Execution Pattern | Mandate |
| --- | --- | --- | --- | --- | --- |
| 1 | **Groww Portfolio & FIFO Engine** | Deterministic Gate | Math · ₹0 | Local Python/Decimal | Reconciles holdings, cash, orders, and exact FIFO tax lots; separates untradable demat ISINs. |
| 2 | **Quant, Reverse-DCF & Forensic Engine** | Deterministic Gate | Math · ₹0 | Local NumPy | Computes 4-Pillar scores, Stage 1–4 technicals, Reverse-DCF implied growth, and 0–100 hygiene score. |
| 3 | **Materiality Cache** | Deterministic Gate | Math · ₹0 | Local SQLite | Blocks redundant LLM spend when price, filings, news, and age have not moved materially. |
| 4 | **After-Tax Switch & LTCG Engine** | Deterministic Gate | Math · ₹0 | Local Python/Decimal | Enforces horizon-aware after-tax hurdle math, Groww fee deductions, and 60-day LTCG Cliff Guard. |
| 5 | **Role 1: Filing & Catalyst Analyst** | Investment Committee | Gemini AI | Single-call 3-role JSON | Extracts Q-o-Q narrative delta, earnings catalysts, and dated news signals. |
| 6 | **Role 2: Growth & Moat Analyst** | Investment Committee | Gemini AI | Single-call 3-role JSON | Builds 3-year Bull/Base compounding case, conviction score, and plain-English thesis. |
| 7 | **Role 3: Devil's Advocate** | Investment Committee | Gemini AI | Single-call 3-role JSON | Short-seller lens: flags permanent-loss risk, bear case, and measurable thesis breakers. |
| 8 | **Chief Investment Officer (CIO)** | Investment Committee | Gemini AI | Dedicated Sequential Call | Reviews the holistic portfolio (holdings, cash, challengers, macro, user skip notes) to adjust conviction & write the executive letter. |
| 9 | **Market Discovery AI Strategist** | Discovery & Advisory | Gemini AI | Single-call 4-role JSON | Simultaneously plays **Macro & Policy Strategist**, **Fundamental Screener**, **Risk & Trap Detector**, and **Swap & Tax Strategist** over shortlisted picks. |
| 10 | **Portfolio Q&A Advisor** | Discovery & Advisory | Gemini AI | Dedicated On-Demand Call | Tool-augmented chat that runs deterministic tax/switch math first, then answers with exact rupee citations. |

---

## 3. Deep Technical Specifications by Gemini Task

All LLM calls go through `call_gemini_json()` in [committee.py](../maximum_delta/advisor/committee.py) using Google's `generateContent` REST endpoint with `responseMimeType: "application/json"`.

### `StockCommittee` — `StockCommitteeSchema`
- **Roles bundled in 1 call** (cuts latency & token overhead by ~65%): Filing & Catalyst Analyst, Growth & Moat Analyst, Devil's Advocate.
- **Inputs:** Deterministic quant profile, Reverse-DCF, Forensic flags, Technicals, up to latest dated evidence/news excerpts, and (if held) position qty/avg price/value/P&L.
- **Validated Pydantic fields:**
  - `thesis_status`: `"strong" | "watch" | "broken"`
  - `conviction`: `1.0 .. 10.0`
  - `permanent_loss_risk`: `"low" | "medium" | "high"`
  - `bear_3y_cagr` (`-0.45..0.45`), `base_3y_cagr` (`-0.30..0.45`), `bull_3y_cagr` (`-0.15..0.65`)
  - `one_line_verdict`, `why_plain_english`, `narrative_delta_qoq`
  - `bull_case_points`, `bear_case_points`, `catalysts`, `thesis_breakers`, `cited_evidence_ids`, `agent_feedback` (keyed by `filing_extractor`, `growth_analyst`, `devils_advocate`).

### `CIOPortfolioSynthesis` — `CIOPortfolioSynthesisSchema`
- **Inputs:** Portfolio snapshot, held profiles, top 6 external challengers, living theses, macro headlines, and up to 15 recent user action responses (skip notes = Living Memory).
- **Validated Pydantic fields:** `market_posture` (`"Offensive Compounding" | "Selective High-Conviction" | "Tactical Cash & ETF Defense"`), `headline`, `executive_letter`, `portfolio_risks`, and `stock_adjustments` (bounded `conviction` and `adjusted_base_3y_cagr`).

### `FinderMemo` — 4-Role Market Discovery Synthesis
- **Inputs:** Focus horizon (`3M / 6M / 1Y / 3Y`), shortlisted picks with fundamentals/technicals/news, macro/policy RSS headlines, and user holdings summary.
- **Outputs:** `headline`, `summary`, `swap_verdict`, `macro_tailwinds`, `beneficiary_sectors`, `cautions`, and per-stock `vetted_picks` with `ai_verdict` (`Top Buy`, `Strong Buy`, `Watch`, `Avoid Trap`), `ai_conviction`, `ai_thesis`, `key_risk`, and `news_catalyst`.
- **Hard Guardrail:** Any candidate labeled `Avoid Trap` is automatically excluded from Swap Report recommendations.

### `AdvisorChat` — `AdvisorChatResponseSchema`
- **Tool-Augmented Grounding:** Regex-matches tickers in the user's question and executes `compare_hold_vs_switch()` deterministically **before** calling Gemini.
- **Validated Pydantic fields:** `answer_markdown`, `key_takeaways`, `follow_up_questions`.
- **Telemetry:** Returns `model_used`, `requested_model`, `fallback_used`, `fallback_reason`, `thinking_level`, `mode`, `cost_inr`, and `simulations`.

---

## 4. Cost Governance & Materiality Cache

Every Gemini call is logged to append-only `records` (`kind="model_usage"`) with exact tokens, latency, USD/INR cost, requested vs actual model, and fallback metadata.

- **Materiality Cache (₹0 reuse):** A stored `living_thesis` is reused without calling Gemini when **all** are true:
  1. Thesis age `< materiality_cache_days` (default **14 days**).
  2. Price move since last analysis `< materiality_price_move_pct` (default **8%**).
  3. No new filing or material evidence arrived after the thesis timestamp.
  4. User did not click **Fresh AI Analysis** (`force=True`).
- **Hard Monthly Budget Cap:** Before every request, `monthly_ai_spend_usd()` sums current-month `model_usage` rows. If `spent >= monthly_ai_budget_usd` (default **$5.00**), the gateway returns `status="budget_capped"` and degrades safely to deterministic analysis.
- **Token/Pricing Ledger:** `GEMINI_PRICING_PER_M` tracks approximate input/output USD per 1M tokens (`usd_to_inr` default `86.0`). Visible in **Settings**, the **Footer**, and **Decision Trail → Agent Performance**.

---

## 5. Model Catalog, Deep Thinking & Honest Fallback Chain

Configured in [settings_store.py](../maximum_delta/advisor/settings_store.py) and editable in **Settings** (or overridden per query in **Market Finder**, **Ask Advisor**, and **Stock Dossier**):

| Tier | Example Models | Default Role | Cost Profile |
| --- | --- | --- | --- |
| **Fast & Low-Cost** | `gemini-3.1-flash-lite` *(default)*, `gemini-flash-lite-latest`, `gemini-3.5-flash-lite` | Daily reviews, committee, chat | Free/Low (`~$0.075/$0.30` per 1M tok) |
| **Balanced Flash** | `gemini-3-flash-preview`, `gemini-3.5-flash`, `gemini-flash-latest`, `gemini-3.6..3.8-flash` | Richer vetting / stronger reasoning | Low / Paid API |
| **Deep Thinking / Pro** | `gemini-3.1-pro-preview`, `gemini-pro-latest`, `gemini-4-helium/carbon/hydrogen/neon/argon`, `deep-research-preview-*` | High-stakes re-verification | Paid API (`~$1.25–$2.50` in / `$10–$15` out) |

### Thinking Mode Compatibility
- **Levels:** `off` (default, fastest/cheapest), `low`, `medium`, `high`.
- **Protocol translation:** Gemini 2.5 models receive `thinkingBudget` (`1024 / 4096 / 12288`); Gemini 3/4 models receive `thinkingLevel` (`LOW / MEDIUM / HIGH`).
- **Automatic retry on HTTP 400:** If a model rejects `thinkingConfig`, the gateway automatically retries the same model once without `thinkingConfig`.

### Honest Fallback Chain
- **Deep model preferred:** `preferred_model → gemini-3-flash-preview → gemini-3.1-flash-lite → gemini-flash-lite-latest`.
- **Flash/Lite model preferred:** `preferred_model → gemini-3.1-flash-lite → gemini-flash-lite-latest`.
- **Triggers:** HTTP `400`, `404`, `429` (quota), or `503`.
- **Transparency:** The UI always surfaces an amber `Fallback used` badge with exact `requested_model → actual_model` and error reason.
- **Offline / No Key:** Set `ADVISOR_DISABLE_AI=1` (used in tests/E2E) or leave `GEMINI_API_KEY` empty — the app runs 100% deterministically at ₹0.
