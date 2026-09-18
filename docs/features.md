# Deterministic features

Price features use NumPy: 1/5/10/20/60/120/252-session returns, 60-session realized log-return volatility, maximum drawdown, distance to trailing high, 20-session traded value, volume expansion, 14-session true range, positive-return frequency, moving-average relationship, breakout and momentum acceleration.

Missing windows return null. No short history is presented as a full-year return. Fundamental growth compares four quarterly periods or one annual period; negative prior earnings do not produce misleading percentage growth. ROE, margins, cash conversion, debt/equity and FCF require the corresponding numeric inputs. Current ROE uses supplied period earnings, not an invented annualization.

Relative strength, ownership, sector breadth and valuation ratios may be supplied as curated facts but automatic cross-sectional/sector-normalized feature production is not complete. Features are deterministic discovery inputs, not investment probabilities. Unit tests cover return windows and missing data.
