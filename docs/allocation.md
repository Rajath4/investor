# Allocation, risk budget and switching

The allocator is policy-driven. The active mandate is the latest append-only `policy` record; when no record exists, the built-in `aggressive-v1` policy is used. Policy updates are recorded with a content hash, and that hash is stored in reviews and allocation output so a later mandate cannot silently rewrite an old decision.

## Aggressive mandate

The default policy targets maximum net after-tax growth inside a hard risk budget:

- **10–30% drawdown budget**, with review at 10%, gross reduction from 20% and mandatory de-risking above the 30% hard limit.
- **8–15 positions**, normally 2–15% each; 80–100% equity exposure with a 5% tactical cash target.
- Sleeves: **55% high-growth leaders, 30% emerging/mid/small, 10% event/special, 5% cash**. Sleeve weights are soft objectives; hard caps still bind.
- Single-name cap 15%, sector 35%, theme 40%, small-cap 40%, 10% average-daily-value participation, 150% turnover and 25–30% target volatility.
- No leverage, derivatives or required safe core. Leverage or derivatives require a separate mandate and ruin-risk model.

The drawdown governor is applied before optimization:

| Drawdown | Governor | Effect |
| --- | --- | --- |
| `< 10%` | normal | full mandate |
| `10–20%` | review | review theses and liquidity; no automatic sale |
| `20–30%` | reduce | cut gross by 25–50%; block low-conviction adds; smaller new positions |
| `> 30%` | de-risk | cut gross aggressively, freeze new risk and require a written restart plan |

## Objective

The optimizer maximizes expected 21-session return minus a small covariance risk penalty, uncertainty, transaction costs, exact FIFO sale tax, the switching hurdle and deviations from sleeve/cash targets. It starts from current holdings, and exact rounded-share proposals must still clear costs and taxes before a trade is shown. Existing holdings win economic ties.

Candidates require fresh, liquid data, a qualifying hunter signal, enough completed non-overlapping historical return observations and curator-rated source evidence. Missing research on an incumbent preserves it instead of forcing a sale. Historical bear/base/bull quantiles are descriptive ranges, explicitly uncalibrated, not demonstrated predictive alpha.

## Risk kernel

Every proposed allocation is checked by the risk kernel:

- drawdown governor and gross exposure;
- single-name, sector, theme and small-cap concentration;
- position count and cash/equity range;
- volatility and turnover;
- stale/ineligible data and unsupported asset classes;
- per-order liquidity capacity;
- frozen new risk and low-conviction adds in the reduce band.

The kernel can return `allow` or `block`. A partial de-risk that remains above a cap but is smaller than the current position is reported as `de-risk` with a warning rather than blocking an otherwise risk-reducing sale. The allocator holds when no candidate clears the evidence threshold; it does not invent a position to fill the mandate.

## Execution economics

Liquidity limits purchases and exits using average traded value × policy participation. Integer shares and cash are reconciled after optimization. Costs and tax are deducted from available cash before buys. The covariance model uses aligned empirical daily returns with 20% diagonal shrinkage when at least 20 shared observations exist, and a labeled shared-market proxy otherwise.

Tax estimates use FIFO dates, more than 12 calendar months for long-term equity treatment, configurable STCG/LTCG rates, cess and surcharge. Defaults use 20%/12.5% plus 4% cess, based on the [Income Tax Department guidance](https://www.incometaxindia.gov.in/w/capital-gain). Allocation does not assume a remaining LTCG exemption, avoiding reuse of an annual allowance across hypothetical switches. `/api/tax-summary` exposes a separate FIFO annual summary with realized gains, loss set-off, configured exemption, unrealized lots and estimated tax.

This model does not handle grandfathering, annual cross-asset loss offsets, taxpayer exemptions, all surcharge caps, or non-equity ETF taxation. Costs are configurable blended basis-point estimates rather than a full broker invoice. Only equity-tax-qualified ETFs may enter equity-tax decisions; use curated metadata. Fees must be reviewed against current broker and exchange schedules before capital decisions.

## API and review

`GET /api/policy` returns the active mandate; `POST /api/policy` records a new version. `GET /api/risk` returns the current drawdown band, governor, last allocation risk report and sleeves. Reviews record the policy hash, drawdown state and allocation risk report. The dashboard exposes the mandate, drawdown budget and estimated realized tax.

Approving a plan never submits an order. Imported fills and broker reconciliation establish actual execution. The aggressive policy is implemented as a tested baseline, not a validated promise of returns.
