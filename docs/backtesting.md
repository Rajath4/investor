# Backtesting

Strategies: momentum, equal-weight positive-momentum candidates, cash, fundamental hunters, quant-only allocation, historical AI-assisted allocation, each of the twelve individual hunters, and the actual previous portfolio without switching. Signals are calculated after a session using only visible source versions. Rebalance orders execute at the following session's open. Liquidity capacity uses prior known traded value. Whole-share positions, capital limits, estimated costs and slippage are enforced.

Historical listing dates and point-in-time status limit the imported universe. Explicit split, dividend and delisting recovery events update simulated positions. Missing held-security prices stop the simulation; suspension or delisting is never silently marked as a successful sale. Import unadjusted prices with explicit corporate actions. Incorrectly mixing adjusted prices and cash corporate actions invalidates results.

Publication mode allows historical records imported later, provided their publication metadata is truthful. Strict mode requires local ingestion by the simulation time; newly imported past history intentionally cannot pass that requirement. Revisions published after a cutoff are invisible. Automated tests verify next-open execution and unchanged historical results after a future revision.

Metrics include total return, TWRR (no external simulation cash flows), annualized growth for windows over one year, volatility, drawdown, turnover and cost drag. FIFO equity-sale tax reserves, hit rate, profit factor and average holding days are also reported; profit factor remains undefined without a loss. Delisting recoveries affect cash but do not currently contribute sale-tax or trade-level hit-rate metrics. Automatic TRI comparison, complete historical-constituent reconstruction, out-of-sample validation across market regimes and causal attribution remain outstanding. Seven-way shadows run Maximum Delta, quant-only, momentum, fundamental, equal weight, Nifty 50 TRI and the actual previous portfolio; missing historical inputs are reported as unavailable.

Backtest success only proves that a simulation ran under its stated assumptions. It does not prove predictive quality or after-tax returns.

Splits are applied once when effective between sessions, and signal histories are split-adjusted. Late or revised corporate actions that would rewrite an already simulated held position stop the run instead of silently changing past results. Portfolio performance separately compares imported, explicitly identified TRI series on matching valuation dates; no automatic benchmark feed is supplied.


The AI-assisted shadow reuses completed research visible at each historical signal time (at most seven days old); it never asks a present-day model to impersonate past knowledge. The quant-only path uses the same capital allocator with sourced evidence but no AI gate. Hunter-only and fundamental discovery baselines use equal weights as explicit comparison strategies. The previous-portfolio shadow scales the actual dated ledger state to initial simulation capital and makes no discretionary switches. Strict mode applies ingestion cutoffs to features and starting holdings too.

All strategies still execute next-session orders with capacity/cash/cost limits. A successful simulation is not out-of-sample validation. Benchmark windows are returned explicitly; unequal coverage must not be compared as if dates matched.
