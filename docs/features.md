# Feature specification

**Status:** target feature set for implementation (December 2026). **Mandate:** maximum net after-tax return with a **10–30% drawdown budget**, calculated concentration, and no required safe core. Product rationale: [FUTURE.md](../FUTURE.md). Architecture: [SYSTEM_DESIGN.md](../SYSTEM_DESIGN.md). Current deterministic feature notes are retained in [Appendix A](#appendix-a-current-deterministic-features).

**Priorities:** `P0` required before live capital · `P1` required before autonomy · `P2` later.
**Phases:** `0` truth/trust · `1` aggressive growth engine · `2` paper execution · `3` supervised live · `4` hosted/breadth.

## Definition of done

Every P0/P1 feature must meet all applicable criteria:

- **Data:** point-in-time, source-ID and lineage available; unusable data fails closed.
- **Correctness:** deterministic logic unit/property tested; money, tax and lots reconcile.
- **Explainability:** outputs carry reasons, inputs, model/rule versions and alternatives.
- **Risk:** every feature respects the drawdown budget, concentration/liquidity caps and drawdown governor.
- **Safety:** no feature can bypass the risk kernel or policy engine.
- **Security:** least privilege; no secrets in code, logs or AI prompts.
- **Cost:** bounded data/AI spend with a visible cost per decision.
- **Operations:** idempotent jobs, health checks, alerts and rollback.

---

## A. Mandate and platform

| ID | Feature | Priority | Phase | Acceptance criteria |
| --- | --- | --- | --- | --- |
| F-01 | Mandate and policy | P0 | 0 | Versioned goals, return target, 10–30% portfolio drawdown budget from peak, concentration/liquidity limits, tax, benchmark and autonomy level; every decision cites the active version; invalid policy blocks decisions |
| F-02 | Decision journal | P0 | 0 | Append-only record of inputs, alternatives, rationale, data/model/rule versions and approver; any decision can be reconstructed |
| F-03 | Local Docker stack | P0 | 0 | One-command start on loopback; health checks, migrations, seed/demo mode, backup and restore; no public ports |
| F-04 | Hosted auth and tenancy | P1 | 4 | OIDC + MFA, RBAC, tenant-isolated rows/objects; cross-tenant access tests fail; restore drill passed |
| F-05 | Alerts and daily brief | P1 | 1 | Data, drawdown, risk, thesis, tax and execution alerts routed with severity; daily brief delivered; critical alerts acknowledged |
| F-06 | Admin and cost governance | P1 | 1 | Data licenses, retention, AI/infra budgets and feature flags visible; unlicensed source or budget breach blocks use |

## B. Data platform

| ID | Feature | Priority | Phase | Acceptance criteria |
| --- | --- | --- | --- | --- |
| F-10 | Security master and universe | P0 | 0 | Instruments, listings, ISINs, index membership, small/mid-cap segments, liquidity tiers and delistings with effective dates; survivorship-free evaluation universe |
| F-11 | PIT market data | P0 | 0 | Prices, volumes, delivery and benchmark TRI with published/effective/ingested timestamps; as-of queries cannot see the future; stale data blocks decisions |
| F-12 | Corporate actions | P0 | 1 | Splits, bonuses, dividends, rights, mergers and delistings adjust prices, positions and tax lots; no unexplained reconciliation break |
| F-13 | Fundamentals, ownership and events | P1 | 1 | As-filed periods and vintages; estimate revisions, earnings surprises, shareholding, insider and bulk/block data; announcements with source IDs |
| F-14 | Data quality and lineage | P0 | 0 | Freshness, completeness, schema, outlier, referential and cross-source checks; quality failure blocks dependent decisions; lineage queryable |
| F-15 | Broker sync and reconciliation | P0 | 0 | Cash, holdings, lots, orders, fills and charges reconciled; any unresolved break blocks new orders |
| F-16 | Documents and evidence store | P1 | 1 | Filings, transcripts and news stored with hash, source URL and timestamps; chunks cite the exact source; untrusted content flagged |

## C. Research and AI

| ID | Feature | Priority | Phase | Acceptance criteria |
| --- | --- | --- | --- | --- |
| F-20 | Feature and factor library | P0 | 1 | Versioned deterministic features/factors/labels including growth, momentum, quality and earnings acceleration; point-in-time values; missing windows return null; same inputs produce same outputs |
| F-21 | Screens and candidate generation | P1 | 1 | Reproducible high-growth/momentum/earnings-acceleration and event screens; bounded universe; capacity and liquidity filters |
| F-22 | Evidence-linked research DAG | P1 | 1 | Fixed, inspectable steps with growth, earnings, momentum and catalyst specialist roles; schema-validated claims; claims without valid evidence rejected; read-only tools only |
| F-23 | Bull/Bear and living thesis | P1 | 1 | Independent analyses from the same evidence; versioned thesis with upside, risks, unknowns, catalysts and falsifiers; no fabricated completeness |
| F-24 | Catalysts and thesis monitoring | P1 | 2 | Catalyst calendar and numeric/semantic triggers evaluate fresh data; new evidence creates a targeted review; silent thesis mutation impossible |
| F-25 | AI model gateway | P1 | 1 | Task-tier routing, hard budgets, caching, retries, provider fallback, redaction and a cost ledger; outage degrades to incomplete research |
| F-26 | Model registry and eval lab | P1 | 1 | Datasets, prompts, models and artifacts versioned; golden sets and release gates; canary and rollback; no untested model in production |
| F-27 | Research Q&A | P2 | 2 | Answers use local portfolio/research state and cite evidence; unknown questions are declined rather than improvised |

## D. Strategy and portfolio

| ID | Feature | Priority | Phase | Acceptance criteria |
| --- | --- | --- | --- | --- |
| F-30 | Aggressive allocation and risk budget | P0 | 1 | Equity 80–100% and tactical cash 0–20%; typical sleeves 55% high-growth / 30% emerging-mid-small / 10% event and 5% cash; 8–15 high-conviction positions; no required safe core; single name ≤15%, sector ≤35%, theme ≤40%, small cap ≤40%; portfolio drawdown budget 10–30% from peak |
| F-31 | Expected returns and risk models | P0 | 1 | Growth, momentum, quality, earnings-revision, catalyst, valuation and validated ML views; every estimate has uncertainty; target 25–30% volatility, 10–30% drawdown budget; volatility, beta, CVaR and factor exposures reproducible |
| F-32 | Stress tests and what-if | P1 | 1 | Historical/hypothetical scenarios including 10%, 20% and 30% drawdowns, high-beta unwind and small-cap liquidity; trade impact and "do nothing"; deterministic |
| F-33 | Max-return, tax- and cost-aware optimizer | P0 | 1 | Maximizes post-tax expected return subject to drawdown/volatility/CVaR and concentration/liquidity limits; lot tax, integer shares and turnover/tax budgets; infeasible or failed recheck returns **hold/de-risk**, never a default safe core |
| F-34 | Tax engine | P0 | 0 | Lot-level FIFO, STCG/LTCG, set-off, rate versions, surcharge/cess context; reconciles to ₹1; exact recheck before order |
| F-35 | Annual tax summary and CA export | P0 | 1 | Realized/unrealized gains, exemption, set-off, carry-forward and assumptions; lot-level audit trail export |
| F-36 | Rebalancing and harvest policy | P1 | 1 | Thesis/momentum/risk-driven rebalancing; tax-aware but not tax-dominated; every switch clears the all-in hurdle; harvesting preserves portfolio intent and mandate |
| F-37 | Drawdown governor | P0 | 1 | Deterministic thresholds: 0–10% normal, 10–20% review, 20–30% reduce gross/block low-conviction adds, >30% mandatory de-risk; independent of research; audited |

## E. Execution and control

| ID | Feature | Priority | Phase | Acceptance criteria |
| --- | --- | --- | --- | --- |
| F-40 | Risk kernel and policy engine | P0 | 2 | Deterministic pre-trade checks for policy, data freshness, cash, concentration, theme/small-cap/liquidity, drawdown/vol/CVaR, turnover, tax budget, duplicates and kill switch; fail closed with reasons |
| F-41 | Paper broker and OMS | P0 | 2 | Full order lifecycle with realistic fills, costs, taxes, rejects and latency; idempotent; same interface as live adapters |
| F-42 | Broker execution adapters | P1 | 3 | Normalized read/execute contract, least-privilege auth, rate limits and circuit breakers; no order can bypass policy |
| F-43 | Execution quality (TCA) | P1 | 2 | Every fill has decision, arrival, VWAP, slippage and all-in cost; outliers alerted and reviewed |
| F-44 | Autonomy ladder and kill switch | P0 | 2 | L0–L4 policy with recorded promotion; drawdown drills passed; automatic demotion on incidents or >30% drawdown; kill switch immediately blocks all orders |
| F-45 | Reconciliation break handling | P0 | 2 | Break detection, severity and ownership; unresolved break blocks new orders; every resolution audited |

## F. Reporting and evaluation

| ID | Feature | Priority | Phase | Acceptance criteria |
| --- | --- | --- | --- | --- |
| F-46 | After-tax portfolio reporting | P0 | 1 | Post-tax CAGR/terminal wealth vs Nifty 500 TRI, drawdown vs 10–30% budget, exposure, tax drag and cost drag; reconciles to the ledger; as-of reproducible |
| F-47 | Attribution | P1 | 2 | Drawdown, volatility/beta, allocation, selection, theme/factor, tax, cost and decision attribution; components reconcile to total with no unexplained residual |
| F-48 | Backtest and evaluation lab | P0 | 0 | PIT, survivorship-free, delisting, cost/tax-realistic walk-forward; CAGR/terminal wealth and drawdown as primary; deflated Sharpe/PBO, regime/stress, concentration, capacity and sensitivity reports |
| F-49 | Live-vs-backtest monitoring | P1 | 3 | Live return and drawdown tracking vs expectation; decay beyond threshold alerts and pauses promotion; reports are reproducible |
| F-50 | AI evaluation suite | P1 | 1 | Citation precision/recall, entailment, numeric consistency, calibration, injection/red-team and cost/latency thresholds; release blocked on failure |

---

## Deferred

Multi-broker execution, multi-asset beyond equity/ETF, derivatives, short selling, intraday, social/copy trading and public advisory are explicitly out of scope until the core system passes live evaluation and security gates. Leverage and F&O are deferred by default; they require a separate mandate, ruin-risk model and explicit approval.

---

## Appendix A: Current deterministic features

> Current implementation notes, retained for continuity. The target data and research requirements above are authoritative.

Price features use NumPy: 1/5/10/20/60/120/252-session returns, 60-session realized log-return volatility, maximum drawdown, distance to trailing high, 20-session traded value, volume expansion, 14-session true range, positive-return frequency, moving-average relationship, breakout and momentum acceleration.

Missing windows return null. No short history is presented as a full-year return. Fundamental growth compares exact year-ago periods within quarterly or annual series; negative prior earnings do not produce misleading percentage growth. ROE, margins, cash conversion, debt/equity and FCF require the corresponding numeric inputs. ROE uses annual earnings or four consecutive quarters, and stays unavailable without suitable earnings coverage.

Cross-sectional and sector-relative strength are derived from imported price histories. Ownership, broader sector breadth and valuation coverage still depend on curated facts. Deterministic price/liquidity features cannot be overwritten by fundamental imports. Features are deterministic discovery inputs, not investment probabilities. Unit tests cover return windows and missing data.
