# Architecture

> Current implementation snapshot. The final target design is in [SYSTEM_DESIGN.md](../SYSTEM_DESIGN.md); this page describes what exists today.

One local Next.js frontend proxies `/api/*` to a synchronous FastAPI service. PostgreSQL holds versioned domain events; no cloud services, external queues or vector database are required. Domain code in `maximum_delta/` is independent of the UI. Docker Compose runs the complete stack locally; the same images can later be deployed to a managed host.

| Module | Responsibility |
| --- | --- |
| `db.py` | Append-only records, versions, temporal filtering, transaction locks |
| `portfolio.py`, `performance.py` | Decimal cash ledger, FIFO lots, valuation, flow-adjusted returns |
| `market.py`, `data_refresh.py`, `broker.py` | Input validation, cache, incremental read-only Groww fetch |
| `quant.py` | Features, hunters, historical scenarios and descriptive regimes |
| `documents.py`, `feeds.py`, `readiness.py` | Company extraction/search, scheduled source imports and secret-free setup checks |
| `model_protocols.py`, `thesis.py` | Native model request normalization and numeric thesis monitoring |
| `research.py` | Evidence retrieval, typed model responses, routing, costs, living thesis revisions |
| `policy.py` | Versioned aggressive mandate, sleeves, limits and active-policy lookup |
| `allocation.py` | Policy-driven cash-inclusive optimization and estimated switching economics |
| `risk.py` | Drawdown governor, concentration checks and risk-kernel approval |
| `tax.py` | FIFO annual realized/unrealized tax summary |
| `backtesting.py`, `evaluation.py` | Walk-forward baselines and descriptive outcomes |
| `service.py` | Reviews, immutable responses, scheduler, dashboard projections |
| `apps/api/main.py` | HTTP validation, localhost protections, scheduler lifecycle |
| `apps/web/app` | Responsive UI, Recharts, forms and API client |

Run one API worker. PostgreSQL transaction locks serialize portfolio decisions and ledger writes. Model spending is reserved and committed before a provider call. Long research calls run on FastAPI's thread pool. A local interval scheduler checks due work every five minutes; missed intervals coalesce after restart.

This is a single-user tool. Host checks, origin checks and loopback bindings reduce accidental exposure; it is not designed for public deployment. Never expose it to the internet without a separate authentication and authorization design.
