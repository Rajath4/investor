# Implementation audit — 19 September 2026

The application is runnable and the audit fixes below are verified. The complete Phase 1 build specification remains unfinished; see [the requirement map](implementation-status.md).

## Correctness and safety fixes

- Approvals recheck current inputs, portfolio state, configuration, broker failures and freshness. Selecting a historical journal entry no longer binds the Portfolio display to a different decision from its approval button.
- Model fallback reservations reread durable spending totals. Research cache identity includes relevant price, financial and event context. Incomplete event research remains retryable.
- Cash-flow history retains contributions even when security prices are missing. Annual and quarterly financial series stay distinct, year-over-year comparisons use matching periods, and imported facts cannot overwrite calculated market features.
- Allocation supports liquidity-limited exits, aligned empirical covariance with a labeled fallback, exact partial FIFO sale taxes, and a final check that whole-share trades improve utility after costs.
- Split-adjusted signals and version-aware corporate-action outcomes avoid artificial split losses. Backtests apply between-session actions once, retain FIFO tax lots, reserve sale tax and expose additional realized-trade metrics.
- Import batches roll back completely after any invalid row. SQLite transactions now preserve this behavior across nested savepoints.
- Broker reconciliation checks pending/unsettled orders, nonzero positions, locked/pledged holdings and usable cash. The adapter paginates orders across cash and derivatives segments and uses bounded network timeouts. A failed fetch never replaces a known snapshot.
- Portfolio includes target weights and matching-date comparisons against explicitly identified imported TRI data. Explorer includes sector, size, liquidity, evidence and uncertainty filters and ranking options.
- Browser tests use their own ports, build directory and temporary database. Tests clear live broker and AI configuration. API transactions finish before a successful response is sent.

## Verification

- 40 offline Python tests passed; the optional PostgreSQL test was skipped in that run.
- The PostgreSQL transaction/immutability test passed separately: 41 Python tests verified in total.
- Four frontend unit tests and TypeScript checking passed.
- Two Playwright workflows passed, covering capital, blocked review, sourced imports, research unavailable states, historical journal selection and manual approval without execution.
- Production Next.js build passed.
- Focused Python syntax/undefined-name/unused-import checks and Git whitespace checks passed. The broader inherited Ruff ruleset still reports 134 style/convention findings; this audit does not claim that full lint profile passes.

These checks use synthetic fixtures, not real brokerage execution or paid AI calls. Authenticated broker behavior remains unverified. The running API must be restarted to load Python changes if it was started without reload.

## Remaining specification gaps

Automatic company/document/event/TRI ingestion, PDF extraction and semantic search, native vendor model protocols, calibrated forecasts, full allocator and twelve-hunter walk-forward validation, all seven shadow portfolios, richer attribution, and a complete taxpayer model remain incomplete. Delisting recovery is reflected in simulated cash but is not included in sale-tax and realized-trade metrics.

These are material limits on research coverage and performance claims. Passing application tests does not establish that its recommendations achieve the best return.

## Agent workflow follow-up

A further review fixed non-finite pricing/budget configuration, malformed provider usage metadata escaping fallback, and missing specialist task instructions. All 13 roles now receive distinct trusted instructions; the prompt version changed so prior research caches are not reused under the new prompts. Optional null usage remains supported and conservative cost reservations are retained.

Verification: 55 offline Python tests passed, one optional PostgreSQL test skipped, including 15 new agent regressions. Focused Python static checks and whitespace checks passed. No live provider call was made; configuring an AI provider remains necessary to run AI research.


## Specification completion pass

Implemented secret-free readiness checks (`make doctor` and UI), security/evidence entry forms, native Anthropic/Gemini transports with tier restrictions, configurable roles/hunters, company PDF/text/HTML extraction and passage search, scheduled structured feeds, numeric thesis monitoring, richer thesis records, individual hunter and allocator simulations, seven shadow-comparison slots, descriptive confidence buckets and richer regime context. The UI now exposes shadow/confidence evaluation and per-trade source/thesis drilldown.

A live read-only Groww check failed authentication for holdings, positions, orders and cash. No token values, balances or account records were printed. The local readiness report also found absent AI configuration and absent security/market/evidence coverage. No live trades or paid AI requests were made.

See the updated requirement map for unresolved semantic-indexing, attribution and statistical-validation limits. Software readiness must not be described as proven investment performance or live-account readiness.

Final verification for this pass: 70 offline Python tests passed plus the separate PostgreSQL transaction/immutability smoke test; four frontend tests, three Playwright workflows, TypeScript and the production build passed. Focused Python static checks and Git whitespace checks passed. The local API was restarted with the updated implementation. Synthetic browser data and uploaded fixture documents remained in the isolated temporary test environment.
