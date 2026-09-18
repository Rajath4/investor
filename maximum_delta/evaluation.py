"""Ex-post measurement: counterfactual prices and descriptive calibration, not causality."""

from collections import defaultdict
import numpy as np
from .db import records, append
from .backtesting import backtest


def calibration(session):
    decisions = {r["id"]: r for r in records(session, "decision")}
    groups = defaultdict(list)
    for row in records(session, "outcome"):
        d = row["data"]
        decision = decisions.get(d["decision_id"])
        if not decision:
            continue
        candidate = next(
            (
                c
                for c in decision["data"]["candidates_considered"]
                if c["symbol"] == d["symbol"]
            ),
            None,
        )
        if not candidate:
            continue
        for hunter in candidate["hunters"]:
            groups[(hunter["hunter"], d["horizon_days"])].append(d["return_value"])
    return {
        "groups": [
            {
                "hunter": h,
                "horizon_days": days,
                "observations": len(values),
                "mean_return": float(np.mean(values)),
                "median_return": float(np.median(values)),
                "positive_fraction": float(np.mean(np.array(values) > 0)),
                "status": "descriptive_only",
            }
            for (h, days), values in groups.items()
        ],
        "note": "Overlapping decisions are not independent observations. This is descriptive attribution, not evidence of causal agent value or calibrated probabilities.",
    }


def shadows(session, start, end, initial=300000):
    runs = []
    for strategy in ("momentum", "equal_weight", "cash"):
        runs.append(backtest(session, start, end, initial=initial, strategy=strategy))
    return append(
        session,
        "shadow_comparison",
        "baselines",
        {
            "runs": [r["id"] for r in runs],
            "metrics": {r["key"]: r["data"]["metrics"] for r in runs},
            "not_available": [
                "Validated production allocator",
                "Fundamental-only",
                "Total-return index without supplied TRI data",
            ],
        },
    )
