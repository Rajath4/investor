# Data sources and import contract

## Live connections

The Groww adapter was implemented against the official [SDK documentation](https://groww.in/trade-api/docs/python-sdk), [portfolio](https://groww.in/trade-api/docs/python-sdk/portfolio), [cash margin](https://groww.in/trade-api/docs/python-sdk/margin), and [historical candles](https://groww.in/trade-api/docs/python-sdk/backtesting). SDK signatures were checked against the installed `growwapi` package. A valid user token and data entitlement are required. No authenticated account was available during implementation, so live response/reconciliation testing remains pending.

The adapter reads clear cash, holdings and positions. Collateral is never cash. Any open position conservatively blocks reconciliation until settlement and ledger review. It exposes no order-placement method. Incremental daily candle fetches use 90-day windows and exclude the unfinished session. Imported daily candles become available at 16:00 Asia/Kolkata; strict historical mode additionally requires actual local ingestion before the cutoff.

Fundamentals, exchange announcements, audited filings, historical constituent membership, delistings and TRI benchmarks require user-supplied licensed/source-traceable records. No unofficial scraping or silently substituted market data is used. Prefer primary exchange/issuer/regulatory documents. Store original URLs and publication timestamps.

## JSON format

Use **Data & settings → Import** or `POST /api/import` with `{"rows": [...]}`. Every row requires:

- `kind`: instrument, price, fundamental, document, evidence, event, benchmark, membership or corporate_action.
- `key`: canonical uppercase instrument key, e.g. `NSE:SYMBOL`. Keys can contain letters, numbers, `_ . : & -`.
- `source`: source URL or unambiguous reference.
- `event_time`, `published_time`, `effective_time`: timezone-aware ISO timestamps.
- `revision`: positive integer, default 1; append corrections rather than overwriting.
- `data`: kind-specific JSON.

`ingested_time` is set by the server. Import at most 20,000 records per request. A batch is transactional. The following describes fields, not financial sample data:

| Kind | Data fields |
| --- | --- |
| instrument | `isin`, `symbol`, `exchange` (NSE/BSE), `company_name`, `instrument_type` (equity/etf/index), `listing_date`; optional `sector`, `industry`, `status` |
| price / benchmark | Positive numeric `open`, `high`, `low`, `close`; nonnegative `volume`. Price requires an existing instrument. Benchmark can carry `is_total_return: true`. |
| fundamental | `period_end`, `frequency` (quarterly/annual), plus numeric source facts: revenue, eps, pat, equity, ebitda, operating_cash_flow, capex, debt, and other supplied ratios |
| document | `text`: extracted source document text, up to 2 MB; optional `title`. Server hashes and chunks it. Raw PDF extraction is not currently included. |
| evidence | `claim`, `excerpt`, `reliability` between 0 and 1; recommended `source_type`. Reliability is curator metadata, not automatically verified truth. |
| event | `type`, `description`; use effective time for when the event should trigger research |
| corporate_action | `type`: split (`ratio`), dividend (`amount_per_share`), delisting (`recovery_price`). Used in simulations; actual ledger actions must be recorded separately. |
| membership | Historical membership metadata; stored for provenance, not yet used to reconstruct complete index universes |

One canonical instrument per ISIN prevents NSE/BSE duplicates. Raw execution prices are required for backtests with explicit corporate actions. Do not mix retrospectively adjusted prices with split/dividend cash credits or returns will be double counted. Missing source facts remain unavailable.


## Documents and scheduled feeds

Data & settings offers security entry and local PDF, UTF-8 text, Markdown and HTML uploads. Supply the real publication time and source reference. Extracted passages retain document/page/offset provenance; original bytes are kept under content-addressed names in `data/documents`. Repeated identical imports reuse records. Scanned PDFs without text require OCR; encrypted PDFs are rejected. Passage search is lexical relevance retrieval, not an embedding-based semantic model. Extraction does not promote text into verified financial claims.

Configure `DATA_FEEDS` as a JSON array of objects with `name`, `url`, optional `api_key_env`, and `interval_hours` (at least one). Endpoints must return the same sourced rows schema accepted by `/api/import`, either a list or `{"rows": [...]}`. This supports licensed/user-owned security, fundamental, event, corporate-action and TRI feeds without inventing a public vendor entitlement. The scheduler imports due feeds independently of Groww; failed feeds retry after one hour. `POST /api/feeds-refresh` forces a refresh. Authentication uses the named key as a bearer token. Responses are bounded to 10 MB and entire invalid batches roll back.
