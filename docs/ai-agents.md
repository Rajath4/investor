# How the AI Agents Work (and How Costs Stay Low)

Think of Maximum Delta like a small, disciplined investment team.

First, **4 local math engines** do all the boring number-crunching for free (₹0): syncing Groww, checking accounting health, calculating taxes, and filtering out weak stocks. Only *after* that do **6 Gemini AI roles** step in to read the facts, debate the bull and bear sides, and give you a clear recommendation.

Everything the AI does is saved and inspectable inside the **Decision Trail** tab.

---

## The Two 6-Step Pipelines

### When You Click `Review` (Portfolio Review)
```mermaid
flowchart LR
    S1["1. Sync & Tax Lots<br/>(math · ₹0)"] --> S2["2. Health & Chart Checks<br/>(math · ₹0)"]
    S2 --> S3["3. Memory Cache<br/>(math · ₹0)"]
    S3 --> S4["4. 3-Role Stock Debate<br/>(Gemini AI)"]
    S4 --> S5["5. Chief Advisor Wrap-Up<br/>(Gemini AI)"]
    S5 --> S6["6. After-Tax Switch Math<br/>(math · ₹0)"]
```

### When You Click `Scan Market` (Market Finder)
```mermaid
flowchart LR
    M1["1. Filter Nifty 500 + ETFs<br/>(math · ₹0)"] --> M2["2. Pick Momentum Shortlist<br/>(math · ₹0)"]
    M2 --> M3["3. Fetch Financials & News<br/>(free feeds)"]
    M3 --> M4["4. Rank & Check Hygiene<br/>(math · ₹0)"]
    M4 --> M5["5. 4-Role Discovery AI<br/>(Gemini AI)"]
    M5 --> M6["6. Swap Report & Caps<br/>(math · ₹0)"]
```

---

## Meet All 10 Roles

| # | Role | Uses AI? | How it runs | Job in plain English |
| --- | --- | --- | --- | --- |
| 1 | **Groww Portfolio & FIFO Engine** | No (₹0) | Local code | Reads your Groww holdings, cash, and orders, keeps exact FIFO tax lots, and keeps unlisted demat entries out of trading math. |
| 2 | **Quant, Reverse-DCF & Forensic Engine** | No (₹0) | Local NumPy | Scores every stock on 4 pillars, checks chart stage, figures out what growth is priced in, and flags accounting red flags. |
| 3 | **Materiality Cache** | No (₹0) | Local SQLite | Stops the app from paying to re-analyze a stock when nothing meaningful has changed. |
| 4 | **After-Tax Switch & LTCG Engine** | No (₹0) | Local code | Works out real after-tax profit of switching, deducts Groww fees, and protects lots close to turning LTCG. |
| 5 | **Filing & Catalyst Analyst** | Gemini AI | Bundled 3-role call | Spots what changed quarter over quarter and pulls out key catalysts from news and filings. |
| 6 | **Growth & Moat Analyst** | Gemini AI | Bundled 3-role call | Makes the strongest fair case *for* owning the business over 3 years. |
| 7 | **Devil's Advocate** | Gemini AI | Bundled 3-role call | Plays the skeptic: looks for permanent-loss traps, bear cases, and clear reasons to exit. |
| 8 | **Chief Investment Officer (CIO)** | Gemini AI | Own call | Steps back and looks at your whole portfolio (cash, holdings, challengers, macro news, and your skip notes) to write the final game plan. |
| 9 | **Market Discovery AI Strategist** | Gemini AI | Bundled 4-role call | Wears 4 hats at once (**Macro & Policy Strategist**, **Fundamental Screener**, **Risk & Trap Detector**, **Swap & Tax Strategist**) to vet the Market Finder shortlist. |
| 10 | **Portfolio Q&A Advisor** | Gemini AI | On-demand chat | Answers your questions in plain English after running exact tax/switch math for any stock you mention. |

> **Why bundle 3 or 4 roles into one Gemini call?** Because sending the same facts once instead of three or four separate times cuts waiting time and token cost by roughly two-thirds — while still forcing each role to give its own separate answer inside the JSON output.

---

## How Money Stays Low

1. **Default cheap model:** Uses `gemini-3.1-flash-lite` by default, which costs fractions of a paisa per call (or falls within free tiers).
2. **Smart memory (Materiality Cache):** Before calling Gemini on a stock, the app checks if you already have a valid review. It reuses the old review for **₹0** if **all** of these are true:
   - It's less than **14 days** old (changeable in Settings).
   - The stock hasn't moved by **8% or more** since last time.
   - No new filing or news arrived after the last review.
   - You didn't click **Fresh AI Analysis** yourself.
3. **Hard monthly spending cap:** Every single call records its token count and estimated USD/INR cost in the database. Once your monthly spend reaches your cap (default `$5.00`), the app refuses to spend more and runs purely on local math.

---

## Technical Details (Schemas, Thinking Mode & Fallbacks)

<details>
<summary><strong>Click to expand: Exact JSON schemas used by each Gemini call</strong></summary>

All calls go through `call_gemini_json()` in [committee.py](../maximum_delta/advisor/committee.py) using Google's `generateContent` REST endpoint with `responseMimeType: "application/json"`.

- **`StockCommittee` (`StockCommitteeSchema`):**
  - `thesis_status`: `"strong" | "watch" | "broken"`
  - `conviction`: `1.0` to `10.0`
  - `permanent_loss_risk`: `"low" | "medium" | "high"`
  - `bear_3y_cagr` (`-0.45..0.45`), `base_3y_cagr` (`-0.30..0.45`), `bull_3y_cagr` (`-0.15..0.65`)
  - `one_line_verdict`, `why_plain_english`, `narrative_delta_qoq`
  - `bull_case_points`, `bear_case_points`, `catalysts`, `thesis_breakers`, `cited_evidence_ids`, `agent_feedback` (`filing_extractor`, `growth_analyst`, `devils_advocate`).

- **`CIOPortfolioSynthesis` (`CIOPortfolioSynthesisSchema`):**
  - `market_posture`: `"Offensive Compounding" | "Selective High-Conviction" | "Tactical Cash & ETF Defense"`
  - `headline`, `executive_letter`, `portfolio_risks`, `stock_adjustments` (adjusted conviction & 3Y CAGR).

- **`FinderMemo` (4-role discovery call):**
  - `headline`, `summary`, `swap_verdict`, `macro_tailwinds`, `beneficiary_sectors`, `cautions`
  - `vetted_picks`: `ai_verdict` (`Top Buy`, `Strong Buy`, `Watch`, `Avoid Trap`), `ai_conviction`, `ai_thesis`, `key_risk`, `news_catalyst`.
  - Any stock tagged **`Avoid Trap`** is automatically blocked from Swap Report replacements.

- **`AdvisorChat` (`AdvisorChatResponseSchema`):**
  - Regex-matches tickers in your question and runs `compare_hold_vs_switch()` *before* calling Gemini.
  - Returns `answer_markdown`, `key_takeaways`, `follow_up_questions`, plus `simulations`, `model_used`, `requested_model`, `fallback_used`, `fallback_reason`, `thinking_level`, `mode`, and `cost_inr`.

</details>

### Model Choices & Thinking Levels

You can change defaults in **Settings** or override them for one single scan, chat question, or stock deep-dive:

| Tier | Models included | Best for | Rough cost |
| --- | --- | --- | --- |
| **Fast & Low-Cost** | `gemini-3.1-flash-lite` *(default)*, `gemini-flash-lite-latest`, `gemini-3.5-flash-lite` | Everyday reviews and quick questions | Free / very low |
| **Balanced Flash** | `gemini-3-flash-preview`, `gemini-3.5-flash`, `gemini-flash-latest`, `gemini-3.6..3.8-flash` | Stronger vetting when you want extra nuance | Low / paid API |
| **Deep Thinking / Pro** | `gemini-3.1-pro-preview`, `gemini-pro-latest`, `gemini-4-helium/carbon/hydrogen/neon/argon`, `deep-research-preview-*` | High-stakes double-checks | Paid API |

- **Thinking levels:** `off` (default, fastest & cheapest), `low`, `medium`, `high`.
  - Gemini 2.5 models get `thinkingBudget` (`1024 / 4096 / 12288`).
  - Gemini 3/4 models get `thinkingLevel` (`LOW / MEDIUM / HIGH`).
  - If a model rejects `thinkingConfig` with HTTP `400`, the app automatically retries the same model once without it.

### What Happens When a Model Fails? (No Silent Swaps)

If your chosen model returns `400`, `404`, `429` (quota limit), or `503`:
- **For a Deep/Pro model:** tries `preferred_model → gemini-3-flash-preview → gemini-3.1-flash-lite → gemini-flash-lite-latest`.
- **For a Flash/Lite model:** tries `preferred_model → gemini-3.1-flash-lite → gemini-flash-lite-latest`.
- **Always tells you:** The UI shows an amber **`Fallback used`** badge with the exact model requested, the model that actually answered, and the error reason.
- **No key / offline:** Set `ADVISOR_DISABLE_AI=1` (used in tests) or leave `GEMINI_API_KEY` blank — everything still works using local math for ₹0.
