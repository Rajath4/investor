# Requirement map and implementation status

Updated 2026-09-18. Source: `MAXIMUM_DELTA_BUILD_SPEC.md` §§1–63.

**Status: runnable initial implementation; the complete Phase 1 specification is NOT yet complete.** The core local workflow and fail-closed paths run end-to-end. Advanced research quality, market coverage, statistical validation and several breadth requirements remain below. Missing features are not hidden behind fabricated output.

| Specification | Status | Evidence / remaining work |
| --- | --- | --- |
| 1–3 Constitution and local scope | Core implemented | Dynamic capital, cash allowed, no fixed holding count, no autonomous execution; empirical investment quality unproven |
| 4–6 Stack, monorepo, configuration | Implemented | Next.js/TypeScript/Tailwind/Recharts, Python/FastAPI, PostgreSQL/Compose, environment config |
| 7 Groww | Adapter implemented; live verification blocked | Installed SDK methods checked; authenticated account/token and entitlement required |
| 8 Portfolio | Implemented with boundaries | FIFO lots, cash flows, P&L, dividends/fees/splits; TWRR withheld without boundary data; mergers/demergers not supported |
| 9 Security master | Implemented | Canonical ISIN, NSE/BSE, equity/ETF/index metadata; metadata imported, no automatic full-universe download |
| 10 Point-in-time data | Implemented | Four timestamps, versions, published and strict-observed reads, future-revision regression tests |
| 11 Market data | Partial | Incremental Groww OHLCV cache; no streaming depth, spreads or automatic action feed |
| 12 Fundamentals | Partial | Historical structured imports and derived ratios; no licensed automated feed |
| 13 Documents | Partial | Source text import, content hash, chunks and traceability; no PDF download/extraction or semantic index |
| 14 Features | Partial | Main price/volume and fundamental features tested; sector, ownership and richer relative features require source facts / further implementation |
| 15 Hunters | Initial implementation | All 12 rule registries; no empirical strategy weighting or validation claim |
| 16 Funnel | Implemented baseline | Liquidity/freshness, hunter union, configurable research capacity, triage before deep research |
| 17 Model router | Partial | Compatible-provider fallback, tiers, schema validation, durable budgets; native vendor protocols and optimized task routing remain |
| 18–21 Agents/evidence/bull-bear | Implemented baseline | 11 specialist + independent bull/bear roles, evidence/counter-evidence IDs; citation entailment requires review |
| 22 Living thesis | Partial | Versioned supporting claims/risks/breakers; comprehensive structured conditions and catalyst calendar remain |
| 23 Expected returns | Partial | Empirical non-overlapping scenarios at five horizons; no calibrated predictive ensemble or 3Y/5Y model |
| 24 Calibration | Partial | Outcome groups and descriptive hunter attribution; confidence calibration and sufficient live outcomes remain |
| 25–28 Allocation/capacity/switching | Implemented baseline | Conservative cash-inclusive optimization, shares, liquidity, FIFO equity taxes and friction; true empirical covariance and full taxpayer model remain |
| 29 Regime | Partial | Imported-universe breadth; full market/sector/size probabilistic regime model remains |
| 30 Scheduler | Implemented | Daily, weekly, fortnightly, 30-day monthly, custom and event-sensitive auto intervals; API must remain running |
| 31 Event monitoring | Partial | Imported events cause targeted research; automatic exchange event ingestion and numeric thesis-break detection remain |
| 32 Journal | Implemented | Append-only decisions and responses with data/configuration/source hashes, scenarios, reasoning and evidence |
| 33 Outcomes | Implemented baseline | Seven elapsed-day price-return horizons; dividends/action-adjusted total outcomes and execution attribution remain |
| 34–35 Backtests/metrics | Partial | Next-open walk-forward baselines, point-in-time data, costs/capacity/actions, returns/drawdown/volatility/turnover; tax, richer metrics and full allocator/12-hunter tests remain |
| 36 Benchmarks | Partial | Sourced benchmark import/persistence; automated Nifty TRI ingestion and aligned comparison remain |
| 37 Shadows | Partial | Momentum, equal-weight and cash comparisons; all seven required portfolios remain |
| 38 Attribution | Partial | Descriptive hunter/horizon groups; full sector/model/agent/regime attribution remains |
| 39–40 Human review | Implemented | Review, inspect, approve/reject, manual execution, actual ledger and reconciliation; no order-placement API |
| 41 Dashboard | Implemented baseline | Capital, cash, performance, holdings, alerts, freshness, regime and research budget; absent metrics explicitly unavailable |
| 42 Security detail | Implemented baseline | Prices, signals, scenarios, evidence, research and thesis; richer comparative financial charts remain |
| 43 Portfolio | Implemented | Actual holdings/cost/P&L, target trades/cash/cost/tax, approval and performance history |
| 44 Explorer | Partial | Company/symbol and hunter filters; additional sector/liquidity/uncertainty filters remain |
| 45 Chat | Partial | State/evidence retrieval and source links; full natural-language comparative synthesis remains |
| 46 Explainability | Implemented baseline | Trade → evidence IDs → source; automatic detailed per-action research synthesis remains |
| 47 Alerts | Implemented baseline | In-app data blockers and event records; no external notifications |
| 48–49 Operation/caching | Implemented | Make commands, setup docs, hashed imports, unchanged research reuse and price cache |
| 50 Cost controls | Implemented baseline | Per-call/day/month limits and task/candidate provenance; conservative reservations, not invoice reconciliation |
| 51–52 Reliability/freshness | Implemented | Missing/stale blockers, failed sync protection, explicit unknowns, source times shown |
| 53 Tests | Core verified | Python unit/integration, PostgreSQL smoke, frontend units, Playwright; broader statistical/regime/corporate-action scenarios remain |
| 54 Observability | Partial | Persisted operation logs and health UI; full structured log stream/agent telemetry dashboards remain |
| 55 Reproducibility | Implemented baseline | Versioned data, source-code digest, config hash and prompt/model provenance; packaged replay/export tooling remains |
| 56 Completion definition | Not complete | Full advanced workflow above has outstanding components; do not declare Phase 1 finished |
| 57–58 Non-goals / Phase 2 | Honored | No cloud hosting, distributed infrastructure, social features or autonomous execution |
| 59–60 Engineering/incremental build | Followed | Domain boundaries, incremental implementation and tests; initial build not represented as complete specification |
| 61 Documentation | Implemented | All named Phase 1 documentation files exist and describe limitations |
| 62–63 Product philosophy/success | Ongoing | Measurable research system; profitable after-tax decision quality has not been established |

## Verification performed

- 23 Python tests passed with the local PostgreSQL smoke test enabled. Normal offline runs: 22 passed, one PostgreSQL check skipped.
- Two frontend unit tests passed; TypeScript validation passed.
- Two Playwright end-to-end workflows passed in a temporary database, including sourced synthetic imports, research unavailable-state handling, review and approval without execution.
- Production Next.js build passed using webpack.
- PostgreSQL 17 started locally, migration and immutable-trigger smoke checks passed.
- npm audit after dependency updates reported zero vulnerabilities.
- Desktop (1440 px) and mobile (390 px) screenshots inspected. Mobile document width equals viewport width.
- No real broker account, external fundamental feed or paid AI provider was used; those integrations remain unverified until configured.

## Required external inputs

1. User-owned Groww access token and API entitlement.
2. Actual capital flows, execution history/tax lots and account reconciliation.
3. Source-traceable company/market histories, corporate actions and benchmark TRI data.
4. Optional compatible AI endpoint, model, local key and explicit current pricing.

Do not transmit credentials in chat. Use the ignored root `.env`.
