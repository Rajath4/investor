# Opportunity hunters

Twelve independent rule sets live in `quant.HUNTERS`: Momentum, Earnings acceleration, Growth, Quality, Value, Turnaround, Catalyst, Breakout, Long-term compounder, Asymmetric, Sector rotation, ETF opportunity.

Each returns instrument, discovery score, numeric signals, threshold reasons, research horizon and data timestamp. Scores measure distance beyond rule thresholds; they are not forecast accuracy, expected return, probability or comparable calibrated strategy weights.

All required inputs for a rule must exist. A missing sector-relative-strength or verified-catalyst fact means that hunter emits nothing. Liquidity and freshness filter candidates first. The union is ranked for exploration; no hunter independently authorizes trades. Rule thresholds currently live in the versioned rule registry; liquidity, freshness and allocation thresholds are environment configurable.

No empirically learned strategy-priority mechanism is implemented. The application must not claim the rules are validated against the Indian market merely because they execute.

Use backtest strategy `hunter:<name>` to evaluate an individual hunter using historical point-in-time features. `ENABLED_HUNTERS` configures live discovery; explicit independent hunter tests use their named rule regardless of that live selection. See the UI strategy selector.
