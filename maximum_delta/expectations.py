"""Multi-horizon shrunk expected-return baseline.

Blends 63d/126d/252d empirical returns (shrunk toward cross-sectional mean) with
a small deterministic hunter/signal tilt. Falls back to the 21d scenario when
longer history is unavailable. Always labeled as an uncalibrated baseline.
"""

import numpy as np


HORIZON_WEIGHTS = ((63, 0.25), (126, 0.35), (252, 0.40))


def _horizon_return(candidate: dict, days: int):
    for row in candidate.get("scenarios", []):
        if row.get("horizon_days") == days and row.get("status") == "available":
            val = row.get("expected_return")
            if val is None:
                val = row.get("conservative_return")
            if val is not None:
                # Convert horizon return to comparable 21-trading-day rate.
                return float(val) * (21.0 / days)
    return None


def estimate_expected_returns(candidates: list[dict], shrinkage: float = 0.35) -> dict[str, dict]:
    """Return per-symbol 21d-equivalent expected return + uncertainty + method label."""
    raw = {}
    for c in candidates:
        symbol = c["symbol"]
        blended_parts = []
        total_w = 0.0
        for days, w in HORIZON_WEIGHTS:
            val = _horizon_return(c, days)
            if val is not None:
                blended_parts.append((val, w))
                total_w += w
        if blended_parts:
            est = sum(v * w for v, w in blended_parts) / total_w
            method = "multi-horizon-shrunk-v1"
        else:
            fallback = _horizon_return(c, 21)
            if fallback is None:
                continue
            est = fallback
            method = "horizon-21d-fallback"
        # Modest bounded tilt from deterministic hunter conviction score.
        hunter_scores = [float(h.get("score") or 0) for h in c.get("hunters", [])]
        tilt = min(0.015, max(hunter_scores, default=0.0) * 0.004)
        # Keep existing negative/extreme test signals un-distorted if 21d fallback is large.
        raw[symbol] = {
            "raw": est,
            "tilt": tilt if method == "multi-horizon-shrunk-v1" else 0.0,
            "method": method,
            "uncertainty": float(
                next(
                    (
                        s.get("uncertainty") or 0.0
                        for s in c.get("scenarios", [])
                        if s.get("status") == "available"
                    ),
                    0.0,
                )
            ),
        }
    if not raw:
        return {}
    cross_mean = float(np.mean([v["raw"] for v in raw.values()])) if len(raw) >= 4 else 0.0
    output = {}
    for symbol, item in raw.items():
        if item["method"] == "multi-horizon-shrunk-v1" and len(raw) >= 4:
            expected = (1.0 - shrinkage) * item["raw"] + shrinkage * cross_mean + item["tilt"]
        else:
            expected = item["raw"] + item["tilt"]
        output[symbol] = {
            "expected_21d": float(expected),
            "raw_21d": float(item["raw"]),
            "cross_mean": float(cross_mean),
            "uncertainty": item["uncertainty"],
            "method": item["method"],
            "calibration": "unvalidated_baseline",
        }
    return output
