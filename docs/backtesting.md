# Backtesting

Baseline strategies: momentum, equal-weight positive-momentum candidates, and cash. Signals are calculated after a session using only visible source versions. Rebalance orders execute at the following session's open. Liquidity capacity uses prior known traded value. Whole-share positions, capital limits, estimated costs and slippage are enforced.

Historical listing dates and point-in-time status limit the imported universe. Explicit split, dividend and delisting recovery events update simulated positions. Missing held-security prices stop the simulation; suspension or delisting is never silently marked as a successful sale. Import unadjusted prices with explicit corporate actions. Incorrectly mixing adjusted prices and cash corporate actions invalidates results.

Publication mode allows historical records imported later, provided their publication metadata is truthful. Strict mode requires local ingestion by the simulation time; newly imported past history intentionally cannot pass that requirement. Revisions published after a cutoff are invisible. Automated tests verify next-open execution and unchanged historical results after a future revision.

Metrics include total return, TWRR (no external simulation cash flows), annualized growth for windows over one year, volatility, drawdown, turnover and cost drag. Tax drag is unavailable and visibly labeled. Automatic TRI comparison, complete historical-constituent reconstruction, all twelve hunters independently, allocator walk-forward validation, hit rate/profit factor, regime attribution and complete seven-way shadow portfolios remain outstanding. Current shadow comparisons run three baselines.

Backtest success only proves that a simulation ran under its stated assumptions. It does not prove predictive quality or after-tax returns.
