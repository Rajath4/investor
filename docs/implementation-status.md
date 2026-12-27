# Requirement map and implementation status

Updated 2026-12-08. Source: `MAXIMUM_DELTA_BUILD_SPEC.md` §§1–63.

**Status: expanded local workflow implemented and tested; live-use setup is blocked by credentials and source coverage. The full specification is not yet validated as complete.** Core workflows, documents, native model protocols, thesis rules, aggressive policy allocation, drawdown governor, risk kernel, annual FIFO tax summary, independent hunter/allocator simulations and seven shadow slots are implemented. Semantic document indexing, richer attribution and statistical investment validation remain. Missing features are not hidden behind fabricated output.

| Specification | Status | Evidence / remaining work |
| --- | --- | --- |
| 1–3 Constitution and local scope | Core implemented | Dynamic capital, cash allowed, no fixed holding count, no autonomous execution; empirical investment quality unproven |
| 4–6 Stack, monorepo, configuration | Implemented | Next.js/TypeScript/Tailwind/Recharts, Python/FastAPI, PostgreSQL/Compose, environment config |
| 7 Groww | Adapter implemented; authentication blocked | Timeouts, paginated orders, reserved cash and pending/locked position blockers tested with fixtures; read-only live requests rejected with GrowwAPIAuthenticationException on 2026-09-19 |
| 8 Portfolio | Implemented with boundaries | FIFO lots, cash flows, P&L, dividends/fees/splits; TWRR withheld without boundary data; mergers/demergers not supported |
| 9 Security master | Implemented | Canonical ISIN, NSE/BSE, equity/ETF/index metadata; metadata imported, no automatic full-universe download |
| 10 Point-in-time data | Implemented | Four timestamps, versions, published and strict-observed reads, future-revision regression tests |
| 11 Market data | Partial | Incremental Groww OHLCV cache; no streaming depth, spreads or automatic action feed |
| 12 Fundamentals | Partial | Historical structured imports, derived ratios and configurable scheduled source feeds; licensed source access must be supplied |
| 13 Documents | Partial | Local PDF/text/HTML extraction, raw-byte archive, page-linked passages, deduplication and lexical search; automatic URL download/OCR and embedding semantic index remain |
| 14 Features | Partial | Main price/volume and fundamental features tested; sector-relative and cross-sectional strength included; richer ownership features require source facts / further implementation |
| 15 Hunters | Initial implementation | All 12 rule registries; no empirical strategy weighting or validation claim |
| 16 Funnel | Implemented baseline | Liquidity/freshness, hunter union, configurable research capacity, triage before deep research |
| 17 Model router | Partial | Compatible, native Anthropic and Gemini protocols; tier-restricted fallback, schema validation, durable budgets and role selection; live calls require configured keys |
| 18–21 Agents/evidence/bull-bear | Implemented baseline | 11 specialist + independent bull/bear roles, evidence/counter-evidence IDs; citation entailment requires review |
| 22 Living thesis | Partial | Versioned bull/bear cases, claims/risks/catalysts/unknowns; user-defined numeric conditions, transition monitoring and incomplete-thesis placeholders for holdings; comprehensive catalyst calendars remain |
| 23 Expected returns | Partial | Empirical non-overlapping scenarios at seven horizons including 3Y/5Y where sufficient history exists; no calibrated predictive ensemble |
| 24 Calibration | Partial | Confidence buckets exclude same-symbol overlapping windows; high-vs-medium warnings require sufficient samples; calibrated forecasts and live observations remain |
| 25–28 Allocation/capacity/switching | Implemented baseline | Versioned aggressive policy, 55/30/10/5 sleeves, drawdown governor, concentration/volatility/turnover/liquidity limits, risk kernel, integer shares, FIFO equity taxes and friction; aligned empirical covariance with explicit proxy fallback; full taxpayer model and strategy validation remain |
| 29 Regime | Partial | Imported-universe breadth, median volatility, sector leadership and relative size-group returns; probabilities are not manufactured |
| 30 Scheduler | Implemented | Daily, weekly, fortnightly, 30-day monthly, custom and event-sensitive auto intervals; API must remain running |
| 31 Event monitoring | Partial | Imported/configured-feed events and numeric thesis breaches cause targeted research; a licensed exchange event feed must be configured |
| 32 Journal | Implemented | Append-only decisions and responses with data/configuration/source hashes, scenarios, reasoning and evidence |
| 33 Outcomes | Implemented baseline | Seven elapsed-day horizons with split/dividend/recovery-adjusted total outcomes; execution attribution remains |
| 34–35 Backtests/metrics | Partial | Next-open walk-forward baselines, point-in-time data, costs/capacity/actions, returns/drawdown/volatility/turnover, FIFO equity-sale tax reserves, hit rate/profit factor/holding days; independent twelve-hunter and allocator simulation paths; broad out-of-sample investment validation remains |
| 36 Benchmarks | Partial | Sourced explicit TRI imports and matching-date portfolio comparisons; automated Nifty TRI ingestion remains |
| 37 Shadows | Partial | All seven comparison slots implemented; historical research, TRI and actual starting ledger are required where applicable; unavailable slots stay explicit |
| 38 Attribution | Partial | Descriptive hunter/horizon groups; full sector/model/agent/regime attribution remains |
| 39–40 Human review | Implemented | Review, inspect, approve/reject, manual execution, actual ledger and reconciliation; no order-placement API |
| 41 Dashboard | Implemented baseline | Capital, cash, performance, holdings, policy mandate, drawdown budget, estimated tax, alerts, freshness, regime and research budget; absent metrics explicitly unavailable |
| 42 Security detail | Implemented baseline | Prices, signals, scenarios, evidence, research and thesis; richer comparative financial charts remain |
| 43 Portfolio | Implemented | Actual holdings/cost/P&L, target trades/cash/cost/tax, approval and performance history |
| 44 Explorer | Partial | Company/symbol, hunter, sector, liquidity, size, evidence and uncertainty filters, with multiple ranking modes |
| 45 Chat | Partial | Ticker/company-alias matching, holdings/thesis/feature comparisons and source links; broad conversational AI synthesis remains |
| 46 Explainability | Implemented baseline | Trade → source IDs and security drilldown, primary catalyst/risk and preserved bull/bear claims; incomplete research is explicit |
| 47 Alerts | Implemented baseline | In-app data blockers and event records; no external notifications |
| 48–49 Operation/caching | Implemented | Make commands including doctor, setup checklist and forms, scheduled source feeds, hashed imports, research reuse and price cache |
| 50 Cost controls | Implemented baseline | Per-call/day/month limits and task/candidate provenance; conservative reservations, not invoice reconciliation |
| 51–52 Reliability/freshness | Implemented | Missing/stale blockers, failed sync protection, explicit unknowns, source times shown |
| 53 Tests | Core verified | Python unit/integration including aggressive policy, governor, risk-kernel, FIFO tax and API tests; PostgreSQL smoke, frontend units and Playwright; broader statistical/regime/corporate-action scenarios remain |
| 54 Observability | Partial | Persisted operation logs and health UI; full structured log stream/agent telemetry dashboards remain |
| 55 Reproducibility | Implemented baseline | Versioned data, source-code digest, config hash and prompt/model provenance; packaged replay/export tooling remains |
| 56 Completion definition | Not complete | Full advanced workflow above has outstanding components; do not declare Phase 1 finished |
| 57–58 Non-goals / Phase 2 | Honored | No cloud hosting, distributed infrastructure, social features or autonomous execution |
| 59–60 Engineering/incremental build | Followed | Domain boundaries, incremental implementation and tests; initial build not represented as complete specification |
| 61 Documentation | Implemented | All named Phase 1 documentation files exist and describe limitations |
| 62–63 Product philosophy/success | Ongoing | Measurable research system; profitable after-tax decision quality has not been established |

## Verification performed

Audit verification is recorded in [audit-report.md](audit-report.md). The current implementation passes its Python unit/integration suite, frontend typecheck/unit tests and Playwright browser flow; earlier checks also covered the production build and PostgreSQL smoke test. Aggressive-policy, drawdown-governor, partial de-risk, FIFO tax and policy/risk/tax API tests are included. All browser and unit fixtures are isolated from live accounts. Authenticated broker responses, paid AI integrations, real-world coverage and investment performance remain unverified.

## Current local blockers

Read-only checks on 2026-09-19 found recorded capital but no imported securities, prices or evidence. AI providers are not configured. Groww holdings/positions/orders/cash requests all returned an authentication exception. Existing broker reconciliation records also report differences. Refresh credentials locally and resolve source/ledger coverage using the setup checklist; tests never substitute synthetic fixtures into the portfolio database.

## Required external inputs

1. User-owned Groww access token and API entitlement.
2. Actual capital flows, execution history/tax lots and account reconciliation.
3. Source-traceable company/market histories, corporate actions and benchmark TRI data.
4. Optional compatible AI endpoint, model, local key and explicit current pricing.

Do not transmit credentials in chat. Use the ignored root `.env`.
