"""Multi-horizon return outlook: worst / likely / best case for 1M, 3M, 6M, 1Y and 3Y.

Method (transparent, not a prediction):
- Centre of the range = the stock's expected annual compounding rate (fundamental / AI view),
  nudged by recent momentum for short horizons only.
- Width of the range = the stock's own realised volatility (shrunk toward a market norm),
  blended with the spread of its actual rolling returns for that horizon, plus uncertainty
  about the growth estimate itself (which dominates at 3 years).
- Worst case = 10th percentile, Likely = median, Best case = 90th percentile.
"""

import math
import numpy as np

HORIZONS = [
    ("1M", 21, "1 month"),
    ("3M", 63, "3 months"),
    ("6M", 126, "6 months"),
    ("1Y", 252, "1 year"),
    ("3Y", 756, "3 years"),
]
HORIZON_DAYS = {k: d for k, d, _ in HORIZONS}
Z_80 = 1.2816  # 10th / 90th percentile of a standard normal
MOMENTUM_WEIGHT = {"1M": 1.0, "3M": 0.8, "6M": 0.5, "1Y": 0.25, "3Y": 0.0}
GROWTH_UNCERTAINTY = 0.06  # +/- 6%/yr uncertainty in the growth estimate itself
MARKET_NORM_VOL = 0.28


def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def compute_vol_stats(closes: list[float]) -> dict:
    """Realised volatility and rolling-window return dispersion from daily closes."""
    arr = np.array([c for c in closes if c and c > 0], dtype=float)
    n = len(arr)
    stats: dict = {"n": n, "sigma": None, "emp": {}, "ret_63": None}
    if n < 30:
        return stats
    log_ret = np.diff(np.log(arr))
    recent = log_ret[-252:]
    if len(recent) > 5:
        stats["sigma"] = float(np.std(recent, ddof=1) * math.sqrt(252))
    for label, days, _ in HORIZONS:
        if days <= 126 and n > days * 2:
            rolling = np.log(arr[days:] / arr[:-days])
            if len(rolling) > 20:
                stats["emp"][label] = float(np.std(rolling, ddof=1))
    if n > 63:
        stats["ret_63"] = float(arr[-1] / arr[-64] - 1.0)
    return stats


def build_outlook(
    stats: dict | None,
    base_cagr: float,
    is_etf: bool = False,
    position_value: float | None = None,
) -> dict:
    """Return worst/likely/best returns (and chance of gain) for every horizon."""
    stats = stats or {}
    raw_sigma = stats.get("sigma")
    limited = raw_sigma is None or stats.get("n", 0) < 120
    if raw_sigma is None:
        sigma = 0.14 if is_etf else 0.32
    else:
        sigma = 0.6 * raw_sigma + 0.4 * (0.16 if is_etf else MARKET_NORM_VOL)
    sigma = max(0.08, min(0.85, sigma))
    mu = max(-0.30, min(0.60, float(base_cagr)))
    ret_63 = stats.get("ret_63") or 0.0
    tilt = max(-0.15, min(0.15, ret_63 * 4.0 * 0.25))

    rows = []
    for key, days, label in HORIZONS:
        years = days / 252.0
        mu_h = max(-0.60, mu + tilt * MOMENTUM_WEIGHT[key])
        centre = math.log(1.0 + mu_h) * years
        spread = sigma * math.sqrt(years)
        emp = (stats.get("emp") or {}).get(key)
        if emp:
            spread = 0.5 * spread + 0.5 * emp
        spread = math.sqrt(spread**2 + (GROWTH_UNCERTAINTY * years) ** 2)
        bear = max(-0.95, math.exp(centre - Z_80 * spread) - 1.0)
        base = math.exp(centre) - 1.0
        bull = math.exp(centre + Z_80 * spread) - 1.0
        row = {
            "key": key,
            "label": label,
            "trading_days": days,
            "bear": round(bear, 4),
            "base": round(base, 4),
            "bull": round(bull, 4),
            "prob_gain": round(_phi(centre / spread) if spread > 0 else 0.5, 3),
            "log_centre": round(centre, 5),
            "log_sd": round(spread, 5),
        }
        if position_value:
            row["bear_inr"] = round(position_value * bear, 0)
            row["base_inr"] = round(position_value * base, 0)
            row["bull_inr"] = round(position_value * bull, 0)
        rows.append(row)

    return {
        "rows": rows,
        "sigma": round(sigma, 4),
        "base_cagr": round(mu, 4),
        "limited_history": limited,
        "note": (
            "Statistical ranges from this stock's own volatility and our growth estimate — "
            "worst = 1-in-10 bad outcome, best = 1-in-10 good outcome. Not a prediction."
        ),
    }


def outlook_row(outlook: dict, key: str) -> dict | None:
    return next((r for r in outlook.get("rows", []) if r["key"] == key), None)


def probability_beats(cand_row: dict, hold_row: dict) -> float:
    """Approximate chance candidate outperforms holding over the horizon (independence assumed)."""
    var = cand_row["log_sd"] ** 2 + hold_row["log_sd"] ** 2
    if var <= 0:
        return 0.5
    return _phi((cand_row["log_centre"] - hold_row["log_centre"]) / math.sqrt(var))
