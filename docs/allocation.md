# Allocation and switching

The baseline allocator maximizes conservative historical 21-session opportunity minus a quadratic volatility penalty, transaction costs, estimated sale tax and a configurable turnover hurdle. It permits cash, one security or many; no required holding count or equal-weight target is imposed. Existing holdings are the optimization starting point and win economic ties.

Candidates require fresh, liquid data, a qualifying hunter signal, enough completed non-overlapping historical return observations and curator-rated source evidence. Missing research on an incumbent preserves it instead of forcing a sale. Historical bear/base/bull quantiles are descriptive ranges, explicitly uncalibrated. They do not constitute demonstrated predictive alpha.

Liquidity limits purchases and exits using average traded value × participation. Integer shares and cash are reconciled after optimization. Costs and tax are deducted from available cash before buys. The covariance model uses aligned empirical daily returns with 20% diagonal shrinkage when at least 20 shared observations exist, and a labeled shared-market proxy otherwise. Integer-share proposals must still improve utility after exact FIFO tax and costs; otherwise the allocator holds. A production-grade calibrated scenario optimizer is remaining work.

Tax estimates use FIFO dates, more than 12 calendar months for long-term equity treatment, configurable STCG/LTCG rates, cess and surcharge. Defaults use 20%/12.5% plus 4% cess, based on the [Income Tax Department guidance](https://www.incometaxindia.gov.in/w/capital-gain). No remaining LTCG exemption is assumed for allocation, avoiding reusing an annual allowance across hypothetical switches. The standalone lot estimator accepts a supplied remaining allowance.

This model does not handle grandfathering, annual cross-asset loss offsets, taxpayer exemptions, all surcharge caps, or non-equity ETF taxation. Costs are configurable blended basis-point estimates rather than a full broker invoice. Only equity-tax-qualified ETFs may enter equity-tax decisions; use curated metadata. Fees must be reviewed against current broker and exchange schedules before capital decisions.

Approving a plan never submits an order. Imported fills and broker reconciliation establish actual execution.
