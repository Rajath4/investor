# Deterministic features

Price features use NumPy: 1/5/10/20/60/120/252-session returns, 60-session realized log-return volatility, maximum drawdown, distance to trailing high, 20-session traded value, volume expansion, 14-session true range, positive-return frequency, moving-average relationship, breakout and momentum acceleration.

Missing windows return null. No short history is presented as a full-year return. Fundamental growth compares exact year-ago periods within quarterly or annual series; negative prior earnings do not produce misleading percentage growth. ROE, margins, cash conversion, debt/equity and FCF require the corresponding numeric inputs. ROE uses annual earnings or four consecutive quarters, and stays unavailable without suitable earnings coverage.

Cross-sectional and sector-relative strength are derived from imported price histories. Ownership, broader sector breadth and valuation coverage still depend on curated facts. Deterministic price/liquidity features cannot be overwritten by fundamental imports. Features are deterministic discovery inputs, not investment probabilities. Unit tests cover return windows and missing data.
