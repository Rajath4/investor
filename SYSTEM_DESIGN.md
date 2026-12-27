# Maximum Delta — System Design

**Status:** target design (December 2026). This is the architecture to implement after the product audit in [FUTURE.md](FUTURE.md). **Mandate update:** maximize net after-tax return with a **10–30% drawdown budget**; this supersedes the earlier safety-first core-satellite design. It deliberately ignores current implementation limits. This document is design-only; implementation follows separately.

**Scope:** a local-first, single-user aggressive-growth investment operating system for Indian equities and ETFs, with a path to hosted multi-user operation. Long-only, cash-only, daily decision cadence. No custody, leverage, F&O or intraday by default.

**Design goal:** maximize net after-tax terminal wealth inside a 10–30% drawdown budget while keeping every decision reproducible, explainable, safe to execute and cheap to operate.

**Design at a glance:**

- Modular monolith with explicit decision, data, execution and platform boundaries.
- PostgreSQL as transactional truth; DuckDB/Parquet for point-in-time analytics.
- Deterministic tax, cost, risk and accounting core; ML and LLM only where evaluated.
- **Aggressive growth strategy:** 8–15 high-conviction positions, no required safe core, 10–30% drawdown budget.
- Independent risk kernel with a drawdown governor, paper broker and OMS before any live order.
- Eval lab, model registry and live-vs-backtest tracking as first-class systems.
- Local Docker now; hosted AWS path with auth, tenancy, backups and observability.
- No custody, leverage by default, derivatives or public advice.

---

## 1. Audit findings that drive this design

| Prior assumption | Audit decision |
| --- | --- |
| More agents/hunters create edge | Deterministic and ML first; LLM research is eval-gated and optional |
| Safety-first core-satellite | **Aggressive growth engine; no required safe core** |
| Concentration without a risk budget | 10–30% drawdown budget, concentration caps and a drawdown governor |
| Maximize gross return | Maximize **net after-tax** return; tax and costs are drags |
| Tax is a reporting/planning layer | Tax is an optimizer input and an execution gate, not a veto |
| Imported prices are sufficient | Point-in-time data platform with lineage and quality gates |
| Research desk is the product | Full investment OS: data → decision → risk → execution → reconciliation |
| Backtest is evidence | Evaluation lab with PIT, survivorship-free data, deflation and live tracking |
| Local app can become hosted later | Security, tenancy and observability are designed in now |
| Feature breadth is progress | Five core workflows first; breadth only after proof |

**Keep:** append-only ledger, decision journal, evidence provenance, fail-closed behavior, human policy control, local-first operation.
**Replace:** safety-first core-satellite, diffuse indexing, agent sprawl, coarse tax/cost estimates, weak evaluation, missing execution controls.

---

## 2. Goals, constraints and non-goals

### 2.1 Goals

1. Maximize net after-tax terminal wealth inside the mandate's 10–30% drawdown budget.
2. Make every portfolio decision traceable to data, rules and evidence.
3. Minimize all-in transaction costs and capital-gains tax without letting them veto a strong thesis.
4. Keep risk inside the drawdown budget with concentration, liquidity and ruin-risk controls.
5. Prove research out-of-sample before it can influence capital.
6. Execute safely with paper-first automation, a drawdown governor and a kill switch.
7. Run locally for near-zero cost; deploy to hosted infrastructure without redesign.
8. Keep the system understandable and auditable by its owner.

### 2.2 Constraints

- Indian retail context: NSE/BSE equities and ETFs, INR, broker APIs, Indian capital-gains rules.
- Single user now; multi-tenant later.
- Daily or event-driven cadence, not real-time HFT.
- Read-only Groww integration initially; execution adapters later.
- No custody of funds or securities.
- LLM and data-provider costs must be bounded per decision.
- Personal tool, not investment advice.

### 2.3 Non-goals

- Guaranteed returns, public tips, social trading, copy trading.
- Leverage, derivatives, short selling, intraday or HFT in this version; only a separate mandate could add them.
- Tax evasion or aggressive positions without economic substance.
- Unlicensed scraping or redistribution of market data.
- Multi-user hosting before authentication, tenancy and restore drills exist.

### 2.4 Non-functional requirements

| Area | Target |
| --- | --- |
| Reproducibility | Same inputs, code version, data as-of and config → same decision |
| Data freshness | Prices ≤ 1 trading day; corporate actions ≤ 24h; filings/events per source SLA |
| Decision latency | Daily batch completes in < 30 min; on-demand research < 5 min |
| Availability | Local best-effort; hosted 99.5% for API, scheduled jobs monitored |
| Recovery | Hosted RPO ≤ 24h, RTO ≤ 4h; restore drills quarterly |
| Cost | Measurable cost per decision; AI budget capped per day/month |
| Security | Least privilege, secrets never in code/logs, full audit trail |
| Testability | Core accounting/tax/risk fully deterministic and unit/property tested |

---

## 3. Design principles

1. **Maximum net after-tax return is the objective.** Gross return and Sharpe ratios are diagnostics.
2. **No safe core.** Capital goes where expected after-tax return is highest; cash is tactical.
3. **Drawdown is the price of return.** Budget 10–30%, default 25%; avoid ruin, not volatility.
4. **Concentrate with evidence.** 8–15 high-conviction positions; size by conviction, liquidity and loss-at-risk.
5. **Calculated risk, not recklessness.** Hard caps and a drawdown governor; no leverage by default.
6. **One source of truth.** The append-only ledger and versioned data store own state; caches are disposable.
7. **Point-in-time or it did not happen.** Every feature and backtest queries an as-of view.
8. **Deterministic core, probabilistic edges.** Accounting, tax, risk and order state are exact; ML/LLM outputs carry uncertainty and expiry.
9. **Fail closed.** Missing data, failed reconciliation or policy ambiguity blocks new orders.
10. **Separate research from execution.** Research can propose; only the risk kernel and policy engine can approve orders.
11. **Policy as code.** Mandate, drawdown budget, risk limits, autonomy level and tax rules are versioned, testable objects.
12. **Prefer boring architecture.** A modular monolith with clear boundaries beats premature microservices.
13. **Local-first, hosted-ready.** No cloud-only dependency; storage and identity abstractions allow either deployment.
14. **Measure everything that matters.** Outcomes, drawdowns, costs, taxes, slippage, calibration and incidents.
15. **Human authority is explicit.** Policy changes, autonomy promotion and exceptional actions require a recorded human decision.

---

## 4. Logical architecture

```mermaid
flowchart TB
    UX["Web / CLI / Notifications"] --> API["API & Auth"]
    API --> MANDATE["Mandate & Policy"]
    API --> DECISION["Decision Service"]
    API --> PORT["Portfolio & Ledger"]
    API --> REPORT["Reporting & Attribution"]
    API --> REVIEW["Approval & Journal"]

    DECISION --> STRAT["Strategy & Risk Budget"]
    DECISION --> RESEARCH["Research Platform"]
    DECISION --> OPT["Portfolio Optimizer"]
    DECISION --> TAX["Tax Engine"]
    OPT --> RISK["Risk Kernel"]
    RISK --> APPROVE["Approval / Autonomy Policy"]
    APPROVE --> OMS["OMS"]
    OMS --> BROKER["Execution Gateway / Adapters"]
    BROKER --> RECON["Reconciliation"]

    RESEARCH --> DATA["Data Platform"]
    STRAT --> DATA
    OPT --> DATA
    TAX --> DATA
    PORT --> DATA
    REPORT --> DATA
    RECON --> PORT

    DATA --> PIT[("PIT Store")]
    DATA --> LAKE[("DuckDB / Parquet")]
    DATA --> DOCS[("Documents & Vectors")]
    PORT --> PG[("PostgreSQL Truth")]
    OMS --> PG
    RISK --> PG
    TAX --> PG
    RESEARCH --> PG

    JOBS["Worker & Scheduler"] --> DATA
    JOBS --> RESEARCH
    JOBS --> RECON
    JOBS --> REPORT
    OBS["Observability & Audit"] -.-> API
    OBS -.-> JOBS
    OBS -.-> OMS
```

### 4.1 Planes

| Plane | Responsibility | Components |
| --- | --- | --- |
| **Experience** | User control and understanding | Web, CLI, daily brief, alerts, review UI |
| **Decision** | What to hold and why | Mandate, strategy, research, expected returns, optimizer, tax, approval |
| **Data** | Trustworthy inputs | Ingestion, security master, PIT store, quality, features, evidence |
| **Execution** | Safe implementation | Risk kernel, policy engine, OMS, broker adapters, reconciliation, TCA |
| **Platform** | Run and govern | Jobs, ledger, identity, secrets, observability, backups, cost controls |

---

## 5. Component catalog

| Component | Responsibility | Key interfaces |
| --- | --- | --- |
| **Web / CLI** | Mandate setup, review, what-if, reports, approvals | REST/JSON, server-rendered UI |
| **API gateway** | Authn/z, validation, idempotency, rate limits, API versioning | Versioned REST; command/query split |
| **Identity & tenancy** | Local single-user; hosted OIDC, MFA, RBAC, tenant isolation | Session/token; policy checks |
| **Mandate & policy** | Versioned goals, return target, 10–30% drawdown budget, concentration/liquidity limits, tax, autonomy level | `PolicyVersion` objects; signed approvals |
| **Ledger** | Append-only cash, positions, lots, orders, fills, corporate actions | Events + derived balances; idempotent posting |
| **Data ingestion** | Pull/push market, broker, filing and macro data; raw archive | Adapter jobs; source registry |
| **Security master** | Instrument identity, listings, delistings, index membership, corporate actions | `Instrument`, `Listing`, `UniverseSnapshot` |
| **PIT store** | As-of queries for prices, fundamentals, ownership, events, documents | `as_of` API; revision history |
| **Data quality** | Freshness, completeness, schema, outlier and cross-source checks | Quality reports; blocking flags |
| **Feature platform** | Versioned factors, signals and labels; training/serving parity | Feature definitions; dataset snapshots |
| **Research workbench** | Screens, evidence, theses, catalysts, Bull/Bear, review | Research APIs; evidence schema |
| **AI model gateway** | Tiered routing, budgets, caching, retries, logging, local fallback | OpenAI-compatible gateway; cost ledger |
| **Agent orchestrator** | Deterministic DAG of research steps with bounded tools | Job graph; evidence contract |
| **Model registry & eval lab** | Model/prompt versions, experiments, golden sets, gates | Registry; eval reports |
| **Strategy & risk budget** | Aggressive allocation, growth sleeves, theme/sector limits, drawdown governor | `TargetAllocation`; `DrawdownState`; scenario results |
| **Risk models** | Factor covariance, exposures, volatility, CVaR, drawdown and ruin risk, stress | `RiskModelSnapshot`; stress sets |
| **Portfolio optimizer** | Max-return, multi-period, tax/cost-aware target weights subject to drawdown/vol/CVaR and concentration limits | `OptimizationRequest/Result`; explanation |
| **Tax engine** | Lot-level cost basis, capital gains, set-off, harvest, summaries | `TaxLot`, `TaxEstimate`, `AnnualTaxSummary` |
| **Decision service** | Combines signals into proposals; records rationale and alternatives | `Decision`, `TradeProposal` |
| **Approval & journal** | Human approval, overrides, "why not", decision record | Immutable journal entries |
| **Risk kernel** | Deterministic pre-trade checks, drawdown governor and portfolio guardrails | `RiskDecision` (allow/resize/block/de-risk/require_approval) |
| **Policy/autonomy engine** | Maps decisions to autonomy level and approval requirements | `AutonomyPolicy` |
| **OMS** | Order lifecycle, idempotency, state machine, amend/cancel | `Order` events; broker-neutral |
| **Execution gateway** | Broker adapters, paper broker, order routing, status normalization | `BrokerAdapter` interface |
| **TCA** | Decision-price, arrival, VWAP and slippage analysis | `ExecutionReport` |
| **Reconciliation** | Cash, holdings, orders, corporate actions vs broker/ledger | Break records; block-new-orders flag |
| **Monitoring & alerts** | Data, drawdown, risk, thesis, tax, execution and ops alerts | Alert rules; notification channels |
| **Reporting & attribution** | After-tax CAGR/terminal wealth, drawdown vs budget, tax alpha, cost drag, factor/decision attribution | Report API; exports |
| **Job orchestrator** | Scheduled/queued jobs, retries, dead-letter, idempotency | Job table now; SQS/Redis later |
| **Observability & audit** | Logs, metrics, traces, audit events, data lineage | OpenTelemetry; append-only audit log |
| **Admin & cost** | Data licenses, AI spend, budgets, retention, feature flags | Admin API |

---

## 6. Data platform

Data quality is the primary moat. The system must be able to answer: **"What did we know, when did we know it, and where did it come from?"**

### 6.1 Sources

| Domain | Examples | Cadence | Critical fields |
| --- | --- | --- | --- |
| Prices & volumes | NSE/BSE EOD, adjusted and unadjusted | Daily | OHLCV, delivery, trades |
| Corporate actions | Splits, bonuses, dividends, rights, mergers, delistings | Event/daily | Ex-date, record date, ratio, adjustment factor |
| Fundamentals | Quarterly results, annual reports, ratios, estimate revisions, earnings surprises | As filed / daily | Period, consolidated/standalone, currency, units, revision date |
| Ownership | Promoter, FII/DII, insider, bulk/block deals | Daily/periodic | Holder, change, date |
| Events | Announcements, earnings calendar, index changes, M&A | Intraday/daily | Event type, timestamp, source |
| Documents | Filings, transcripts, presentations, news | As published | URL, hash, published_at, language |
| Macro | Rates, inflation, currency, commodity, index levels | Daily | Series, vintage, source |
| Benchmarks | Nifty 50/500 TRI, Nifty Midcap 150, debt, gold | Daily | TRI, constituents, weights |
| Broker | Orders, trades, holdings, cash, charges | Sync/event | Broker IDs, status, charges |
| Reference | Trading calendar, holidays, tick sizes, STT/charge schedules | Versioned | Effective dates |

### 6.2 Point-in-time contract

Every fact carries:

- `source_id`, `source_record_id`, `source_hash`
- `published_at` (when the world could know)
- `effective_at` (what period/date the fact describes)
- `ingested_at`, `valid_from`, `superseded_at`, `revision`
- `quality_status` (`trusted`, `provisional`, `suspect`, `blocked`)

Rules:

1. Research and backtests query **as of decision time** and may not see later publications or revisions.
2. Corrections create a new revision; history is never mutated in place.
3. Corporate actions are applied through versioned adjustment factors; raw prices remain available.
4. Fundamental periods are keyed by fiscal period and filing vintage, not ingestion date.
5. A source that fails freshness or cross-checks blocks dependent decisions, not just alerts.

### 6.3 Universe and security master

- Instruments, listings, ISINs, exchange symbols and tick sizes.
- Index membership snapshots with effective dates.
- Delistings and suspensions with terminal returns.
- Survivorship-bias-free universe for all evaluation.
- Liquidity tiers (ADV, impact, free float) used by sizing and the risk kernel.
- Entity resolution across broker, exchange and filing identifiers.

### 6.4 Data quality gates

| Check | Example | Action |
| --- | --- | --- |
| Freshness | Last price older than the trading calendar allows | Block trading decisions |
| Completeness | Missing corporate action or benchmark row | Block affected universe |
| Schema | Type/unit/currency violation | Reject batch, alert |
| Outliers | Impossible price jump without corporate action | Flag and quarantine |
| Cross-source | Broker holdings ≠ ledger holdings | Block new orders |
| Referential | Unknown ISIN or symbol mapping | Quarantine instrument |
| Revision | Late restatement of fundamentals | New vintage only |

### 6.5 Storage

| Store | Use | Notes |
| --- | --- | --- |
| **PostgreSQL** | Ledger, orders, lots, tax, policies, decisions, research metadata, jobs, users, audit | Transactional truth |
| **DuckDB / Parquet** | Prices, features, backtests, analytics, large scans | Local-columnar; portable to S3/Iceberg |
| **Object store** | Raw filings, PDFs, snapshots, exports, backups | Content-addressed, immutable |
| **Vector store** | Document chunks and evidence embeddings | Pgvector locally; managed later |
| **Cache** | API responses, model outputs, computed reports | Always invalidatable; never truth |

### 6.6 Core data model families

`instrument`, `listing`, `universe_snapshot`, `price_bar`, `corporate_action`, `fundamental_period`, `ownership_snapshot`, `event`, `document`, `document_chunk`, `evidence`, `feature_definition`, `feature_value`, `model_version`, `estimate`, `mandate`, `policy_version`, `target_allocation`, `decision`, `trade_proposal`, `order`, `fill`, `tax_lot`, `ledger_entry`, `cash_balance`, `position`, `reconciliation_break`, `tax_estimate`, `annual_tax_summary`, `research_thesis`, `catalyst`, `alert`, `job`, `audit_event`, `eval_run`.

---

## 7. Research and AI platform

### 7.1 Layer cake

| Layer | What it does | Trust model |
| --- | --- | --- |
| **Deterministic** | Features, accounting, tax, risk, optimization, order state | Exact; fully tested |
| **Statistical/ML** | Calibration, ranking, regime and factor models | Versioned; OOS evaluated; uncertainty reported |
| **LLM** | Extract, summarize, compare, challenge, explain | Citations required; schema-validated; never executes |
| **Human** | Set policy, approve research/trades, override with reason | Accountable authority |

### 7.2 Research pipeline

```text
Universe & data refresh
  → deterministic screens and features
    → candidate generation (growth / momentum / earnings acceleration / event / evidence)
      → evidence retrieval (filings, results, estimates, ownership, news)
        → specialist analysis (business, growth, financials, momentum, risks, events, ownership)
          → Bull vs Bear
            → thesis proposal with upside, catalysts and falsifiers
              → human review
                → strategy/optimizer input (bounded weight)
```

- The DAG is fixed and inspectable; no agent can spawn unbounded loops.
- Each step has typed inputs/outputs, token/time budgets and a failure policy.
- Research tools are **read-only**. No broker, filesystem or policy-mutation tools in the agent runtime.
- A thesis expires or is re-reviewed on catalyst completion, thesis break or data revision.
- Research output is an **input with uncertainty**, never an order.

### 7.3 Evidence contract

```text
evidence_id, instrument_id, source_type, source_url,
published_at, retrieved_at, quote_or_span, content_hash,
reliability_tier, entity_match_confidence, extraction_version
```

Rules: every material claim points to evidence; missing evidence lowers confidence; numeric claims are cross-checked against structured data; user-uploaded or web content is untrusted input.

### 7.4 Retrieval and model gateway

- Hybrid retrieval: BM25 + embeddings, rerank, diversity, date filters.
- Citation entailment: a claim is accepted only if the cited span supports it.
- Prompt-injection defenses: instruction isolation, tool allowlists, content sanitization, output schema validation.
- Model gateway: task tiers, cost/latency budgets, caching, retries, provider fallback, local model option, full usage ledger.
- No provider may train on user data without explicit configuration; redact secrets and account data.

### 7.5 Model registry and evaluation

- Version datasets, features, code, prompts, hyperparameters and artifacts.
- Golden sets for extraction, citation, numeric consistency, reasoning and refusal.
- Metrics: accuracy, calibration, citation precision/recall, entailment rate, hallucination rate, cost/latency.
- Release gates: no model or prompt reaches production without passing eval thresholds and a canary period.
- Every AI-generated input to a decision records model/prompt version and evidence set.

---

## 8. Strategy and portfolio construction

### 8.1 Mandate

A versioned object containing: return objective, **10–30% portfolio drawdown budget from peak** (default 25%, hard ceiling 30%), horizon, risk tolerance, liquidity needs, tax profile, allowed assets/instruments, concentration/theme/sector caps, turnover and autonomy policy, benchmark (Nifty 500 TRI; Nifty Midcap 150 risk reference) and review cadence.

### 8.2 Aggressive allocation

- **Equity 80–100%; tactical cash 0–20%.** There is no required low-cost core and no permanent defensive allocation.
- **Sleeves (targets sum to 100% of portfolio):** high-growth leaders 55% (band 40–65%); emerging/mid/small caps 30% (band 25–40%); event and special situations 10% (band 0–15%); tactical cash 5% (band 0–15%).
- **Portfolio shape:** 8–15 high-conviction positions; typical position 5–15%; conviction tiers of roughly 12–15%, 7–10% and 3–5%; single-name cap 15%; sector cap 35%; theme cap 40%; small-cap cap 40%.
- **Liquidity:** orders ≤10% of average daily volume; staged entries/exits for illiquid names; liquidity tiers enforced before sizing.
- **No leverage or F&O by default.** They require a separate mandate, ruin-risk model and explicit approval.
- Rebalancing is thesis-, momentum- and risk-driven; tax-aware but not tax-dominated.

### 8.3 Expected returns and risk

- Views from growth, momentum, quality, earnings acceleration, estimate revisions, catalysts, valuation and validated ML.
- Combine views with explicit uncertainty; rank by expected after-tax return rather than shrinking every idea toward a conservative prior.
- Risk model: factor exposures, covariance, beta, volatility, CVaR, drawdown and ruin risk, with regime and stress conditioning.
- Target annualized volatility 25–30%; max drawdown budget 30%; concentration and liquidity caps bind before the budget is tested.
- Stress set: market crash, high-beta/small-cap unwind, rate shock, liquidity freeze, sector/theme shock, currency shock, election/policy shock.

### 8.4 Drawdown governor

| Drawdown from peak | System behavior |
| --- | --- |
| 0–10% | Normal operation |
| 10–20% | Review theses and liquidity; no automatic de-risking |
| 20–30% | Reduce gross exposure 25–50%; block low-conviction adds; tighten new-position sizes |
| >30% | Mandatory de-risk, freeze new risk, human review and written restart plan |

The governor is deterministic and independent of research. It protects terminal wealth from a temporary drawdown becoming a permanent loss; it does not turn the portfolio into a safe core. The budget is a control target, not a guarantee: gaps and correlation spikes can overshoot it.

### 8.5 Optimizer

Objective:

```text
maximize   μᵀw − TC(Δw) − Tax(Δw) − τ‖Δw‖₁
subject to 1ᵀw = 1, 0 ≤ w,
           drawdown / volatility / CVaR budget,
           position, sector, theme, small-cap and liquidity caps,
           cash range, turnover/tax budget,
           integer shares after rounding
```

- **Return-first, risk-budgeted:** risk enters as a hard budget and a penalty only beyond the budget, not as blanket risk aversion that forces a safe core.
- **Multi-period:** consider the holding-period/tax trade-off, not only one-step expected return.
- **Lot-level:** estimate tax by lot and holding period; recheck exact FIFO tax after rounding.
- **Uncertainty-aware:** if the expected edge is inside the uncertainty band, hold; high uncertainty reduces size, not ambition.
- **Explainable:** every result carries binding constraints, cost/tax breakdown, drawdown impact and a "do nothing" comparison.
- **Fail-safe:** if the optimizer is infeasible or violates policy, output **hold or de-risk**, never a default safe core.

### 8.6 Decision output

A `TradeProposal` contains instrument, side, quantity, limit band, expected post-tax edge, all-in costs, tax estimate, risk and drawdown impact, evidence IDs, confidence and an expiration. The decision journal records why alternatives were rejected.

---

## 9. Tax engine

### 9.1 Scope

Indian capital gains for listed equity, equity ETFs, debt and other allowed instruments; dividends; corporate actions; loss set-off and carry-forward; advance-tax context. Outputs are estimates and a CA export, not a tax return or advice.

### 9.2 Cost and tax model

| Item | Treatment |
| --- | --- |
| Brokerage, exchange, SEBI, GST | Per-side transaction cost |
| STT | Per-side, instrument-specific |
| Stamp duty | Buy-side sunk cost |
| DP charge | Sell-side |
| Slippage / bid-ask / impact | Per-side execution estimate |
| Cost basis | Purchase price plus buy-side costs |
| Sale proceeds | Net of sell-side costs and taxes |
| Holding period | Lot acquisition date to sale date |
| STCG / LTCG | Instrument- and regime-specific rates |
| Exemption / set-off / carry-forward | Applied in the annual summary |
| Surcharge / cess | Applied to eligible tax |
| Advance tax | Estimated liability context; not auto-paid |

### 9.3 Tax lots and selling

- Lots are created on buys and reduced on sells using FIFO by default (configurable only with explicit policy).
- Corporate actions adjust quantity, cost basis and acquisition date per applicable rules.
- Every sell compares STCG now vs potential LTCG later, including the risk of waiting, but tax is a **drag, not a veto**: a deteriorating high-growth thesis can be sold even if tax is due.
- Loss harvesting is allowed only if the replacement preserves portfolio intent and improves after-tax expected return; it is not a standalone optimizer.
- The optimizer uses estimated tax; the pre-trade gate recomputes exact tax on the proposed lots.
- A failed recheck turns the trade into **hold**.

### 9.4 Annual summary and tax alpha

- Per-year realized/unrealized gains, exemption, set-off, carry-forward and estimated liability.
- Export for a chartered accountant with lot-level audit trail.
- **Tax alpha** = net result vs a naive baseline (e.g., FIFO selling without tax-aware sequencing).
- Versioned rule sets with effective dates; all tax outputs state assumptions and rule versions.

### 9.5 Integration

Tax is not a separate planner. It is called by the optimizer before a proposal and by the risk kernel before submission. Research and reporting may query it read-only. The optimizer minimizes tax drag subject to expected return, not the reverse.

---

## 10. Execution, risk and control

### 10.1 Order lifecycle

```text
proposed → approved → risk-checked → submitted → acknowledged
  → partially_filled → filled | cancelled | rejected
    → reconciled → journaled
```

Every transition is an immutable event with an idempotency key, timestamp and actor. Re-submission of the same key returns the original result.

### 10.2 Risk kernel

Pre-trade checks (deterministic, fail-closed):

- Mandate and autonomy policy allow the instrument, side, size and time.
- Data is fresh; instrument is tradable; market is open.
- Cash and holdings are sufficient and reconciled.
- Position, sector, theme, factor, small-cap and liquidity caps hold.
- Turnover, drawdown, volatility/CVaR, loss and tax budgets hold.
- The drawdown governor permits the current risk level; above 20% drawdown, adds are blocked or resized.
- Order is within price bands and participation limits.
- No duplicate order; no active kill switch; no unresolved reconciliation break.
- Expected post-tax return still clears all-in costs after sizing and rounding.
- No leverage, derivative or unapproved instrument exposure is introduced.

Output: `allow`, `resize`, `block`, `de-risk` or `require_approval`, with reasons and a complete cost/tax/risk/drawdown snapshot.

### 10.3 Autonomy policy

| Level | Execution permission | Requirement |
| --- | --- | --- |
| L0 | None | Research only |
| L1 | None | Human approves and executes |
| L2 | Approved orders only | Paper + drawdown drills passed |
| L3 | Pre-approved policy + drawdown governor | 90-day paper/shadow + gates |
| L4 | Multi-account policy | Security, tenancy and restore drills |

Demotion is automatic on a reconciliation break, stale-data execution, policy breach, unexplained order, drawdown beyond 30%, loss limit or security incident.

### 10.4 Broker abstraction

- Normalized `BrokerAdapter`: auth, funds, holdings, positions, orders, trades, charges, corporate actions.
- **Paper broker** implements the same interface with realistic fills, costs, taxes, latency and rejects.
- Groww read-only first; any execution adapter is added only after paper parity and legal/terms review.
- Order placement defaults to limit orders with price bands; market orders require explicit policy.
- Rate limits, retries and circuit breakers are adapter responsibilities.

### 10.5 Reconciliation and TCA

- Reconcile cash, holdings, lots, orders, fills and charges against the broker after every sync and at day end.
- Corporate actions are applied to the ledger and tax lots, then confirmed.
- Any unexplained break blocks new orders and raises a high-severity alert.
- TCA compares decision price, arrival price, VWAP, filled price and total costs; results feed execution policy and evaluations.

---

## 11. Evaluation and model governance

### 11.1 Backtest integrity

- Point-in-time data, survivorship-free universe, delistings and corporate actions.
- Realistic costs, taxes, lot rounding, liquidity and participation.
- No future information in features, universe, fundamentals or benchmark membership.
- Walk-forward with purged/embargoed cross-validation; hyperparameters selected inside each fold.
- Primary metrics: post-tax CAGR/terminal wealth and maximum drawdown vs the 10–30% budget; deflated Sharpe and PBO guard against overfitting.
- Report turnover, capacity, concentration, liquidity and sensitivity; regime and stress breakdowns, not one aggregate number.
- Test the drawdown governor explicitly: does it reduce ruin risk without cutting the recovery short?
- A backtest is a **hypothesis**, not evidence.

### 11.2 Promotion ladder

```text
idea → OOS backtest → paper trading → shadow live → supervised small capital → scaled policy
```

Gates at each step: pre-registered return and drawdown metrics, data quality, cost/tax realism, drawdown-budget adherence, operational readiness and a recorded human approval. Live-vs-backtest decay is monitored continuously.

### 11.3 AI evaluation

- Golden sets for extraction, citations, numeric consistency, thesis quality and refusal.
- Citation precision/recall and entailment; hallucination and contradiction rates.
- Calibration of probabilistic claims; red-team prompt injection and data exfiltration.
- Cost and latency per task; regression tests on prompt/model changes.

### 11.4 Attribution

- After-tax CAGR/terminal wealth vs Nifty 500 TRI, with the Nifty Midcap 150 as risk reference.
- Drawdown attribution, volatility/beta, allocation, selection, theme/factor, tax and cost attribution.
- Decision attribution: which research, signal or rule added or destroyed value.
- Execution attribution: slippage vs decision and arrival.

---

## 12. Platform engineering and deployment

### 12.1 Logical runtime

| Service | Responsibility |
| --- | --- |
| `web` | Next.js UI and server-side API proxy |
| `api` | FastAPI commands/queries, auth, orchestration entrypoints |
| `worker` | Data ingestion, research, evaluation, reporting, reconciliation jobs |
| `scheduler` | Cron/trading-calendar jobs, retries, dead-letter handling |
| `postgres` | Transactional truth |
| `analytics` | DuckDB/Parquet volume or service for large scans |
| `vector` | Pgvector locally; managed vector store later |
| `ollama` (optional) | Local model fallback for privacy/cost |

### 12.2 Local-first

- Docker Compose stack bound to loopback by default; no public exposure.
- One-command bootstrap, healthchecks, migrations, seeded demo mode and backup/restore scripts.
- Local LLM optional; cloud models only with explicit keys and budgets.
- Data and ledger volumes are persistent and backed up.

### 12.3 Hosted path (AWS reference)

- VPC with public ALB/WAF and private app/data subnets.
- ECS/Fargate or EC2 for `web`, `api`, `worker`, `scheduler`; RDS PostgreSQL; S3 for objects/backups; SQS for jobs; Secrets Manager; CloudWatch + OpenTelemetry.
- No public database; least-privilege IAM; encryption in transit and at rest.
- Scheduled snapshots, point-in-time recovery and quarterly restore drills.
- Cost guardrails: budgets, scale-to-zero workers, retention policies and per-tenant AI quotas.

### 12.4 Jobs and reliability

- Durable job records with idempotency keys, retries, exponential backoff and dead-letter queue.
- Trading-calendar-aware scheduling; no order jobs on holidays or outside market hours.
- Exactly-once effects via idempotent ledger posting and order submission.
- Health endpoints, readiness/liveness, dependency checks and graceful degradation.
- Audit log for every state change, approval, override and admin action.

### 12.5 Observability

- Structured logs with correlation IDs; metrics for data freshness, job success, decision latency, AI cost, order rejects, slippage, drawdown, CVaR, concentration and reconciliation breaks.
- Traces across API → decision → optimizer → risk → OMS.
- Dashboards for portfolio, drawdown, risk, tax and operations.
- Alert routing with severity and runbooks.

---

## 13. Security, privacy and compliance

### 13.1 Threat model

| Threat | Control |
| --- | --- |
| Account takeover | Strong auth, MFA hosted, session expiry, rate limits |
| Secret leakage | Secrets manager, redaction, no keys in logs/repos |
| Prompt injection | Untrusted-content isolation, tool allowlists, schema validation |
| Malicious document | Sandboxed parsing, size/type limits, no code execution |
| Broker/API abuse | Least-privilege tokens, IP allowlists, order limits, kill switch |
| Data exfiltration | Encryption, tenant isolation, audit logs, egress controls |
| Supply chain | Lockfiles, pinned images, dependency scanning, signed releases |
| Insider/local device | Disk encryption, OS updates, local-only defaults |
| Model-provider logging | Redaction, provider data settings, local fallback |

### 13.2 Identity and tenancy (hosted)

- OIDC + MFA; RBAC (`owner`, `viewer`, `advisor`, `operator`).
- Tenant-scoped rows and object prefixes; no cross-tenant queries.
- Per-tenant encryption keys or envelope encryption where feasible.
- Separate broker credentials per account; read-only by default.
- Impersonation/support access is time-bound and audited.

### 13.3 Compliance

- Personal tool, not investment advice; clear disclaimers and no guaranteed-return claims.
- Broker API terms and SEBI retail-algo obligations respected; no unauthorized order flooding.
- Licensed market/fundamental data only; honor redistribution restrictions.
- DPDP Act obligations for personal data; retention and deletion policy.
- Tax outputs are estimates reviewed with a CA; versioned rules and assumptions.
- No custody, no pooling of client funds, no public solicitation.

---

## 14. API and event contracts

### 14.1 API style

- Versioned REST (`/v1/...`), command/query separation, JSON schema validation.
- Idempotency keys on all mutating endpoints.
- Cursor pagination; explicit `as_of` for research and reporting queries.
- Errors: stable code, human message, machine details, correlation ID.
- Long-running work returns a job ID; clients poll or subscribe.

### 14.2 Event envelope

```json
{
  "event_id": "uuid",
  "type": "order.filled",
  "version": 1,
  "occurred_at": "2026-01-01T10:00:00+05:30",
  "aggregate_type": "order",
  "aggregate_id": "uuid",
  "causation_id": "uuid",
  "correlation_id": "uuid",
  "payload": {},
  "payload_hash": "sha256"
}
```

Critical events: `data.quality_failed`, `decision.proposed`, `decision.approved`, `order.submitted`, `order.filled`, `ledger.posted`, `reconciliation.break`, `tax.estimate_updated`, `autonomy.demoted`, `kill_switch.engaged`.

### 14.3 Important schemas

- **Evidence:** source, quote, timestamps, hash, reliability, extraction version.
- **TradeProposal:** instrument, side, quantity, limit band, all-in cost, tax estimate, expected post-tax edge, drawdown/volatility impact, uncertainty, evidence IDs, expiry.
- **RiskDecision:** allow/resize/block/de-risk/require_approval, reasons, binding limits, drawdown state, snapshot.
- **Order:** client order ID, broker order ID, state, filled quantity, average price, charges, timestamps.
- **Decision:** inputs, alternatives, chosen action, rationale, drawdown impact, policy/data/model versions, approver.

---

## 15. Testing strategy

| Layer | What is tested | Gate |
| --- | --- | --- |
| Unit | Tax, costs, lots, rounding, risk limits, drawdown governor, optimizer constraints | 100% critical-path coverage |
| Property | Ledger invariants, cash/position conservation, idempotency, risk-budget conservation | No invariant violations |
| Integration | Data ingestion → features → decision → risk → paper order | End-to-end green |
| Contract | Broker adapters, data providers, API schemas | Compatible versions only |
| Data quality | Freshness, corporate actions, survivorship, cross-source | Blocks on failure |
| Backtest integrity | Lookahead, survivorship, costs, taxes, concentration, drawdown, statistical deflation | Reviewer sign-off |
| Drawdown drills | 10%, 20%, 30% drawdown, de-risk, restart, recovery | Drill plan passed |
| Model/AI evals | Golden sets, citations, calibration, injection, cost | Thresholds + canary |
| Security | Authz, tenant isolation, secret handling, injection | No high findings |
| Chaos/DR | Provider outage, job retry, restore, kill switch | Drills passed |
| UI/E2E | Mandate, review, approval, what-if, reports | Critical journeys pass |

CI gates: lint, types, unit, integration, migration check, dependency scan, container build, smoke test. Releases are versioned with migration and rollback plans.

---

## 16. Build sequence

| Phase | Engineering deliverables | Exit criteria |
| --- | --- | --- |
| **0 — Truth** | Ledger/reconciliation, PIT market data, corporate actions, tax/cost gate, decision journal, eval harness, local Docker | Daily use; zero unexplained breaks |
| **1 — Aggressive growth engine** | Security master, PIT fundamentals/estimates/ownership/events, growth/momentum/event research, risk models, drawdown governor, high-conviction optimizer, model registry, AI evals | OOS post-tax return beats Nifty 500; drawdown inside 10–30%; data SLOs met |
| **2 — Paper execution** | Risk kernel, policy engine, paper broker, OMS, TCA, reconciliation, monitoring, drawdown drills | 90-day paper/shadow; drills passed |
| **3 — Supervised live** | Broker execution adapter, approvals, small-capital policy, tax summary, attribution | Net CAGR and drawdown tracked; zero incidents |
| **4 — Hosted** | OIDC/tenancy, secrets, observability, backups/DR, multi-broker/multi-asset | Security review; restore drill |

Build order is intentional: **truth → data → strategy → paper → live → scale**. Do not add research breadth before data and evaluation are trustworthy.

---

## 17. Architecture decisions

| ID | Decision | Rationale |
| --- | --- | --- |
| ADR-001 | Modular monolith first | Lowest operational cost; clear modules can split later |
| ADR-002 | Postgres as transactional truth; DuckDB/Parquet for analytics | ACID for money; cheap columnar scans for research |
| ADR-003 | Append-only ledger + derived state | Auditability and reproducibility |
| ADR-004 | Point-in-time data contract | Prevents lookahead and revision leakage |
| ADR-005 | Aggressive growth with no required safe core | The mandate is maximum return with a 10–30% drawdown tolerance |
| ADR-006 | Tax and costs inside the optimizer, not as vetoes | Gross-return optimization is misleading; tax should not trap capital in a broken thesis |
| ADR-007 | Deterministic risk kernel independent of research | No model can bypass policy |
| ADR-008 | Paper broker before live adapters | Proves execution and reconciliation safely |
| ADR-009 | LLM is eval-gated and read-only | Controls hallucination, cost and execution risk |
| ADR-010 | Human policy and autonomy ladder | Automation must be earned and revocable |
| ADR-011 | Local-first with hosted abstractions | Near-zero cost now; no redesign later |
| ADR-012 | Versioned rules, models and prompts | Reproducible decisions and safe rollback |
| ADR-013 | No custody; no leverage by default | Avoids ruin and regulatory risk; leverage needs a separate mandate |
| ADR-014 | Nifty 500 benchmark with Midcap 150 risk reference | Matches an aggressive equity mandate and prevents self-deception |
| ADR-015 | Drawdown governor | A 10–30% tolerance is not unlimited; de-risk beyond budget |

---

## 18. Open questions

1. Which licensed data providers give the best point-in-time fundamentals, corporate actions and ownership at acceptable cost?
2. Which broker offers a stable, permitted execution/API path for retail automation in India?
3. What are the exact SEBI/broker requirements for retail algo execution, and does the design satisfy them?
4. What is the minimum evaluation history (regimes, trades) before any live capital?
5. Which high-growth segments beyond large/mid/small equity are worth the data, liquidity and tax complexity?
6. How much local LLM capability is sufficient to avoid cloud data exposure?
7. What is the target hosting residency and cost envelope for a hosted version?
8. How should tax rules be validated and signed off each financial year?
9. What exact 20–30% drawdown rules avoid procyclical selling while still preventing ruin?
10. Which single workflow delivers the most user value first: aggressive growth engine or research workbench?
11. Should leverage or F&O ever be allowed under a separate mandate, and what ruin-risk proof would be required?

---

## Appendix A — Mapping to today's repo (non-binding)

| Today | Target treatment |
| --- | --- |
| Append-only ledger, holdings, cash, lots | Keep and harden; add exact reconciliation and corporate actions |
| FastAPI + Next.js + PostgreSQL | Keep as the modular monolith foundation |
| Market data and research workbench | Keep; wrap in PIT store, quality gates and evidence contract |
| Proposal/trade intent with costs/tax | Keep; move tax/cost logic into a first-class tax engine and optimizer |
| Multiple agents/hunters | Collapse into a fixed research DAG with budgets; eval-gate before use |
| Coarse tax/cost estimates | Replace with lot-level, versioned cost/tax model |
| No risk kernel/OMS/paper broker | Add before any execution |
| Local Docker web/api/database | Extend with worker/scheduler/analytics; keep loopback defaults |
| Reporting/proposals | Add after-tax CAGR/terminal wealth, drawdown vs budget, tax alpha and attribution |
| Safety-first allocation assumptions | Replace with aggressive growth sleeves and a deterministic drawdown governor |

This appendix is for sequencing only. The target design above is authoritative.
