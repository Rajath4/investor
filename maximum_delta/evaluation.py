"""Ex-post measurement: counterfactual prices and descriptive calibration, not causality."""

from collections import defaultdict
import numpy as np
from .db import records, append, stamp
from .market import history
from datetime import datetime, timedelta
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
    confidence = confidence_report(session, decisions)
    return {
        "confidence": confidence,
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


def confidence_report(session, decisions=None, minimum=20):
    decisions = decisions or {r["id"]: r for r in records(session, "decision")}
    buckets = defaultdict(list)
    last_end = {}
    outcomes = sorted(
        records(session, "outcome"),
        key=lambda row: decisions.get(row["data"]["decision_id"], {}).get(
            "event_time", ""
        ),
    )
    for row in outcomes:
        d = row["data"]
        decision = decisions.get(d["decision_id"])
        if not decision:
            continue
        ts = datetime.fromisoformat(decision["data"]["information_cutoff"])
        key = (d["symbol"], d["horizon_days"])
        if key in last_end and ts < last_end[key]:
            continue
        research = [
            r
            for r in decision["data"].get("research", [])
            if r["key"] == d["symbol"] and r["data"].get("status") == "complete"
        ]
        if not research:
            continue
        claims = [
            c
            for a in research[-1]["data"].get("analyses", [])
            if a.get("result")
            for c in a["result"].get("claims", [])
        ]
        # Confidence is scored only for directional bullish claims against positive outcomes.
        scores = [c["confidence"] for c in claims if c["direction"] == "bullish"]
        if not scores:
            continue
        confidence = float(np.mean(scores))
        bucket = (
            "high" if confidence >= 0.75 else "medium" if confidence >= 0.5 else "low"
        )
        buckets[(bucket, d["horizon_days"])].append(d["return_value"])
        last_end[key] = ts + timedelta(days=d["horizon_days"])
    rows = [
        {
            "bucket": b,
            "horizon_days": h,
            "observations": len(values),
            "mean_return": float(np.mean(values)),
            "positive_fraction": float(np.mean(np.array(values) > 0)),
            "status": "descriptive_only"
            if len(values) >= minimum
            else "insufficient_observations",
        }
        for (b, h), values in sorted(buckets.items())
    ]
    warnings = []
    for horizon in {r["horizon_days"] for r in rows}:
        eligible = {
            r["bucket"]: r
            for r in rows
            if r["horizon_days"] == horizon and r["observations"] >= minimum
        }
        if (
            "high" in eligible
            and "medium" in eligible
            and eligible["high"]["mean_return"] <= eligible["medium"]["mean_return"]
        ):
            warnings.append(
                f"High-confidence bullish cases did not outperform medium-confidence cases at {horizon} days."
            )
    return {
        "buckets": rows,
        "warnings": warnings,
        "minimum_observations": minimum,
        "note": "Same-symbol overlapping windows excluded. Cross-security dependence remains. Model confidence is not a probability; these comparisons do not establish causality or validated alpha.",
    }


def benchmark_shadow(session, start, end, initial, symbol="NIFTY50TRI"):
    start, end = stamp(start), stamp(end)
    rows = [
        r
        for r in history(session, symbol, end, kind="benchmark")
        if start <= r["event_time"] <= end and r["data"].get("is_total_return") is True
    ]
    if len(rows) < 2:
        raise ValueError(
            "Benchmark shadow requires at least two explicitly identified TRI observations"
        )
    from .backtesting import metrics

    curve = [
        {
            "date": r["event_time"],
            "value": initial * r["data"]["close"] / rows[0]["data"]["close"],
            "cash": 0,
        }
        for r in rows
    ]
    return append(
        session,
        "backtest",
        "benchmark",
        {
            "strategy": "benchmark",
            "start": rows[0]["event_time"],
            "end": rows[-1]["event_time"],
            "initial": initial,
            "curve": curve,
            "trades": [],
            "metrics": metrics(curve, [], initial),
            "source_ids": [r["id"] for r in rows],
            "limitations": [
                "TRI reference is not an investable after-tax product; compare only matching windows."
            ],
        },
    )


def shadows(session, start, end, initial=300000):
    runs, unavailable = [], []
    strategies = (
        "maximum_delta",
        "quant_only",
        "momentum",
        "fundamental",
        "equal_weight",
        "benchmark",
        "previous_portfolio",
    )
    for strategy in strategies:
        try:
            with session.begin_nested():
                run = (
                    benchmark_shadow(session, start, end, initial)
                    if strategy == "benchmark"
                    else backtest(
                        session, start, end, initial=initial, strategy=strategy
                    )
                )
                runs.append(run)
        except ValueError as exc:
            unavailable.append({"strategy": strategy, "reason": str(exc)})
    return append(
        session,
        "shadow_comparison",
        "seven_way",
        {
            "runs": [r["id"] for r in runs],
            "metrics": {r["key"]: r["data"]["metrics"] for r in runs},
            "windows": {
                r["key"]: {"start": r["data"]["start"], "end": r["data"]["end"]}
                for r in runs
            },
            "not_available": unavailable,
            "note": "Missing historical research, ledger or TRI inputs remain unavailable. Compare only matching windows. Quant-only excludes AI gating; Maximum Delta requires historical completed research.",
        },
    )
